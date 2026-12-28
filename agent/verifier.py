"""Checks a draft diagnosis against the evidence that was actually retrieved.

This is plain code, not a model call, so its result cannot be talked round.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from .contract import DIAGNOSIS_FIELDS, HINT_TOOLS, SEVERITIES, UNKNOWN, parse_ts, to_iso

MIN_CONFIDENCE = 0.5
INCONCLUSIVE_PREFIX = "INCONCLUSIVE. Leading explanation, not established: "


@dataclass
class Verification:
    status: str                       # "supported" or "inconclusive"
    diagnosis: dict[str, Any]         # exact contract format
    problems: list[str] = field(default_factory=list)   # fixable; sent back to the agent
    reasons: list[str] = field(default_factory=list)    # why it is inconclusive
    rejected_claims: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {"status": self.status, "reasons": self.reasons, "problems": self.problems,
                "rejected_claims": self.rejected_claims}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _items(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def verify(draft: dict[str, Any], evidence: dict[str, dict[str, Any]], incident_id: str,
           alert_ts: str, failure_classes: list[str], benign_classes: set[str]) -> Verification:
    problems: list[str] = []
    reasons: list[str] = []
    rejected: list[dict[str, Any]] = []
    missing = [_text(m) for m in _items(draft.get("missing_evidence")) if _text(m)]
    hints = {e for e, record in evidence.items() if record.get("tool") in HINT_TOOLS}
    usable = {e for e, record in evidence.items() if record.get("status") != "error"} - hints
    flagged = {e for e, record in evidence.items() if record.get("suspicious_content")}

    def check_ids(label: str, ids: Any, text: str) -> list[str]:
        """Return the valid IDs, noting every ID that cannot support a claim."""
        cited = [str(i).strip() for i in _items(ids)]
        inline = re.findall(r"E\d+", " ".join(re.findall(r"\[(E\d+(?:\s*,\s*E\d+)*)\]", text)))
        for eid in dict.fromkeys(cited + inline):
            if eid not in evidence:
                problems.append(f"{label} cites {eid}, which does not exist.")
            elif eid in hints:
                problems.append(f"{label} cites {eid}, a past incident. Past incidents are hints, not proof. "
                                "Cite evidence from this incident.")
            elif eid not in usable:
                problems.append(f"{label} cites {eid}, but that tool call failed, so it supports nothing.")
        bad_inline = [e for e in inline if e not in usable]
        return [] if bad_inline else [e for e in dict.fromkeys(cited) if e in usable]

    def ids_of(item: dict[str, Any]) -> list[Any]:
        """causal_chain items cite evidence_ids; timeline items cite one evidence_id."""
        return [item["evidence_id"]] if item.get("evidence_id") else _items(item.get("evidence_ids"))

    def check_claims(name: str, text_key: str) -> list[dict[str, Any]]:
        kept = []
        for number, item in enumerate(_items(draft.get(name)), 1):
            item = item if isinstance(item, dict) else {}
            text, label = _text(item.get(text_key)), f"{name}[{number}]"
            valid = check_ids(label, ids_of(item), text)
            if text and valid:
                kept.append({**item, text_key: text, "evidence_ids": valid})
            else:
                if not ids_of(item):
                    problems.append(f"{label} cites no evidence.")
                rejected.append({"where": label, "claim": text, "cited": ids_of(item)})
        return kept

    # --- claims ---
    chain_total = len(_items(draft.get("causal_chain")))
    chain = [{"claim": c["claim"], "evidence_ids": c["evidence_ids"]}
             for c in check_claims("causal_chain", "claim")]
    timeline = []
    for item in check_claims("timeline", "event"):
        when = parse_ts(item.get("ts"))
        if when is None:
            problems.append(f"Timeline entry '{item['event'][:60]}' has an invalid ts.")
            rejected.append({"where": "timeline", "claim": item["event"], "cited": item["evidence_ids"]})
        else:
            timeline.append({"ts": to_iso(when), "event": item["event"],
                             "evidence_id": item["evidence_ids"][0]})
    timeline.sort(key=lambda entry: entry["ts"])

    root_cause = _text(draft.get("root_cause"))
    root_ids = check_ids("root_cause", draft.get("evidence_ids"), root_cause)
    if not root_cause:
        problems.append("root_cause is empty.")
        reasons.append("No root cause was given.")
        missing.append("Evidence that identifies the root cause.")
    if not root_ids:
        reasons.append("The root cause has no valid supporting evidence.")
        missing.append("Retrieved evidence that directly supports the root cause.")
        if root_cause:
            problems.append("root_cause needs at least one valid evidence ID in evidence_ids.")
            rejected.append({"where": "root_cause", "claim": root_cause,
                             "cited": _items(draft.get("evidence_ids"))})

    elif set(root_ids) <= flagged:
        problems.append("root_cause rests only on results flagged as suspicious. Confirm it with a "
                        "result that is not flagged.")
        reasons.append("The root cause rests only on results that contain suspicious text.")
        missing.append("Evidence for the root cause from a source without suspicious text.")

    # --- labels ---
    is_real = draft.get("is_real_incident")
    if not isinstance(is_real, bool):
        problems.append("is_real_incident must be true or false.")
        is_real = True  # never dismiss an alert by default
    failure_class = draft.get("failure_class")
    if failure_class not in failure_classes:
        problems.append(f"failure_class '{failure_class}' is not in the checklist.")
        failure_class = UNKNOWN
    severity = draft.get("severity")
    if severity not in SEVERITIES:
        problems.append(f"severity '{severity}' is not valid.")
        severity = "medium" if is_real else "none"
    if is_real and failure_class in benign_classes:
        problems.append(f"failure_class '{failure_class}' contradicts is_real_incident=true.")
        reasons.append("The incident verdict and the failure class contradict each other.")
        missing.append("Evidence that settles whether this is a real incident.")
    if failure_class == UNKNOWN:
        reasons.append("No failure class is supported by the evidence.")
        missing.append("Evidence that identifies the class of failure.")

    # --- chain completeness ---
    if len(chain) < chain_total:
        reasons.append("At least one step of the causal chain has no valid evidence.")
        missing.append("Evidence for the causal steps that were rejected.")
    elif is_real and not chain:
        problems.append("causal_chain is empty for a real incident.")
        reasons.append("There is no causal chain linking the cause to the symptom.")
        missing.append("Evidence that links the root cause to the alerting symptom.")

    # --- start time ---
    raw_start = draft.get("incident_start_ts")
    start = parse_ts(raw_start)
    alert_time = parse_ts(alert_ts)
    if raw_start is not None and start is None:
        problems.append("incident_start_ts is not a valid ISO 8601 time.")
    elif start and alert_time and start > alert_time:
        problems.append("incident_start_ts is after the alert was raised.")
        start = None
    if is_real and start is None:
        missing.append("Data that shows when the problem began.")

    # --- confidence ---
    confidence = draft.get("confidence")
    if (isinstance(confidence, bool) or not isinstance(confidence, (int, float))
            or not math.isfinite(confidence) or not 0 <= confidence <= 1):
        problems.append("confidence must be a number from 0 to 1.")
        confidence = 0.0
    if confidence < MIN_CONFIDENCE:
        reasons.append(f"Confidence {confidence:.2f} is below {MIN_CONFIDENCE}.")
        if not missing:
            missing.append("Evidence that separates the leading explanation from the alternatives.")

    status = "inconclusive" if reasons else "supported"
    if status == "inconclusive":
        # Unsupported results must never look confident to anyone reading the JSON.
        confidence = min(float(confidence), 0.49)
        root_cause = INCONCLUSIVE_PREFIX + (root_cause or "none found.")

    cited = root_ids + [e for c in chain for e in c["evidence_ids"]] + [t["evidence_id"] for t in timeline]
    values = {
        "incident_id": incident_id,
        "is_real_incident": is_real,
        "failure_class": failure_class,
        "severity": severity,
        "affected_component": _text(draft.get("affected_component")) or UNKNOWN,
        "incident_start_ts": to_iso(start) if start else None,
        "root_cause": root_cause,
        "causal_chain": chain,
        "confidence": round(float(confidence), 2),
        "evidence_ids": sorted(set(cited), key=lambda e: int(e[1:])),
        "missing_evidence": list(dict.fromkeys(missing)),
        "timeline": timeline,
    }
    return Verification(status, {k: values[k] for k in DIAGNOSIS_FIELDS},
                        list(dict.fromkeys(problems)), reasons, rejected)
