"""STUB - replace after merge: stands in for Hrithik's approval/package.py.

Same function, inputs and output as the contract. It is used only while the real
approval/ folder is not in the project. It writes two text files and nothing else.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .contract import REPO_ROOT, dumps, to_iso

APPROVALS = REPO_ROOT / "approvals"


def create(incident_id: str, diagnosis: dict[str, Any], recommendation: dict[str, Any],
           trace_path: str | Path, usage: dict[str, Any]) -> dict[str, Any]:
    """Save a new pending package and return it. A second one for an incident is version 2."""
    folder = APPROVALS / incident_id
    folder.mkdir(parents=True, exist_ok=True)
    (APPROVALS / ".gitignore").write_text("*\n", encoding="utf-8")      # run output, not for Git
    path = folder / "package.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    trace_path = Path(trace_path).resolve()
    trace = json.loads((trace_path / "trace.json").read_text(encoding="utf-8"))
    cited = set(diagnosis["evidence_ids"]) | set(recommendation["evidence_ids"])
    version = previous["version"] + 1 if previous else 1
    package = {
        "package_id": f"{incident_id}-v{version}",
        "incident_id": incident_id,
        "created_ts": to_iso(datetime.now(timezone.utc)),
        "status": "pending",
        "diagnosis": diagnosis,
        "recommendation": recommendation,
        "evidence": [{"evidence_id": e["evidence_id"], "tool": e["tool"],
                      "short_summary": dumps(e["result"])[:200]}
                     for e in trace["events"] if e["type"] == "tool_call" and e["evidence_id"] in cited],
        "trace_path": trace_path.relative_to(REPO_ROOT).as_posix()
        if trace_path.is_relative_to(REPO_ROOT) else trace_path.as_posix(),
        "usage": usage,
        "history": previous["history"] if previous else [],
        "version": version,
    }
    path.write_text(dumps(package, indent=2), encoding="utf-8")
    (folder / "package.md").write_text(
        f"# Approval package {package['package_id']} (made by the stub)\n\n"
        "Status: PENDING, waiting for a human. Nothing has been changed.\n\n"
        f"Suggestion: {recommendation['summary']}\n\n"
        f"The full plan is in {package['trace_path']}/report.md\n", encoding="utf-8")
    return package
