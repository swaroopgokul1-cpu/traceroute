"""Live view of the platform and the agent. Start it with: make dashboard

Watching is read-only: it queries the database as agent_reader and reads alerts/
and traces/. Three buttons do more, and only when someone clicks them: break the
simulated platform, start the agent, and repair the platform. The agent itself
never gets these controls. The injector's answer is sent only when someone asks
for it after a diagnosis.

It uses only packages the tools already need, and listens on this computer only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from tools.db import fetch
from tools.masking import mask

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / "platform" / ".runtime"
PAGE = Path(__file__).with_name("index.html")
PORT = int(os.getenv("DASHBOARD_PORT", "8050"))
EVIDENCE_ROWS = 200

# Every point covers the five minutes before it, like the platform's alerts.
METRICS_SQL = """
SELECT m.ts,
  (SELECT count(*) FROM scan_events e
    WHERE e.event_ts > m.ts - interval '5 minutes' AND e.event_ts <= m.ts) AS scan_volume,
  (SELECT avg(CASE WHEN s.delivered_ts <= s.promised_ts THEN 1.0 ELSE 0.0 END) FROM shipments s
    WHERE s.promised_ts > m.ts - interval '5 minutes' AND s.promised_ts <= m.ts) AS on_time_rate,
  (SELECT percentile_cont(0.95) WITHIN GROUP
      (ORDER BY extract(epoch FROM e.ingested_ts - e.event_ts)) FROM scan_events e
    WHERE e.ingested_ts > m.ts - interval '5 minutes' AND e.ingested_ts <= m.ts)
    AS ingestion_lag_seconds,
  (SELECT count(*) FROM etl_runs r WHERE r.status = 'failed'
    AND r.started_ts > m.ts - interval '5 minutes' AND r.started_ts <= m.ts) AS etl_error_count
FROM generate_series(now() - interval '45 minutes', now(), interval '1 minute') AS m(ts)
ORDER BY m.ts
"""

def read_json(path: Path) -> Any:
    """Return the file's content, or None if it is missing or half written."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def steps_from(trace: dict[str, Any]) -> list[dict[str, Any]]:
    """The agent's trace as short steps. The page puts them into words."""
    steps = []
    for event in trace.get("events", []):
        kind, step = event.get("type"), None
        args = event.get("args") if isinstance(event.get("args"), dict) else {}
        if kind == "tool_call":
            step = {"kind": "look", "tool": event["tool"], "args": args,
                    "evidence_id": event["evidence_id"], "failed": event.get("status") == "error"}
        elif kind == "step" and not event.get("accepted"):
            step = {"kind": "returned", "name": event.get("name"), "detail": event.get("reply", "")}
        elif kind == "step":
            step = {"kind": "decide", "name": event.get("name"), "detail": args.get("summary", ""),
                    "real": args.get("is_real_incident"),
                    "hypotheses": [{"statement": h.get("statement", ""), "status": h.get("status", "open")}
                                   for h in args.get("hypotheses") or [] if isinstance(h, dict)]}
        elif kind == "error":
            step = {"kind": "returned", "name": "error", "detail": event.get("message", "")}
        if step:
            steps.append({"phase": event.get("phase"), **step})
    return steps


def runs() -> list[tuple[dict[str, Any], Path]]:
    """Every saved investigation, newest first."""
    found = [(read_json(path), path.parent) for path in (ROOT / "traces").rglob("trace.json")]
    return sorted(((t, p) for t, p in found if isinstance(t, dict)),
                  key=lambda item: str(item[0].get("started_at")), reverse=True)


def state(wanted: str | None) -> dict[str, Any]:
    alerts = [a for a in (read_json(p) for p in sorted((ROOT / "alerts").glob("ALT-*.json"))) if a]
    alert = alerts[-1] if alerts else None
    saved = runs()
    listing = [{"id": str(path.relative_to(ROOT / "traces")), "alert_id": t["alert"].get("alert_id"),
                "metric": t["alert"].get("metric"), "ts": t["alert"].get("ts")}
               for t, path in saved][:30]
    chosen = None
    if wanted:
        chosen = next((s for s, item in zip(saved, listing) if item["id"] == wanted), None)
    elif alert:
        chosen = next((s for s in saved if s[0]["alert"].get("alert_id") == alert["alert_id"]), None)
    elif saved:
        chosen = saved[0]

    run = None
    if chosen:
        trace, folder = chosen
        usage = read_json(folder / "usage.json") or {}
        evidence = {}
        for event in trace.get("events", []):
            if event.get("type") == "tool_call":
                result = event.get("result")
                rows = [r for r in result if isinstance(r, dict)] if isinstance(result, list) else []
                evidence[event["evidence_id"]] = {
                    "tool": event["tool"], "args": event.get("args"), "count": len(rows),
                    "rows": rows[-EVIDENCE_ROWS:], "error": result.get("error")
                    if isinstance(result, dict) else None}
        run = {"id": str(folder.relative_to(ROOT / "traces")), "alert": mask(trace["alert"]),
               "model": trace.get("model"), "steps": steps_from(trace), "evidence": evidence,
               "diagnosis": read_json(folder / "diagnosis.json"),
               "seconds": usage.get("time_taken_seconds"), "tool_calls": usage.get("tool_calls"),
               "status": usage.get("verification_status"),
               "current": bool(alert and trace["alert"].get("alert_id") == alert["alert_id"])}
    return {"now": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "alert": mask(alert), "run": run, "runs": listing, "lab": lab.status()}


