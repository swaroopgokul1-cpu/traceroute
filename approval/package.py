"""Builds the approval package: the agent's last step before a human decides.

The agent calls create(). It saves two files:
    approvals/<incident_id>/package.json   for the dashboard and the decide command
    approvals/<incident_id>/package.md     for people to read

A new package is ALWAYS "pending". Nothing in this file can approve one, and nothing here
runs or applies a suggested fix. It only writes text files.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.masking import mask

ROOT = Path(__file__).resolve().parent.parent
APPROVALS = ROOT / "approvals"
SUMMARY_CHARS = 220


# ---------------------------------------------------------------- the one function Jai calls
def create(
    incident_id: str,
    diagnosis: dict[str, Any],
    recommendation: dict[str, Any] | None,
    trace_path: str | Path,
    usage: dict[str, Any],
) -> dict[str, Any]:
    """Save a new pending package and return it.

    If the incident already has a package, this one becomes version + 1. The old version is
    kept in approvals/<incident_id>/versions/, and past human decisions stay in the history.
    """
    folder = folder_for(incident_id)
    for name, part in (("diagnosis", diagnosis), ("recommendation", recommendation or {})):
        if not isinstance(part, dict):
            raise ValueError(f"{name} must be a dictionary")
        if part.get("incident_id") not in (None, incident_id):
            raise ValueError(f"{name} belongs to {part['incident_id']}, not to {incident_id}")

    diagnosis, recommendation = mask(diagnosis), mask(recommendation or {})
    previous = load(incident_id)
    version = previous["version"] + 1 if previous else 1
    package = {
        "package_id": f"{incident_id}-v{version}",
        "incident_id": incident_id,
        "created_ts": utc_now(),
        "status": "pending",
        "diagnosis": diagnosis,
        "recommendation": recommendation,
        "evidence": collect_evidence(cited_ids(diagnosis, recommendation), Path(trace_path)),
        "trace_path": short_path(Path(trace_path)),
        "usage": usage or {},
        "history": previous["history"] if previous else [],
        "version": version,
    }
    if previous:
        write_text(folder / "versions" / f"package-v{previous['version']}.json", to_json(previous))
    save(package)
    return package


# ---------------------------------------------------------------- loading and saving
def folder_for(incident_id: str) -> Path:
    """The incident's folder. Refuses names that could point somewhere else on the disk."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", str(incident_id)):
        raise ValueError(f"Not a valid incident_id: {incident_id!r}")
    return APPROVALS / incident_id


