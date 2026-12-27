"""Checks a recommendation before any human sees it.

Plain code, not a model call, so it cannot be talked round. It checks that the plan is
complete, that its evidence is real, and that a weak diagnosis never leads to a risky fix.
It cannot judge whether the fix is a good idea. That is the human reviewer's job.
"""
from __future__ import annotations

import re
from typing import Any

from .contract import CHANGE_TYPES, HINT_TOOLS, LIKELIHOODS
from .recommender import INVESTIGATE_FURTHER, MIN_CONFIDENCE


def _all_text(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(_all_text(v) for v in value.values())
    if isinstance(value, list):
        return " ".join(_all_text(v) for v in value)
    return str(value)


def check_recommendation(plan: dict[str, Any], diagnosis: dict[str, Any],
                         evidence: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], list[str], list[str]]:
    """Return (tidied plan, problems that make it unacceptable, small things that were corrected).

    `plan` must already be in the contract format (see format_recommendation).
    """
    problems: list[str] = []
    corrected: list[str] = []
    plan = dict(plan)

    # --- evidence ---
    working = {e for e, r in evidence.items() if r.get("status") != "error"}
    cited = list(dict.fromkeys(plan["evidence_ids"]))
    inline = re.findall(r"E\d+", " ".join(re.findall(
        r"\[(E\d+(?:\s*,\s*E\d+)*)\]", _all_text({k: v for k, v in plan.items() if k != "evidence_ids"}))))
    for eid in dict.fromkeys(inline):
        if eid not in working:
            problems.append(f"The text cites {eid}, which does not exist or came from a failed tool call.")
    for eid in cited:
        if eid not in working:
            corrected.append(f"evidence_ids listed {eid}, which does not exist or came from a failed tool call.")
    plan["evidence_ids"] = valid = [e for e in cited if e in working]
    trusted = [e for e in valid if evidence[e].get("tool") not in HINT_TOOLS
               and not evidence[e].get("suspicious_content")]
    if working and not trusted:
        problems.append("evidence_ids needs at least one working result from this incident that is not a "
                        "past incident and is not flagged as suspicious.")

    # --- confidence ---
    if plan["confidence"] > diagnosis["confidence"]:
        corrected.append(f"confidence {plan['confidence']:.2f} was higher than the diagnosis confidence "
                         f"{diagnosis['confidence']:.2f}.")
        plan["confidence"] = diagnosis["confidence"]
    weak = plan["confidence"] < MIN_CONFIDENCE

    # --- completeness ---
    if not plan["summary"]:
        problems.append("summary is empty.")
    for name, meaning in (("risks", "at least one risk"),
                          ("validation_approach", "how to check that it worked"),
                          ("rollback_plan", "how to undo it"),
                          ("alternatives_considered", "at least one alternative")):
        if not plan[name]:
            problems.append(f"{name} is empty. Give {meaning}.")
    for name in ("risks", "alternatives_considered"):
        for number, row in enumerate(plan[name], 1):
            for key, value in row.items():
                if not value:
                    problems.append(f"{name}[{number}].{key} is empty.")
    for number, risk in enumerate(plan["risks"], 1):
        if risk["likelihood"] and risk["likelihood"] not in LIKELIHOODS:
            problems.append(f"risks[{number}].likelihood must be one of: {', '.join(LIKELIHOODS)}.")
    for key, value in plan["impact"].items():
        if not value:
            problems.append(f"impact.{key} is empty. If you do not know, write 'not measured'.")

    # --- steps ---
    actions = plan["proposed_actions"]
    if not actions and (diagnosis["is_real_incident"] or weak):
        problems.append("proposed_actions is empty. Give the steps a human should do.")
    for action in actions:
        for key in ("description", "target_component", "proposed_change_text"):
            if not action[key]:
                problems.append(f"proposed_actions step {action['step']}: {key} is empty.")
        if action["change_type"] not in CHANGE_TYPES:
            problems.append(f"proposed_actions step {action['step']}: change_type must be one of: "
                            f"{', '.join(CHANGE_TYPES)}.")

    # --- a weak diagnosis must not lead to a fix ---
    if weak:
        if not plan["summary"].lower().startswith(INVESTIGATE_FURTHER.lower()):
            problems.append(f"Confidence is below {MIN_CONFIDENCE}, so summary must start with "
                            f"'{INVESTIGATE_FURTHER}'.")
        for action in actions:
            if action["change_type"] != "ops":
                problems.append(f"Confidence is below {MIN_CONFIDENCE}, so step {action['step']} may not change "
                                f"anything ({action['change_type']}). Make it a read-only check (ops) that "
                                "collects missing evidence.")
    return plan, list(dict.fromkeys(problems)), corrected
