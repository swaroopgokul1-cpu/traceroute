"""Reads the approval packages and traces for the dashboard. It only reads files."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from approval import package
from tools.masking import mask

ROOT = package.ROOT


def read_json(path: Path) -> Any:
    """The file's content, or None if it is missing or half written."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def packages() -> list[dict[str, Any]]:
    """The current package of every incident. Waiting ones come first, then the newest."""
    found = [read_json(path) for path in package.APPROVALS.glob("*/package.json")]
    found = [p for p in found if isinstance(p, dict) and p.get("incident_id")]
    found.sort(key=lambda p: str(p.get("created_ts")), reverse=True)
    return sorted(found, key=lambda p: p.get("status") != "pending")


def trace_of(item: dict[str, Any]) -> dict[str, Any]:
    """The agent's trace for one package, or {} if it cannot be read."""
    path = ROOT / str(item.get("trace_path") or "missing")
    trace = read_json(path / "trace.json" if path.is_dir() else path)
    return trace if isinstance(trace, dict) else {}


def events_of(trace: dict[str, Any]) -> list[dict[str, Any]]:
    return [e for e in trace.get("events") or [] if isinstance(e, dict)]


def tool_calls(trace: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """{evidence_id: {tool, args, result}} for everything the agent looked at."""
    return {e["evidence_id"]: mask({k: e.get(k) for k in ("tool", "args", "result")})
            for e in events_of(trace) if e.get("type") == "tool_call" and e.get("evidence_id")}


def steps_of(trace: dict[str, Any]) -> list[dict[str, Any]]:
    """The trace as short, readable steps: {phase, title, lines, evidence_ids}."""
    steps = []
    for event in events_of(trace):
        kind, args = event.get("type"), event.get("args")
        args = args if isinstance(args, dict) else {}
        title, lines, ids = None, [], args.get("evidence_ids") or []
        if kind == "tool_call":
            title = f"Looked at {looked_at(str(event.get('tool')), args)}"
            ids = [event.get("evidence_id")]
            if event.get("status") == "error":
                title += " (the tool returned an error)"
        elif kind == "step" and not event.get("accepted", True):
            title, lines, ids = "A safety check sent this step back", [event.get("reply")], []
        elif kind == "step" and event.get("name") == "record_detection":
            real = "a real incident" if args.get("is_real_incident") else "not a real incident"
            title, lines = f"Decided this is {real}", [args.get("summary")]
        elif kind == "step" and event.get("name") == "record_hypotheses":
            title, ids = "Compared possible explanations", []
            lines = [f"{str(h.get('status')).upper()}: {h.get('statement')}"
                     for h in args.get("hypotheses") or [] if isinstance(h, dict)]
        elif kind == "step" and event.get("name") == "submit_diagnosis":
            title, lines = "Submitted a diagnosis", [args.get("root_cause")]
        elif kind == "step":        # steps added later still show up, without changing this file
            title = str(event.get("name") or "Step").replace("_", " ").capitalize()
            lines = [args.get("summary") or args.get("description")]
        elif kind == "verification":
            title = f"Checked its own answer: {event.get('status')}"
            lines = list(event.get("reasons") or [])
        elif kind == "error":
            title, lines = "Something went wrong", [event.get("message")]
        if title:
            steps.append(mask({"phase": event.get("phase") or "Other", "title": title,
                               "lines": [str(x) for x in lines if x],
                               "evidence_ids": [str(i) for i in ids if i]}))
    return steps


def looked_at(tool: str, args: dict[str, Any]) -> str:
    names = {"run_sql": "the database", "get_deploy_history": "recent releases",
             "search_past_incidents": "past incidents", "get_dependency_map": "service dependencies"}
    if tool == "read_logs":
        return f"the {args.get('service')} log"
    if tool == "get_metric":
        return f"the metric {args.get('name')}"
    if tool == "read_config":
        return f"the {args.get('service')} settings"
    if tool == "get_service_health":
        return f"the health of {args.get('service')}"
    return names.get(tool, tool)


def hypotheses_of(trace: dict[str, Any]) -> list[dict[str, Any]]:
    """The explanations the agent compared, in their final state."""
    found = [e["args"].get("hypotheses") for e in events_of(trace)
             if e.get("type") == "step" and e.get("name") == "record_hypotheses" and e.get("accepted")
             and isinstance(e.get("args"), dict)]
    return [mask(h) for h in (found[-1] if found else None) or [] if isinstance(h, dict)]
