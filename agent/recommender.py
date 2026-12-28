"""Turns the model's draft into a recommendation in the exact contract format.

A recommendation is text for a human to read. Nothing here, or anywhere in the
agent, runs any part of it.
"""
from __future__ import annotations

from typing import Any

from .contract import RECOMMENDATION_FIELDS, as_number, plain_text

MIN_CONFIDENCE = 0.5
INVESTIGATE_FURTHER = "Investigate further"


def _text(value: Any, key: str = "") -> str:
    if key == "proposed_change_text":       # an exact change: keep every character
        return value.strip() if isinstance(value, str) else ""
    return plain_text(value)


def _texts(value: Any) -> list[str]:
    return [_text(v) for v in value if _text(v)] if isinstance(value, list) else []


def _rows(value: Any, keys: list[str]) -> list[dict[str, str]]:
    """Keep only the contract's keys, as text. Rows that are completely empty are dropped."""
    rows = [{k: _text(row.get(k), k) for k in keys} for row in (value if isinstance(value, list) else [])
            if isinstance(row, dict)]
    return [row for row in rows if any(row.values())]


def format_recommendation(incident_id: str, draft: dict[str, Any]) -> dict[str, Any]:
    impact = draft.get("impact") if isinstance(draft.get("impact"), dict) else {}
    confidence = as_number(draft.get("confidence"))
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        confidence = 0.0
    actions = _rows(draft.get("proposed_actions"),
                    ["description", "target_component", "change_type", "proposed_change_text"])
    values = {
        "incident_id": incident_id,
        "summary": _text(draft.get("summary")),
        "proposed_actions": [{"step": n, **action} for n, action in enumerate(actions, 1)],
        "risks": _rows(draft.get("risks"), ["risk", "likelihood", "mitigation"]),
        "impact": {
            "affected_components": _texts(impact.get("affected_components")),
            "affected_hubs_or_packages": _text(impact.get("affected_hubs_or_packages")),
            "expected_downtime": _text(impact.get("expected_downtime")),
            "business_impact": _text(impact.get("business_impact")),
        },
        "validation_approach": _texts(draft.get("validation_approach")),
        "rollback_plan": _texts(draft.get("rollback_plan")),
        "alternatives_considered": _rows(draft.get("alternatives_considered"), ["option", "why_not_chosen"]),
        "confidence": round(float(confidence), 2),
        "evidence_ids": _texts(draft.get("evidence_ids")),
    }
    return {key: values[key] for key in RECOMMENDATION_FIELDS}


def fallback_recommendation(diagnosis: dict[str, Any], reason: str) -> dict[str, Any]:
    """An honest recommendation for runs where the model did not deliver one."""
    component = diagnosis["affected_component"]
    needed = diagnosis["missing_evidence"] or ["A completed recommendation from the agent."]
    return format_recommendation(diagnosis["incident_id"], {
        "summary": f"{INVESTIGATE_FURTHER}. No fix is proposed, because the agent did not produce an "
                   f"acceptable plan ({reason}).",
        "proposed_actions": [{"description": f"Collect: {item}", "target_component": component,
                              "change_type": "ops",
                              "proposed_change_text": "No change. This is a read-only check."}
                             for item in needed],
        "risks": [{"risk": "The problem continues while the investigation goes on.",
                   "likelihood": "high" if diagnosis["is_real_incident"] else "low",
                   "mitigation": "Ask an engineer to look at the affected component now."}],
        "impact": {"affected_components": [component], "affected_hubs_or_packages": "not measured",
                   "expected_downtime": "none, because nothing is changed",
                   "business_impact": "not measured"},
        "validation_approach": ["Run the agent again, or check the listed evidence by hand."],
        "rollback_plan": ["Nothing to undo, because nothing is changed."],
        "alternatives_considered": [{"option": "Apply a fix now",
                                     "why_not_chosen": "There is no completed plan to support one."}],
        "confidence": min(diagnosis["confidence"], 0.49),
        "evidence_ids": diagnosis["evidence_ids"],
    })
