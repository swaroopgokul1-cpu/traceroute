"""Turns a finished investigation into a readable Markdown report."""
from __future__ import annotations

from typing import Any

from .contract import dumps
from .loop import Outcome

EXCERPT_CHARS = 700


def _inline(value: Any) -> str:
    """One-line text that cannot break the table or inject markup."""
    text = " ".join(str(value).split())
    for char in ("\\", "|", "<", "`", "*", "["):
        text = text.replace(char, {"<": "&lt;", "[": "\\["}.get(char, "\\" + char))
    return text


def _cite(ids: list[str]) -> str:
    return "(" + ", ".join(ids) + ")" if ids else ""


def _code(value: Any) -> str:
    text = dumps(value)
    if len(text) > EXCERPT_CHARS:
        text = text[:EXCERPT_CHARS] + " ... (shortened, full version in trace.json)"
    return "```text\n" + text.replace("```", "'''") + "\n```"


def build_report(alert: dict[str, Any], outcome: Outcome, evidence: dict[str, dict[str, Any]],
                 usage: dict[str, Any]) -> str:
    v, d = outcome.verification, outcome.verification.diagnosis
    verdict = "Real incident" if d["is_real_incident"] else "Not an incident"
    out = [f"# Incident report: {_inline(d['incident_id'])}", "",
           f"**{verdict}. Diagnosis {v.status}, confidence {d['confidence']:.2f}.**", "",
           "| | |", "|---|---|"]
    for label, value in [
            ("Alert", f"{alert.get('metric')} = {alert.get('value')} (baseline {alert.get('baseline')}) at {alert.get('ts')}"),
            ("Failure class", d["failure_class"]), ("Severity", d["severity"]),
            ("Affected component", d["affected_component"]),
            ("Problem began", d["incident_start_ts"] or "not established")]:
        out.append(f"| {label} | {_inline(value)} |")

    out += ["", "## Root cause", "", f"{_inline(d['root_cause'])}"]
    if v.reasons:
        out += ["", "Why this is inconclusive:", ""] + [f"- {_inline(r)}" for r in v.reasons]

    if d["causal_chain"]:
        out += ["", "## Causal chain", ""]
        out += [f"{i}. {_inline(c['claim'])} {_cite(c['evidence_ids'])}"
                for i, c in enumerate(d["causal_chain"], 1)]
    if d["timeline"]:
        out += ["", "## Timeline (UTC)", ""]
        out += [f"- **{t['ts']}** {_inline(t['event'])} ({t['evidence_id']})" for t in d["timeline"]]
    if outcome.hypotheses:
        out += ["", "## Hypotheses considered", "", "| Hypothesis | Status | Evidence |", "|---|---|---|"]
        out += [f"| {_inline(h.get('statement'))} | {_inline(h.get('status'))} | "
                f"{', '.join(h.get('evidence_ids') or []) or 'none'} |" for h in outcome.hypotheses]

    out += ["", "## Missing evidence", ""]
    out += [f"- {_inline(m)}" for m in d["missing_evidence"]] or ["None listed."]
    if v.rejected_claims:
        out += ["", "## Claims removed by the verifier", ""]
        out += [f"- {_inline(r['claim'] or '(empty)')} (cited: {_inline(', '.join(map(str, r['cited'])) or 'nothing')})"
                for r in v.rejected_claims]

    out += ["", "## Evidence", ""]
    for eid in d["evidence_ids"]:
        record = evidence[eid]
        flag = " (contains suspicious text, not trusted)" if record.get("suspicious_content") else ""
        out += [f"### {eid}: {record['tool']}{flag}", "", "Arguments:", "", _code(record["args"]), "",
                "Result:", "", _code(record["result"]), ""]
    if not d["evidence_ids"]:
        out += ["No evidence is cited.", ""]

    out += ["## Run details", "",
            f"- Model: {_inline(usage['model_version'] or usage['model'])}, prompt version {usage['prompt_version']}",
            f"- Tools: {usage['tools_module']}, {usage['tool_calls']} data tool calls",
            f"- Tokens: {usage['input_tokens']} in, {usage['output_tokens']} out",
            f"- Time: {usage['time_taken_seconds']} s",
            f"- Ended because: {_inline(outcome.stop_reason)}", ""]
    return "\n".join(out)
