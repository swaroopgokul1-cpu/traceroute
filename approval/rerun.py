"""Runs the agent again after a human sends a package back.

Until Jai's Level 2 agent is merged, a STUB makes the next version without any AI. As soon as
agent/run.py understands --reviewer-comment and --previous, the real agent is used instead.
"""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from approval.package import ROOT, create, folder_for, load, to_json, write_text

TIMEOUT_SECONDS = 900


def agent_is_ready() -> bool:
    """True once agent/run.py accepts the two options the contract describes."""
    try:
        code = (ROOT / "agent" / "run.py").read_text(encoding="utf-8")
    except OSError:
        return False
    return "--reviewer-comment" in code and "--previous" in code


def rerun_agent(package: dict[str, Any], comment: str) -> dict[str, Any]:
    """Create the next version of a sent-back package and return it."""
    if package["status"] != "sent_back":
        raise RuntimeError("Only a package that was sent back can be run again.")
    if not agent_is_ready():
        return _stub(package, comment)

    folder = folder_for(package["incident_id"])
    trace_path = ROOT / package["trace_path"]
    trace_file = trace_path / "trace.json" if trace_path.is_dir() else trace_path
    try:
        alert = json.loads(trace_file.read_text(encoding="utf-8"))["alert"]
    except (OSError, ValueError, KeyError) as error:
        raise RuntimeError(f"Cannot read the alert from {package['trace_path']}/trace.json") from error
    # The new run overwrites the old trace, so keep a copy with the old version.
    kept = folder / "versions" / f"trace-v{package['version']}.json"
    kept.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(trace_file, kept)
    write_text(folder / "alert.json", to_json(alert))

    # A list, not one string: the comment can never be run as a command.
    command = [sys.executable, "-m", "agent.run", "--alert", str(folder / "alert.json"),
               f"--reviewer-comment={comment}", "--previous", str(folder / "package.json")]
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"The agent did not finish: {type(error).__name__}") from error
    new = load(package["incident_id"])
    if not new or new["version"] <= package["version"] or new["status"] != "pending":
        lines = [x for x in (done.stderr or done.stdout).splitlines() if x.strip()]
        raise RuntimeError("The agent did not create a new version. " + (lines[-1] if lines else ""))
    return new


def _stub(package: dict[str, Any], comment: str) -> dict[str, Any]:
    """STUB – replace after merge. Repeats the old answer, clearly marked. No AI is used."""
    recommendation = copy.deepcopy(package["recommendation"])
    old = str(recommendation.get("summary") or "").split(" | Earlier summary: ")[-1]
    recommendation["summary"] = (f"STUB RE-RUN, no AI was used. Reviewer asked: {comment}"
                                 f" | Earlier summary: {old}")
    return create(package["incident_id"], package["diagnosis"], recommendation,
                  ROOT / Path(package["trace_path"]), package["usage"])