def load(incident_id: str) -> dict[str, Any] | None:
    """Return the current package, or None if there isn't one yet."""
    path = folder_for(incident_id) / "package.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def save(package: dict[str, Any]) -> None:
    """Write package.json and package.md, so the two always match."""
    folder = folder_for(package["incident_id"])
    write_text(folder / "package.md", to_markdown(package))
    write_text(folder / "package.json", to_json(package))
    ignore = APPROVALS / ".gitignore"  # packages are run output, so keep them out of Git
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    """Write to a temporary file, then rename it, so nobody reads a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def to_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def short_path(path: Path) -> str:
    """A path inside the project, written the same way on Windows and Mac."""
    path = path.resolve()
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()


# ---------------------------------------------------------------- evidence
def cited_ids(*parts: Any) -> list[str]:
    """Every evidence ID mentioned in the diagnosis and recommendation: E1, E2, E10 ..."""
    found: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "evidence_id" and isinstance(item, str):
                    found.add(item)
                elif key == "evidence_ids" and isinstance(item, list):
                    found.update(str(i) for i in item)
                else:
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(list(parts))
    return sorted(found, key=lambda e: (int(re.sub(r"\D", "", e) or 0), e))


def collect_evidence(ids: list[str], trace_path: Path) -> list[dict[str, str]]:
    """Look up each cited ID in the trace. IDs the agent never retrieved are marked clearly."""
    trace_file = trace_path / "trace.json" if trace_path.is_dir() else trace_path
    try:
        events = json.loads(trace_file.read_text(encoding="utf-8")).get("events", [])
    except (OSError, ValueError, AttributeError):
        events = []
    calls = {
        e["evidence_id"]: e
        for e in events
        if isinstance(e, dict) and e.get("type") == "tool_call" and e.get("evidence_id")
    }
    rows = []
    for evidence_id in ids:
        call = calls.get(evidence_id)
        if call:
            rows.append(
                {
                    "evidence_id": evidence_id,
                    "tool": str(call.get("tool")),
                    "short_summary": mask(summarise(call)),
                }
            )
        else:
            rows.append(
                {
                    "evidence_id": evidence_id,
                    "tool": "not found",
                    "short_summary": "NOT IN THE TRACE: treat this claim as unsupported.",
                }
            )
    return rows


def summarise(call: dict[str, Any]) -> str:
    """One line about what a tool returned."""
    args, result = call.get("args") or {}, call.get("result")
    if isinstance(result, dict) and result.get("error"):
        return shorten(f"The tool failed: {result['error']}")
    if not isinstance(result, list):
        return shorten(json.dumps(result, ensure_ascii=False, default=str))
    rows = [r for r in result if isinstance(r, dict)]
    if not rows:
        return "No rows found."
    count = f"{len(rows)} row{'' if len(rows) == 1 else 's'}"
    if call.get("tool") == "get_metric":
        numbers = [r["value"] for r in rows if isinstance(r.get("value"), (int, float))]
        spread = f", lowest {min(numbers)}, highest {max(numbers)}, last {numbers[-1]}" if numbers else ""
        return shorten(f"{args.get('name')}: {len(rows)} points{spread}")
    if call.get("tool") == "read_logs":
        problems = [r for r in rows if r.get("level") in ("ERROR", "WARN")]
        example = (problems or rows)[-1]
        text = example.get("message") or example.get("_notice") or ""
        return shorten(
            f"{args.get('service')} log: {len(rows)} lines, {len(problems)} "
            f"warnings or errors. Example: {text}"
        )
    failed = [r for r in rows if r.get("error") or r.get("status") == "failed"]
    label, row = ("Failed one", failed[0]) if failed else ("Last", rows[-1])
    return shorten(f"{count}. {label}: " + ", ".join(f"{k}={v}" for k, v in row.items()))


def shorten(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= SUMMARY_CHARS else text[: SUMMARY_CHARS - 3] + "..."


# ---------------------------------------------------------------- the readable report
STATUS_TEXT = {
    "pending": "PENDING: waiting for a human decision",
    "approved": "APPROVED: for a human to apply manually. Nothing was changed by the agent.",
    "rejected": "REJECTED: closed",
    "sent_back": "SENT BACK: the agent was asked to look again",
}
NONE_GIVEN = "_Not provided._"


def clean(value: Any) -> str:
    """One line of plain text. Log text cannot add links, tables or HTML to the report."""
    text = " ".join(str("" if value is None else value).split())
    for char in "\\`*[]|":
        text = text.replace(char, "\\" + char)
    return text.replace("<", "&lt;") or "not stated"


def bullets(items: Any) -> list[str]:
    if isinstance(items, str):
        items = [items]
    return [f"- {clean(i)}" for i in items or []] or [NONE_GIVEN]


def numbered(items: Any) -> list[str]:
    if isinstance(items, str):
        items = [items]
    return [f"{n}. {clean(i)}" for n, i in enumerate(items or [], 1)] or [NONE_GIVEN]


def table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    if not rows:
        return [NONE_GIVEN]
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    return lines + ["| " + " | ".join(clean(cell) for cell in row) + " |" for row in rows]


def code_block(text: Any) -> list[str]:
    text = str(text)
    fence = "`" * max(3, 1 + max((len(m) for m in re.findall(r"`+", text)), default=0))
    return [fence + "text", text, fence]


def percent(value: Any) -> str:
    return f"{value:.0%}" if isinstance(value, (int, float)) else "not stated"


def listed(value: Any) -> str:
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value or "")


def dicts(items: Any) -> list[dict[str, Any]]:
    return [i for i in items or [] if isinstance(i, dict)]


def to_markdown(package: dict[str, Any]) -> str:
    d, r = package["diagnosis"], package["recommendation"]
    impact = r.get("impact") if isinstance(r.get("impact"), dict) else {}
    verdict = "Real incident" if d.get("is_real_incident") else "Not a real incident"
    out = [
        f"# Approval package: {clean(package['incident_id'])}",
        "",
        "> **Advisor only: no changes are ever applied.** A human must review this and make "
        "any change by hand.",
        "",
        f"**Status:** {STATUS_TEXT.get(package['status'], clean(package['status']))}",
        "",
        f"Version {package['version']}, created {package['created_ts']}",
        "",
        "## Summary",
        "",
        clean(r.get("summary") or d.get("root_cause")),
        "",
        "## What, where and why",
        "",
    ]
    out += table(
        ["Question", "Answer"],
        [
            ["What", f"{verdict}: {d.get('failure_class')}, severity {d.get('severity')}"],
            ["Where", d.get("affected_component")],
            ["When it began", d.get("incident_start_ts") or "not established"],
            ["Why", d.get("root_cause")],
            ["Confidence in the diagnosis", percent(d.get("confidence"))],
        ],
    )

    chain = dicts(d.get("causal_chain"))
    if chain:
        out += ["", "**From cause to symptom:**", ""]
        out += [
            f"{n}. {clean(c.get('claim'))} ({clean(listed(c.get('evidence_ids')))})"
            for n, c in enumerate(chain, 1)
        ]
    if d.get("missing_evidence"):
        out += ["", "**Evidence still missing:**", ""] + bullets(d["missing_evidence"])

    out += ["", "## Evidence", ""]
    out += table(
        ["ID", "Tool", "What it showed"],
        [[e["evidence_id"], e["tool"], e["short_summary"]] for e in package["evidence"]],
    )

    out += [
        "",
        "## Recommended fix (text only, never executed)",
        "",
        f"Confidence in this recommendation: {percent(r.get('confidence'))}",
    ]
    for action in dicts(r.get("proposed_actions")):
        out += [
            "",
            f"**Step {clean(action.get('step'))}: {clean(action.get('description'))}**",
            "",
            f"Target: {clean(action.get('target_component'))}. "
            f"Type of change: {clean(action.get('change_type'))}.",
        ]
        if action.get("proposed_change_text"):
            out += [""] + code_block(action["proposed_change_text"])
    if not dicts(r.get("proposed_actions")):
        out += ["", "No action is proposed."]

    out += ["", "## Risks", ""]
    out += table(
        ["Risk", "Likelihood", "How to reduce it"],
        [[x.get("risk"), x.get("likelihood"), x.get("mitigation")] for x in dicts(r.get("risks"))],
    )
    out += ["", "## Impact", ""]
    out += table(
        ["Area", "Expected impact"],
        [
            ["Components", listed(impact.get("affected_components"))],
            ["Hubs or packages", listed(impact.get("affected_hubs_or_packages"))],
            ["Downtime", impact.get("expected_downtime")],
            ["Business", impact.get("business_impact")],
        ]
        if impact
        else [],
    )
    out += ["", "## How to check that it worked", ""] + numbered(r.get("validation_approach"))
    out += ["", "## How to undo it (rollback)", ""] + numbered(r.get("rollback_plan"))
    out += ["", "## Alternatives considered", ""]
    out += table(
        ["Option", "Why it was not chosen"],
        [[x.get("option"), x.get("why_not_chosen")] for x in dicts(r.get("alternatives_considered"))],
    )

    out += ["", "## Human decisions", ""]
    out += (
        table(
            ["Time (UTC)", "Reviewer", "Decision", "Comment"],
            [
                [h.get("ts"), h.get("reviewer"), h.get("decision"), h.get("comment") or "none"]
                for h in package["history"]
            ],
        )
        if package["history"]
        else ["None yet."]
    )
    usage = package["usage"]
    out += [
        "",
        "---",
        "",
        f"Model: {clean(usage.get('model'))}. Tool calls: {clean(usage.get('tool_calls'))}. "
        f"Tokens in: {clean(usage.get('input_tokens'))}. Tokens out: "
        f"{clean(usage.get('output_tokens'))}.",
        "",
        f"Full reasoning trace: {clean(package['trace_path'])}",
        "",
    ]
    return "\n".join(out)