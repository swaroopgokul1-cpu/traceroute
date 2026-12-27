"""Level 1 scoring on saved cases. For Level 2 use eval.run_eval.

    python -m eval.run                 run every case in eval/cases.json
    python -m eval.run --only NAME     run one case
    python -m eval.run add NAME --class CLASS --component WORD --start TIME
                                       save the newest platform alert as a case

The agent only ever receives the alert. Expected answers stay in this folder.
Results go to eval/results_level1.json and .md; reports to traces/eval/.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "eval" / "cases.json"
ALERT_LOG = ROOT / "logs" / "alerts.jsonl"
TRACES = ROOT / "traces" / "eval"
START_TOLERANCE_MINUTES = 10
NOT_INCIDENTS = {"false_alarm"}


def parse_ts(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def load_cases() -> list[dict[str, Any]]:
    return json.loads(CASES.read_text(encoding="utf-8"))


def score(diagnosis: dict[str, Any], expected: dict[str, Any]) -> dict[str, bool]:
    """Compare one diagnosis with the known answer. Only checks what is listed."""
    checks = {"verdict": diagnosis["is_real_incident"] == expected["is_real_incident"],
              "class": diagnosis["failure_class"] in expected["failure_class"]}
    if expected.get("component"):
        found = str(diagnosis["affected_component"]).lower()
        checks["component"] = any(word.lower() in found for word in expected["component"])
    if expected.get("start_ts"):
        want, got = parse_ts(expected["start_ts"]), parse_ts(diagnosis["incident_start_ts"])
        checks["start"] = bool(want and got and
                               abs((got - want).total_seconds()) <= START_TOLERANCE_MINUTES * 60)
    return checks


def run_case(case: dict[str, Any]) -> dict[str, Any]:
    print(f"\n=== {case['name']} ===", flush=True)
    alert_path = ROOT / case["alert"]
    folder = TRACES / case["name"]
    row: dict[str, Any] = {"name": case["name"], "passed": False, "checks": {}, "error": None}
    command = [sys.executable, "-m", "agent.run", "--alert", str(alert_path), "--out", str(folder)]
    code = subprocess.run(command + (["--stub"] if case.get("stub") else []), cwd=ROOT).returncode
    if code != 0:
        row["error"] = f"the agent stopped with exit code {code}"
        return row
    alert_id = json.loads(alert_path.read_text(encoding="utf-8"))["alert_id"]
    result = folder / ("INC-" + re.sub(r"[^A-Za-z0-9_-]", "_", str(alert_id))[:80])
    diagnosis = json.loads((result / "diagnosis.json").read_text(encoding="utf-8"))
    usage = json.loads((result / "usage.json").read_text(encoding="utf-8"))
    checks = score(diagnosis, case["expected"])
    row.update(checks=checks, passed=all(checks.values()), stub=bool(case.get("stub")),
               failure_class=diagnosis["failure_class"], confidence=diagnosis["confidence"],
               status=usage["verification_status"], model=usage["model"],
               prompt_version=usage["prompt_version"], llm_calls=usage["llm_calls"],
               tool_calls=usage["tool_calls"], seconds=usage["time_taken_seconds"])
    return row


def write_results(rows: list[dict[str, Any]]) -> None:
    passed = sum(r["passed"] for r in rows)
    (ROOT / "eval" / "results_level1.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    out = ["# Evaluation results", "", f"**{passed} of {len(rows)} cases passed.**", "",
           f"The start time must be within {START_TOLERANCE_MINUTES} minutes of the true one. "
           "Practice cases use fake tools, not the live platform.", "",
           "| Case | Data | Result | Wrong | Class given | Confidence | Model | AI calls | Tool calls | Seconds |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["error"]:
            out.append(f"| {r['name']} | | ERROR | {r['error']} | | | | | | |")
            continue
        wrong = ", ".join(k for k, ok in r["checks"].items() if not ok) or "none"
        out.append(f"| {r['name']} | {'practice' if r['stub'] else 'live platform'} | "
                   f"{'PASS' if r['passed'] else 'FAIL'} | {wrong} | {r['failure_class']} | "
                   f"{r['confidence']:.2f} | {r['model']} | {r['llm_calls']} | {r['tool_calls']} | {r['seconds']} |")
    (ROOT / "eval" / "results_level1.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n=== Summary ===")
    for r in rows:
        wrong = [k for k, ok in r["checks"].items() if not ok]
        note = r["error"] or (f"wrong: {', '.join(wrong)}" if wrong else "")
        print(f"  {'PASS' if r['passed'] else 'FAIL'}  {r['name']}  {note}".rstrip())
    print(f"{passed} of {len(rows)} passed. Details: eval/results_level1.md")


def add_case(args: argparse.Namespace) -> int:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.name):
        print("ERROR: use only letters, digits, - and _ in the case name.", file=sys.stderr)
        return 2
    lines = [s for s in ALERT_LOG.read_text(encoding="utf-8").splitlines() if s.strip()] \
        if ALERT_LOG.is_file() else []
    if not lines:
        print("ERROR: logs/alerts.jsonl has no alerts yet. Start the platform and wait for one.",
              file=sys.stderr)
        return 2
    if args.start and parse_ts(args.start) is None:
        print("ERROR: --start must look like 2026-12-24T10:30:00Z", file=sys.stderr)
        return 2
    alert = json.loads(lines[-1])
    path = ROOT / "eval" / "alerts" / f"{args.name}.json"
    path.write_text(json.dumps(alert, indent=2) + "\n", encoding="utf-8")
    expected: dict[str, Any] = {"is_real_incident": args.failure_class not in NOT_INCIDENTS,
                                "failure_class": [args.failure_class]}
    if args.component:
        expected["component"] = [args.component]
    if args.start:
        expected["start_ts"] = args.start
    cases = [c for c in load_cases() if c["name"] != args.name]
    cases.append({"name": args.name, "alert": f"eval/alerts/{args.name}.json", "stub": False,
                  "expected": expected})
    CASES.write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")
    print(f"Saved case '{args.name}' from alert {alert.get('alert_id')} at {alert.get('ts')}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Score the agent on known incidents.")
    parser.add_argument("--only", help="run just this case")
    commands = parser.add_subparsers(dest="command")
    add = commands.add_parser("add", help="save the newest platform alert as a case")
    add.add_argument("name")
    add.add_argument("--class", dest="failure_class", required=True, choices=[
        "data_delay", "data_loss", "data_quality", "code_regression", "config_change",
        "infrastructure", "upstream_source", "demand_change", "false_alarm", "unknown"])
    add.add_argument("--component", help="a word the affected component must contain")
    add.add_argument("--start", help="when the fault was injected, UTC, e.g. 2026-12-24T10:30:00Z")
    args = parser.parse_args()
    if args.command == "add":
        return add_case(args)
    cases = [c for c in load_cases() if args.only in (None, c["name"])]
    if not cases:
        print(f"ERROR: no case named '{args.only}'.", file=sys.stderr)
        return 2
    rows = [run_case(case) for case in cases]
    write_results(rows)
    return 0 if all(r["passed"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