class Lab:
    """The buttons: break, investigate and repair. One job at a time."""

    WORKERS = ("generator", "ingestion", "etl", "alert")
    FAULTS = ("bad_sql_in_etl", "stuck_ingestion", "real_hub_outage", "false_alarm",
              "schema_change", "prompt_injection_in_logs", "random")

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.busy: str | None = None
        self.error = ""

    def status(self) -> dict[str, Any]:
        effects = read_json(RUNTIME / "effects.json")
        return {"busy": self.busy, "error": self.error,
                "broken_since": effects.get("from") if isinstance(effects, dict) else None}

    def start(self, job: str, commands: list[list[str]], problem: str) -> str:
        """Run fixed commands in the background. Returns an error text, or ''."""
        with self.lock:
            if self.busy:
                return "Please wait until the current job has finished."
            self.busy, self.error = job, ""
        threading.Thread(target=self._work, args=(commands, problem), daemon=True).start()
        return ""

    def _work(self, commands: list[list[str]], problem: str) -> None:
        error = ""
        for command in commands:
            try:
                done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                      encoding="utf-8", errors="replace", timeout=900)
            except (OSError, subprocess.TimeoutExpired) as exc:
                error = f"{problem} {type(exc).__name__}"
                break
            if done.returncode:
                lines = [x for x in (done.stderr + "\n" + done.stdout).splitlines() if x.strip()]
                told = [x for x in lines if x.startswith("ERROR")] or lines[-1:]
                error = f"{problem} {str(mask(' '.join(told[:1])))[:300]}".strip()
                break
        self.error, self.busy = error, None

    def break_it(self, fault: Any) -> str:
        if fault not in self.FAULTS:
            return "Choose a problem from the list."
        if self.status()["broken_since"]:
            return "Something is already broken. Repair it first."
        return self.start("break", [[sys.executable, "platform/inject_fault.py", fault]],
                          "Could not break the platform.")

    def investigate(self) -> str:
        alerts = sorted((ROOT / "alerts").glob("ALT-*.json"))
        if not alerts:
            return "There is no alert to investigate yet."
        return self.start("agent", [[sys.executable, "-m", "agent.run", "--alert", str(alerts[-1])]],
                          "The agent stopped.")

    def repair(self) -> str:
        docker = ["docker", "compose"]
        return self.start("repair", [
            [*docker, "stop", *self.WORKERS],
            [*docker, "run", "--rm", "-T", "generator", "python", "platform/reset.py"],
            [*docker, "up", "-d"],
            [*docker, "exec", "-T", "generator", "python", "platform/check.py", "--wait"],
        ], "The repair did not finish.")

    def answer(self) -> dict[str, Any]:
        """What was really broken. Only once the agent has given its own answer."""
        run = state(None)["run"]
        if not (run and run["current"] and run["diagnosis"]):
            return {"error": "Let the agent finish first."}
        return read_json(RUNTIME / "answer.json") or {"error": "Nothing was broken with these buttons."}


lab = Lab()


class Handler(BaseHTTPRequestHandler):
    def from_this_page(self) -> bool:
        """Refuse other websites that try to reach this server through the browser."""
        host, origin = self.headers.get("Host") or "", self.headers.get("Origin")
        return host.rsplit(":", 1)[0] in ("localhost", "127.0.0.1") and origin in (None, f"http://{host}")

    def do_POST(self) -> None:  # noqa: N802
        if not self.from_this_page() or self.headers.get("X-TraceRoute") != "1":
            return self.reply(403, {"error": "Use the buttons on http://localhost"})
        try:
            size = min(int(self.headers.get("Content-Length") or 0), 1000)
            body = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            body = {}
        if self.path == "/api/answer":
            return self.reply(200, lab.answer())
        jobs = {"/api/break": lambda: lab.break_it(body.get("fault") if isinstance(body, dict) else None),
                "/api/investigate": lab.investigate, "/api/repair": lab.repair}
        if self.path not in jobs:
            return self.reply(404, {"error": "Not found"})
        error = jobs[self.path]()
        return self.reply(409 if error else 200, {"error": error})

    def do_GET(self) -> None:  # noqa: N802 - name fixed by the standard library
        if not self.from_this_page():
            return self.reply(403, {"error": "Open this page as http://localhost"})
        url = urlparse(self.path)
        try:
            if url.path == "/":
                return self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if url.path == "/api/state":
                return self.reply(200, state(parse_qs(url.query).get("run", [None])[0]))
            if url.path == "/api/metrics":
                return self.reply(200, fetch(METRICS_SQL))
        except Exception as error:  # noqa: BLE001 - show the problem on the page
            return self.reply(503, {"error": str(mask(str(error))).splitlines()[0]})
        return self.reply(404, {"error": "Not found"})

    def reply(self, code: int, body: Any, kind: str = "application/json") -> None:
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        try:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass            # the browser moved on

    def log_message(self, *args: Any) -> None:
        pass


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Dashboard: http://localhost:{PORT}   (press Ctrl + C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")


if __name__ == "__main__":
    main()
