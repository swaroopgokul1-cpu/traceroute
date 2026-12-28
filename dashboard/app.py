"""TraceRoute approval dashboard. Start it with: python -m dashboard

It shows what the agent found and suggested. It never applies a fix.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from approval.package import dicts, listed  # noqa: E402
from dashboard import data  # noqa: E402
from dashboard.decision import show_decision_panel  # noqa: E402
from dashboard.demo import show_demo_panel  # noqa: E402
from dashboard.ui import (CSS, HEADER, how_sure, kind, place, safe, show_facts, show_list,  # noqa: E402
                          show_status, show_stops, sources, when, words)

DECISIONS = {"approve": "Approved", "reject": "Rejected", "send_back": "Sent back"}
LIKELY = {"high": "red", "medium": "orange", "low": "blue"}
MAX_ROWS = 200
GLOSSARY = """
- **Incident:** something in the parcel system stopped working as it should.
- **Alert:** an automatic message that says a number looks wrong. It does not say why.
- **Agent:** an AI that looks for the cause. It can read the system but cannot change it.
- **Proof (E1, E2 ...):** the exact logs or data the agent looked at. Open them to check its work.
- **Rollback:** how to undo a fix if it makes things worse.
- **Delivery updates (etl):** the program that turns parcel scans into delivery times.
- **Scan intake (ingestion):** the program that receives scans from the hubs.
"""


# ---------------------------------------------------------------- page 1: home

def home_page(items: list[dict[str, Any]]) -> None:
    st.title("What broke, and what should we do?")
    st.markdown("When a parcel system goes wrong, TraceRoute finds the cause, shows its proof and "
                "suggests a fix. You make the final decision.")
    show_demo_panel()

    waiting = [p for p in items if p.get("status") in ("pending", "sent_back")]
    closed = [p for p in items if p not in waiting]
    st.header(f"Needs your decision ({len(waiting)})")
    if not waiting:
        st.markdown("Nothing is waiting for you.")
    for item in waiting:
        incident_row(item, "Review")
    if closed:
        st.header(f"Already decided ({len(closed)})")
        for item in closed:
            incident_row(item, "View")
    if not items:
        st.caption("To see examples, run: python -m approval.samples.load")
    with st.expander("New here? What the words mean", icon=":material/help:"):
        st.markdown(GLOSSARY)


def incident_row(item: dict[str, Any], label: str) -> None:
    diagnosis = item.get("diagnosis") or {}
    with st.container(key=f"row-{item['incident_id']}"):
        text, action = st.columns([5, 1], vertical_alignment="center")
        with text:
            st.markdown(f"#### {safe(kind(diagnosis))}")
            st.markdown(safe(diagnosis.get("root_cause")))
            with st.container(horizontal=True, vertical_alignment="center"):
                if item.get("status") != "pending":      # the heading already says these are waiting
                    show_status(item.get("status"))
                name, technical = place(diagnosis.get("affected_component"))
                st.caption(safe(f"{name}{f' ({technical})' if technical else ''}, {when(item.get('created_ts'))}"))
        if action.button(label, key=item["incident_id"], width="stretch",
                         type="primary" if label == "Review" else "secondary"):
            st.query_params["incident"] = item["incident_id"]
            st.rerun()


# ---------------------------------------------------------------- page 2: one incident

def incident_page(item: dict[str, Any]) -> None:
    diagnosis, advice = item.get("diagnosis") or {}, item.get("recommendation") or {}
    trace = data.trace_of(item)

    if st.button("All incidents", icon=":material/arrow_back:", type="tertiary"):
        st.query_params.clear()
        st.rerun()
    st.title(safe(kind(diagnosis)))
    with st.container(horizontal=True, vertical_alignment="center"):
        show_status(item.get("status"))
        st.caption(safe(f"{item['incident_id']}, version {item.get('version')}, {when(item.get('created_ts'))}"))

    main, side = st.columns([2.3, 1], gap="large")
    with side, st.container(border=True, key="decide"):
        show_decision_panel(item)
    with main:
        show_diagnosis(diagnosis, data.mask(trace.get("alert")) or {})
        show_recommendation(advice)
        show_proof(item, trace)


def show_diagnosis(diagnosis: dict[str, Any], alert: dict[str, Any]) -> None:
    st.header("What happened")
    where, technical = place(diagnosis.get("affected_component"))
    sure, number = how_sure(diagnosis.get("confidence"))
    show_facts([
        ("Where", where, technical),
        ("How serious", words(diagnosis.get("severity")), ""),
        ("Started", when(diagnosis.get("incident_start_ts")), ""),
        ("How sure is the agent?", sure, number)])
    st.markdown(f"**Alert:** {safe(alert.get('message'), 'The alert could not be read')}")
    st.markdown(f"**Cause:** {safe(diagnosis.get('root_cause'))}")
    chain = dicts(diagnosis.get("causal_chain"))
    if chain:
        st.markdown("#### How the problem spread")
        show_stops([(str(c.get("claim") or "Not stated"), sources(c.get("evidence_ids"))) for c in chain])
    if diagnosis.get("missing_evidence"):
        st.warning("The agent says it could not find this evidence:")
        show_list(diagnosis["missing_evidence"])


def show_recommendation(advice: dict[str, Any]) -> None:
    st.header("Suggested fix")
    if not advice:
        st.info("The agent has not suggested a fix for this incident.")
        return
    st.markdown(safe(advice.get("summary")))
    sure, number = how_sure(advice.get("confidence"))
    st.caption(safe(f"The agent is {sure.lower()} about this advice ({number}). "
                    "It is only text. TraceRoute never runs it.") if number
               else "This is only text. TraceRoute never runs it.")

    actions = dicts(advice.get("proposed_actions"))
    for action in actions:
        st.markdown(f"**Step {safe(action.get('step'))}: {safe(action.get('description'))}**")
        if action.get("proposed_change_text"):
            st.code(str(action["proposed_change_text"]), language=None, wrap_lines=True)
        name, _ = place(action.get("target_component"))
        st.caption(safe(f"{words(action.get('change_type'))} change in {name}"))
    if not actions:
        st.markdown("No action is proposed.")

    st.markdown("#### What could go wrong")
    risks = dicts(advice.get("risks"))
    for risk in risks:
        level = str(risk.get("likelihood") or "not stated")
        st.markdown(f"**{safe(risk.get('risk'))}** :{LIKELY.get(level, 'gray')}-badge[{safe(level)} chance]  \n"
                    f"To reduce it: {safe(risk.get('mitigation'))}")
    if not risks:
        st.caption("Not provided.")

    check, undo = st.columns(2, gap="medium")
    with check:
        st.markdown("#### How to check that it worked")
        show_list(advice.get("validation_approach"), numbered=True)
    with undo:
        st.markdown("#### How to undo it")
        show_list(advice.get("rollback_plan"), numbered=True)

    st.markdown("#### Who is affected")
    impact = advice.get("impact") if isinstance(advice.get("impact"), dict) else {}
    st.markdown("\n".join([
        f"- **Customers and business:** {safe(impact.get('business_impact'))}",
        f"- **Hubs or packages:** {safe(listed(impact.get('affected_hubs_or_packages')))}",
        f"- **Parts of the system:** {safe(listed(impact.get('affected_components')))}",
        f"- **Downtime:** {safe(impact.get('expected_downtime'))}"]))
    others = dicts(advice.get("alternatives_considered"))
    if others:
        with st.expander("Other options the agent considered"):
            for other in others:
                st.markdown(f"**{safe(other.get('option'))}**  \nNot chosen because: "
                            f"{safe(other.get('why_not_chosen'))}")


def show_proof(item: dict[str, Any], trace: dict[str, Any]) -> None:
    st.header("Check the agent's work")
    evidence, history = item.get("evidence") or [], item.get("history") or []
    tabs = st.tabs([f"Evidence ({len(evidence)})", "Timeline", "Reasoning trace", f"Decisions ({len(history)})"])
    with tabs[0]:
        show_evidence(evidence, data.tool_calls(trace))
    with tabs[1]:
        show_timeline(item.get("diagnosis") or {})
    with tabs[2]:
        show_trace(trace, item.get("usage") or {})
    with tabs[3]:
        show_history(history)


def show_evidence(evidence: list[dict[str, Any]], calls: dict[str, dict[str, Any]]) -> None:
    st.caption("Everything the answer is based on. Open an item to see exactly what the agent saw.")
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
                st.caption(safe(", ".join(f"{k}: {v}" for k, v in args.items()), ""))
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
    events = sorted(dicts(diagnosis.get("timeline")), key=lambda e: str(e.get("ts")))
    if not events:
        st.caption("No timeline was given.")
        return
    show_stops([(str(e.get("event") or "Not stated"),
                 ". ".join(x for x in (when(e.get("ts")), sources([e.get("evidence_id")])) if x))
                for e in events])


def show_trace(trace: dict[str, Any], usage: dict[str, Any]) -> None:
    steps = data.steps_of(trace)
    if not steps:
        st.warning("The reasoning trace could not be read.")
        return
    st.caption("Every step the agent took, in order.")
    phase, group = None, []
    for step in [*steps, None]:
        if group and (step is None or step["phase"] != phase):
            st.markdown(f"#### {safe(phase)}")
            show_stops(group)
            group = []
        if step:
            phase = step["phase"]
            text = step["title"] + (": " + " ".join(step["lines"]) if step["lines"] else "")
            group.append((text, sources(step["evidence_ids"])))
    st.caption(safe(f"Model {usage.get('model')}, {usage.get('tool_calls')} tool calls, "
                    f"{usage.get('input_tokens')} tokens in, {usage.get('output_tokens')} tokens out"))


def show_history(history: list[dict[str, Any]]) -> None:
    if not history:
        st.caption("Nobody has decided yet.")
        return
    show_stops([(f"{DECISIONS.get(e.get('decision'), words(e.get('decision')))} by {e.get('reviewer')}: "
                 f"{e.get('comment') or 'no comment'}", when(e.get("ts"))) for e in history])


# ---------------------------------------------------------------- start

def main() -> None:
    st.set_page_config(page_title="TraceRoute", page_icon=":material/route:", layout="wide")
    st.html(CSS)
    st.html(HEADER)
    items = data.packages()
    wanted = st.query_params.get("incident")
    chosen = next((p for p in items if p["incident_id"] == wanted), None)
    if chosen:
        incident_page(chosen)
        return
    if wanted:
        st.warning("That incident was not found.")
    home_page(items)


main()
