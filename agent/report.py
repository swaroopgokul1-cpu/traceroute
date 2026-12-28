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
    text = value if isinstance(value, str) else dumps(value)
    if len(text) > EXCERPT_CHARS:
        text = text[:EXCERPT_CHARS] + " ... (shortened, full version in trace.json)"
    return "```text\n" + text.replace("```", "'''") + "\n```"


def _recommendation(r: dict[str, Any], check: dict[str, Any]) -> list[str]:
    impact = r["impact"]
    out = ["", "## Recommendation (for a human to decide)", "",
           "**Nothing has been changed. The steps below are suggestions only.**", "",
           f"{_inline(r['summary'])}", "",
           f"Confidence in this plan: {r['confidence']:.2f} {_cite(r['evidence_ids'])}", "",
           "### Suggested steps", ""]
    if check["status"] == "replaced" and check["problems"]:
        out[-2:-2] = ["The agent's own plan was rejected by the checker and is not shown. Reasons:", "",
                      *[f"- {_inline(p)}" for p in check["problems"]], ""]
    for a in r["proposed_actions"]:
        out += [f"{a['step']}. **{_inline(a['description'])}** ({_inline(a['change_type'])}, "
                f"{_inline(a['target_component'])})", "", _code(a["proposed_change_text"]), ""]
    out += ["### Risks", "", "| Risk | Likelihood | How to reduce it |", "|---|---|---|"]
    out += [f"| {_inline(x['risk'])} | {_inline(x['likelihood'])} | {_inline(x['mitigation'])} |" for x in r["risks"]]
    out += ["", "### Impact", "",
            f"- Components: {_inline(', '.join(impact['affected_components']) or 'not stated')}",
            f"- Hubs or packages: {_inline(impact['affected_hubs_or_packages'] or 'not stated')}",
            f"- Expected downtime: {_inline(impact['expected_downtime'] or 'not stated')}",
            f"- Business impact: {_inline(impact['business_impact'] or 'not stated')}"]
    out += ["", "### How to check that it worked", ""] + [f"- {_inline(v)}" for v in r["validation_approach"]]
    out += ["", "### How to undo it", ""] + [f"- {_inline(v)}" for v in r["rollback_plan"]]
    out += ["", "### Alternatives considered", ""]
    return out + [f"- **{_inline(x['option'])}**: {_inline(x['why_not_chosen'])}" for x in r["alternatives_considered"]]


def build_report(alert: dict[str, Any], outcome: Outcome, evidence: dict[str, dict[str, Any]],
                 usage: dict[str, Any], changes: dict[str, Any] | None = None) -> str:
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

    if changes:
        out += ["", "## What changed after human review", "",
                f"**The reviewer said:** {_inline(changes['reviewer_comment'])}", "",
                f"**The agent answers:** {_inline(changes['response_to_reviewer'])}", ""]
        out += [f"- {_inline(c['field'])}: {_inline(c['before'])} → {_inline(c['after'])}"
                for c in changes["differences"]] or ["Nothing in the conclusion or the plan changed."]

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

    out += _recommendation(outcome.recommendation, outcome.plan_check)

    out += ["", "## Evidence", ""]
    shown = {*d["evidence_ids"], *outcome.recommendation["evidence_ids"]}   # the plan may cite more, such as a count
    for eid in sorted((e for e in shown if e in evidence), key=lambda e: int(e[1:])):
        record = evidence[eid]
        flag = " (contains suspicious text, not trusted)" if record.get("suspicious_content") else ""
        out += [f"### {eid}: {record['tool']}{flag}", "", "Arguments:", "", _code(record["args"]), "",
                "Result:", "", _code(record["result"]), ""]
    if not shown:
        out += ["No evidence is cited.", ""]

    out += ["## Run details", "",
            f"- Model: {_inline(usage['model_version'] or usage['model'])} ({usage['provider']})",
            f"- Settings: temperature {usage['temperature']}, seed {usage['seed']}, thinking level {_inline(usage['effort'])}",
            f"- Prompts: version {usage['prompt_version']}",
            f"- Tools: {usage['tools_module']}, {usage['tool_calls']} data tool calls, {usage['llm_calls']} AI calls",
            f"- Tokens: {usage['input_tokens']} in, {usage['output_tokens']} out",
            f"- Time: {usage['time_taken_seconds']} s",
            f"- Ended because: {_inline(outcome.stop_reason)}", ""]
    return "\n".join(out)
