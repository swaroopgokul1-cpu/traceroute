"""The live-demo jobs: break the practice platform, run the agent, repair the platform.

These jobs run only when a person clicks a button. They act on the simulated platform, never
on a suggested fix, and the agent has no access to them. One job runs at a time.
"""
from __future__ import annotations

import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from approval import package
from dashboard.data import events_of, read_json, steps_of
from tools.masking import mask

ROOT = package.ROOT
ALERTS = ROOT / "alerts"
TRACES = ROOT / "traces"
EFFECTS = ROOT / "platform" / ".runtime" / "effects.json"
TIMEOUT_SECONDS = 900

DOCKER = ["docker", "compose"]
INJECT = [[*DOCKER, "exec", "-T", "generator", "python", "platform/inject_fault.py", "random"]]
REPAIR = [
    [*DOCKER, "stop", "generator", "ingestion", "etl", "alert"],
    [*DOCKER, "run", "--rm", "-T", "generator", "python", "platform/reset.py"],
    [*DOCKER, "up", "-d"],
    [*DOCKER, "exec", "-T", "generator", "python", "platform/check.py", "--wait"],
]


# ---------------------------------------------------------------- what is happening now

def newest_alert() -> tuple[Path, dict[str, Any]] | None:
    for path in sorted(ALERTS.glob("ALT-*.json"), reverse=True):
        alert = read_json(path)
        if isinstance(alert, dict) and alert.get("alert_id"):
            return path, mask(alert)
    return None


def incident_for(alert: dict[str, Any]) -> str:
    """The same rule agent/run.py uses to name an incident."""
    return "INC-" + re.sub(r"[^A-Za-z0-9_-]", "_", str(alert["alert_id"]))[:80]


def broken_since() -> str | None:
    """When something was broken. Reads only the time, so the page cannot give the answer away."""
    effects = read_json(EFFECTS)
    return effects.get("from") if isinstance(effects, dict) else None


def progress(incident_id: str) -> list[dict[str, Any]]:
    """The agent's steps so far. Its trace file grows while it works."""
    trace = read_json(TRACES / incident_id / "trace.json")
    return steps_of(trace) if isinstance(trace, dict) and events_of(trace) else []


# ---------------------------------------------------------------- the jobs

class Lab:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.job: str | None = None
        self.error = ""

    def inject(self) -> str:
        if broken_since():
            return "Something is already broken. Repair it first."
        return self._start("inject", lambda: run_all(INJECT, "Could not break the platform."))

    def repair(self) -> str:
        return self._start("repair", lambda: run_all(REPAIR, "The repair did not finish."))

    def run_agent(self) -> str:
        found = newest_alert()
        if not found:
            return "There is no alert to investigate yet."
        path, alert = found
        if package.load(incident_for(alert)):
            return "This alert already has a package. Use Send back to ask again."
        return self._start("agent", lambda: investigate(path, incident_for(alert)))

    def _start(self, job: str, work: Any) -> str:
        """Do the work in the background. Returns why it could not start, or ''."""
        with self.lock:
            if self.job:
                return "Please wait until the current job has finished."
            self.job, self.error = job, ""

        def background() -> None:
            error = ""
            try:
                work()
            except Exception as problem:  # noqa: BLE001 - always shown on the page
                error = str(mask(str(problem)))[:400]
            self.error, self.job = error, None
        threading.Thread(target=background, daemon=True).start()
        return ""


def run_all(commands: list[list[str]], problem: str) -> None:
    """Run fixed commands one by one. Stops at the first that fails."""
    for command in commands:
        try:
            done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=TIMEOUT_SECONDS)
        except FileNotFoundError as error:
            raise RuntimeError(f"{problem} '{command[0]}' was not found.") from error
        except subprocess.TimeoutExpired as error:
            raise RuntimeError(f"{problem} It took too long.") from error
        if done.returncode:
            lines = [x.strip() for x in f"{done.stderr}\n{done.stdout}".splitlines() if x.strip()]
            told = [x for x in lines if x.startswith("ERROR")] or lines[-1:]
            text = " ".join(told[:1])
            if "daemon" in text or "dockerDesktop" in text:
                text = "Docker is not running. Open Docker Desktop first."
            elif "is not running" in text:
                text = "The platform is not running. Start it first: docker compose up -d"
            raise RuntimeError(f"{problem} {text}")


def investigate(alert_path: Path, incident_id: str) -> None:
    run_all([[sys.executable, "-m", "agent.run", "--alert", str(alert_path)]], "The agent stopped.")
    if package.load(incident_id):
        return      # Jai's Level 2 agent makes the package itself
    # STUB – replace after merge: the Level 1 agent stops at the diagnosis, so make the package here.
    folder = TRACES / incident_id
    diagnosis = read_json(folder / "diagnosis.json")
    if not isinstance(diagnosis, dict):
        raise RuntimeError("The agent finished, but it did not save a diagnosis.")
    package.create(incident_id, diagnosis, read_json(folder / "recommendation.json"), folder,
                   read_json(folder / "usage.json") or {})


lab = Lab()
