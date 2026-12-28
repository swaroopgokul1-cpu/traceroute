"""TraceRoute approval dashboard. Start it with: python -m dashboard

It shows what the agent found and suggested. It never applies a fix.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from approval.package import dicts, listed, percent  # noqa: E402
from dashboard import data  # noqa: E402
from dashboard.decision import show_decision_panel, show_message  # noqa: E402
from dashboard.demo import show_demo_panel  # noqa: E402

STATUS = {      # status: (text, colour, icon)
    "pending": ("Waiting for a decision", "orange", ":material/hourglass_top:"),
    "approved": ("Approved for a human to apply", "green", ":material/check_circle:"),
    "rejected": ("Rejected", "red", ":material/cancel:"),
    "sent_back": ("Sent back to the agent", "blue", ":material/undo:"),
}
DECISIONS = {"approve": "Approved", "reject": "Rejected", "send_back": "Sent back"}
SEVERITY = {"critical": "red", "high": "red", "medium": "orange", "low": "blue", "none": "gray"}
MAX_ROWS = 200


# ---------------------------------------------------------------- small helpers

def safe(value: Any, empty: str = "Not stated") -> str:
    """Plain text only: logs and AI text cannot add links, pictures or formatting."""
    text = " ".join(str("" if value is None else value).split())
    text = re.sub(r"(?<=:)(?=//)|(?<=www)(?=\.)", "\u200b", text, flags=re.I)     # stops automatic links
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text) or empty


def words(value: Any) -> str:
    """config_change -> Config change"""
    return str(value or "not stated").replace("_", " ").capitalize()


def when(value: Any) -> str:
    """2026-12-24T08:17:03Z -> 24 Dec 2026, 08:17:03 UTC"""
    found = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d:\d\d)", str(value or ""))
    if not found:
        return "Not established"
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    year, month, day, clock = found.groups()
    return f"{int(day)} {months[int(month) - 1]} {year}, {clock} UTC"


def show_status(status: str) -> None:
    text, colour, icon = STATUS.get(status, (words(status), "gray", None))
    st.badge(text, color=colour, icon=icon)


def show_list(items: Any, numbered: bool = False) -> None:
    items = [items] if isinstance(items, str) else items or []
    if not items:
        st.caption("Not provided.")
    st.markdown("\n".join(f"{n}. {safe(i)}" if numbered else f"- {safe(i)}"
                          for n, i in enumerate(items, 1)))


def cites(ids: Any) -> str:
    ids = [str(i) for i in ids or []]
    return f" :gray[({safe(', '.join(ids))})]" if ids else ""


# ---------------------------------------------------------------- page 1: all incidents

def incident_list(items: list[dict[str, Any]]) -> None:
    st.header("Incidents")
    if not items:
        st.info("There are no incidents yet. Use the live demo buttons, or make a sample with: "
                "python -m approval.samples.demo_package")
        return
    waiting = sum(p.get("status") == "pending" for p in items)
    st.caption(f"{len(items)} in total, {waiting} waiting for a human decision")
    for item in items:
        diagnosis = item.get("diagnosis") or {}
        with st.container(border=True):
            left, right = st.columns([5, 1], vertical_alignment="center")
            with left:
                show_status(item.get("status"))
                real = diagnosis.get("is_real_incident")
                title = words(diagnosis.get("failure_class")) if real else "Not a real incident"
                st.markdown(f"**{safe(title)}** in **{safe(diagnosis.get('affected_component'))}**")
                st.markdown(safe(diagnosis.get("root_cause")))
                st.caption(safe(f"{item['incident_id']}, version {item.get('version')}, "
                                f"{when(item.get('created_ts'))}"))
            if right.button("Open", key=item["incident_id"], width="stretch"):
                st.query_params["incident"] = item["incident_id"]
                st.rerun()


# ---------------------------------------------------------------- page 2: one incident

def incident_page(item: dict[str, Any]) -> None:
    diagnosis, advice = item.get("diagnosis") or {}, item.get("recommendation") or {}
    trace = data.trace_of(item)

    if st.button("All incidents", icon=":material/arrow_back:"):
        st.query_params.clear()
        st.rerun()
    st.header(safe(item["incident_id"]))
    show_status(item.get("status"))
    st.caption(f"Version {item.get('version')}, created {when(item.get('created_ts'))}")

    with st.sidebar:
        show_decision_panel(item)

    show_alert(data.mask(trace.get("alert")) or {})
    show_diagnosis(diagnosis)
    names = ["Recommendation", f"Evidence ({len(item.get('evidence') or [])})", "Timeline",
             "Reasoning trace", "Decisions"]
    advice_tab, evidence_tab, timeline_tab, trace_tab, history_tab = st.tabs(names)
    with advice_tab:
        show_recommendation(advice)
    with evidence_tab:
        show_evidence(item.get("evidence") or [], data.tool_calls(trace))
    with timeline_tab:
        show_timeline(diagnosis)
    with trace_tab:
        show_trace(trace, item.get("usage") or {})
    with history_tab:
        show_history(item.get("history") or [])


def show_alert(alert: dict[str, Any]) -> None:
    with st.container(border=True):
        st.markdown(":gray[THE ALERT THAT STARTED IT]")
        st.markdown(f"**{safe(alert.get('message'), 'The alert could not be read')}**")
        if alert:
            st.caption(safe(f"{alert.get('metric')} was {alert.get('value')}, normally "
                            f"{alert.get('baseline')}. Raised {when(alert.get('ts'))}"))


def show_diagnosis(diagnosis: dict[str, Any]) -> None:
    st.subheader("Diagnosis")
    what, where, sure = st.columns([3, 2, 2])
    with what.container(border=True, height="stretch"):
        st.markdown(":gray[WHAT]")
        real = diagnosis.get("is_real_incident")
        st.markdown(f"#### {safe(words(diagnosis.get('failure_class'))) if real else 'Not a real incident'}")
        severity = str(diagnosis.get("severity") or "none")
        st.badge(f"Severity: {severity}", color=SEVERITY.get(severity, "gray"))
    with where.container(border=True, height="stretch"):
        st.markdown(":gray[WHERE]")
        st.markdown(f"#### {safe(diagnosis.get('affected_component'))}")
        st.caption(f"Began {when(diagnosis.get('incident_start_ts'))}")
    with sure.container(border=True, height="stretch"):
        st.markdown(":gray[CONFIDENCE]")
        confidence = diagnosis.get("confidence")
        st.markdown(f"#### {safe(percent(confidence))}")
        if isinstance(confidence, (int, float)):
            st.progress(min(1.0, max(0.0, float(confidence))))
    with st.container(border=True):
        st.markdown(":gray[WHY]")
        st.markdown(safe(diagnosis.get("root_cause")))
        chain = dicts(diagnosis.get("causal_chain"))
        if chain:
            with st.expander("From cause to symptom"):
                st.markdown("\n".join(f"{n}. {safe(c.get('claim'))}{cites(c.get('evidence_ids'))}"
                                      for n, c in enumerate(chain, 1)))
        if diagnosis.get("missing_evidence"):
            st.warning("The agent says this evidence is still missing:")
            show_list(diagnosis["missing_evidence"])


def show_recommendation(advice: dict[str, Any]) -> None:
    if not advice:
        st.info("The agent has not suggested a fix for this incident.")
        return
    st.markdown(safe(advice.get("summary")))
    st.caption(f"Confidence in this recommendation: {percent(advice.get('confidence'))}")

    st.markdown("##### Suggested fix")
    st.caption("Text for a human to read. TraceRoute never runs it.")
    for action in dicts(advice.get("proposed_actions")):
        with st.container(border=True):
            st.markdown(f"**{safe(action.get('step'))}\\. {safe(action.get('description'))}**")
            st.caption(safe(f"{words(action.get('change_type'))} change in {action.get('target_component')}"))
            if action.get("proposed_change_text"):
                st.code(str(action["proposed_change_text"]), language=None, wrap_lines=True)
    if not dicts(advice.get("proposed_actions")):
        st.caption("No action is proposed.")

    st.markdown("##### Risks")
    risks = dicts(advice.get("risks"))
    for risk in risks:
        level = str(risk.get("likelihood") or "not stated")
        with st.container(border=True):
            st.badge(f"Likelihood: {level}", color=SEVERITY.get(level, "gray"))
            st.markdown(f"**{safe(risk.get('risk'))}**")
            st.markdown(f"How to reduce it: {safe(risk.get('mitigation'))}")
    if not risks:
        st.caption("Not provided.")

    st.markdown("##### Impact")
    impact = advice.get("impact") if isinstance(advice.get("impact"), dict) else {}
    st.markdown("\n".join([
        f"- **Components:** {safe(listed(impact.get('affected_components')))}",
        f"- **Hubs or packages:** {safe(listed(impact.get('affected_hubs_or_packages')))}",
        f"- **Downtime:** {safe(impact.get('expected_downtime'))}",
        f"- **Business:** {safe(impact.get('business_impact'))}"]))

    check, undo = st.columns(2)
    with check:
        st.markdown("##### How to check that it worked")
        show_list(advice.get("validation_approach"), numbered=True)
    with undo:
        st.markdown("##### How to undo it")
        show_list(advice.get("rollback_plan"), numbered=True)

    st.markdown("##### Other options the agent considered")
    others = dicts(advice.get("alternatives_considered"))
    show_list([f"{o.get('option')}. Not chosen because: {o.get('why_not_chosen')}" for o in others])


def show_evidence(evidence: list[dict[str, Any]], calls: dict[str, dict[str, Any]]) -> None:
    st.caption("Everything the agent's answer is based on. Click an item to see what it really saw.")
    if not evidence:
        st.caption("No evidence was cited.")
    for entry in evidence:
        call = calls.get(entry["evidence_id"])
        looked = data.looked_at(call["tool"], call.get("args") or {}) if call else "nowhere: not in the trace"
        with st.expander(f"**{safe(entry['evidence_id'])}** from {safe(looked)}"):
            if not call:
                st.error("This evidence is not in the trace. Treat the claim as unsupported.")
                continue
            st.markdown(safe(entry["short_summary"]))
            args = {k: v for k, v in (call.get("args") or {}).items() if v is not None}
            if args.get("query"):
                st.code(str(args["query"]), language="sql", wrap_lines=True)
            else:
                st.caption(safe(", ".join(f"{k}: {v}" for k, v in args.items())))
            show_result(call.get("result"))


def show_result(result: Any) -> None:
    rows = dicts(result) if isinstance(result, list) else []
    if rows:
        # Mixed values as text, so every table can be drawn.
        table = [{k: v if isinstance(v, (int, float)) and not isinstance(v, bool)
                  else "" if v is None else str(v) for k, v in row.items()} for row in rows[-MAX_ROWS:]]
        for column in {k for row in table for k in row}:
            if any(isinstance(row.get(column), str) for row in table):
                for row in table:
                    row[column] = str(row.get(column, ""))
        st.dataframe(table, hide_index=True, width="stretch")
        if len(rows) > MAX_ROWS:
            st.caption(f"The last {MAX_ROWS} of {len(rows)} rows.")
    elif isinstance(result, dict) and result:
        st.json(result)
    else:
        st.caption("The tool returned no rows.")


def show_timeline(diagnosis: dict[str, Any]) -> None:
    events = dicts(diagnosis.get("timeline"))
    if not events:
        st.caption("No timeline was given.")
    for event in sorted(events, key=lambda e: str(e.get("ts"))):
        time, text = st.columns([1, 3])
        time.markdown(f":gray[{when(event.get('ts'))}]")
        text.markdown(safe(event.get("event")) + cites([event["evidence_id"]] if event.get("evidence_id") else []))


def show_trace(trace: dict[str, Any], usage: dict[str, Any]) -> None:
    steps = data.steps_of(trace)
    if not steps:
        st.warning("The reasoning trace could not be read.")
        return
    st.caption(safe(f"Model {usage.get('model')}, {usage.get('tool_calls')} tool calls, "
                    f"{usage.get('input_tokens')} tokens in, {usage.get('output_tokens')} tokens out"))
    phase = None
    for number, step in enumerate(steps, 1):
        if step["phase"] != phase:
            phase = step["phase"]
            st.markdown(f"##### {safe(phase)}")
        st.markdown(f"**{number}\\.** {safe(step['title'])}{cites(step['evidence_ids'])}")
        if step["lines"]:
            show_list(step["lines"])


def show_history(history: list[dict[str, Any]]) -> None:
    if not history:
        st.caption("No human has decided yet.")
    for entry in reversed(history):
        with st.container(border=True):
            decision = DECISIONS.get(entry.get("decision"), words(entry.get("decision")))
            st.markdown(f"**{safe(decision)}** by **{safe(entry.get('reviewer'))}**")
            st.markdown(safe(entry.get("comment"), "No comment"))
            st.caption(when(entry.get("ts")))


# ---------------------------------------------------------------- start

def main() -> None:
    st.set_page_config(page_title="TraceRoute", page_icon=":material/route:", layout="centered")
    st.title("TraceRoute")
    st.info("**Advisor only: no changes are ever applied.** The agent suggests. A human decides.",
            icon=":material/shield_person:")
    show_message()
    items = data.packages()
    wanted = st.query_params.get("incident")
    chosen = next((p for p in items if p["incident_id"] == wanted), None)
    if chosen:
        incident_page(chosen)
        return
    with st.sidebar:
        show_demo_panel(safe)
    if wanted:
        st.warning("That incident was not found.")
    incident_list(items)


main()
