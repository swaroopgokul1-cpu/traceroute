"""Support for "send back": a human's comment starts a new investigation.

    python -m agent.run --alert <file> --reviewer-comment "<text>" --previous <package.json>
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .contract import dumps

# A package a human has already approved or rejected is closed.
OPEN = ("pending", "sent_back")


def load_previous(path: Path, incident_id: str) -> dict[str, Any]:
    """Read the earlier approval package. Raises ValueError if it does not fit this alert."""
    package = json.loads(path.read_bytes())
    if not isinstance(package, dict) or not all(
            isinstance(package.get(k), dict) for k in ("diagnosis", "recommendation")):
        raise ValueError(f"{path} is not an approval package")
    if package.get("incident_id") != incident_id:
        raise ValueError(f"{path} belongs to {package.get('incident_id')}, but this alert is {incident_id}")
    if package.get("status") not in OPEN:
        raise ValueError(f"{path} is already {package.get('status')}, so it cannot be run again")
    return package


def _without_ids(value: Any) -> Any:
    """Old evidence IDs would point at the wrong results in the new run, so remove them."""
    if isinstance(value, dict):
        return {k: _without_ids(v) for k, v in value.items() if k not in ("evidence_id", "evidence_ids")}
    return [_without_ids(v) for v in value] if isinstance(value, list) else value


def build_rerun_prompt(template: str, comment: str, previous: dict[str, Any] | None) -> str:
    """The text added to the first message. Fills both places in one pass."""
    answer: Any = "The earlier package was not provided."
    if previous:
        earlier = [h.get("comment") for h in previous.get("history") or []
                   if isinstance(h, dict) and h.get("comment") and h.get("comment") != comment]
        answer = _without_ids({"version": previous.get("version"), "diagnosis": previous["diagnosis"],
                               "recommendation": previous["recommendation"],
                               "earlier_reviewer_comments": earlier})
    before, rest = template.split("{{REVIEWER_COMMENT}}")
    middle, after = rest.split("{{PREVIOUS_JSON}}")
    # Escaping "<" stops either text from faking a closing tag.
    return (before + comment.replace("<", "\\u003c") + middle
            + dumps(answer, indent=2).replace("<", "\\u003c") + after)


def describe_changes(comment: str, response: str, previous: dict[str, Any] | None,
                     diagnosis: dict[str, Any], recommendation: dict[str, Any]) -> dict[str, Any]:
    """What changed since the last version. The differences are worked out by code, not by the AI."""
    differences = []
    if previous:
        old, old_plan = previous["diagnosis"], previous["recommendation"]
        for key in ("is_real_incident", "failure_class", "severity", "affected_component",
                    "incident_start_ts", "confidence", "root_cause"):
            if old.get(key) != diagnosis[key]:
                differences.append({"field": key, "before": old.get(key), "after": diagnosis[key]})

        def steps(plan: dict[str, Any]) -> list[Any]:
            return [a.get("proposed_change_text") for a in plan.get("proposed_actions") or []
                    if isinstance(a, dict)]
        if steps(old_plan) != steps(recommendation):
            differences.append({"field": "proposed_change_text", "before": steps(old_plan),
                                "after": steps(recommendation)})
    return {"previous_version": previous.get("version") if previous else None,
            "reviewer_comment": comment, "response_to_reviewer": response, "differences": differences}
