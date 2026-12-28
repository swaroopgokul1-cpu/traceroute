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
from dashboard.ui import (BRAND, CSS, RULE, how_sure, kind, place, plain, safe, show_facts,  # noqa: E402
                          show_lead, show_list, show_quote, show_status, show_stops, show_table,
                          sources, when, words)

SIMPLE, TECHNICAL = "Simple", "Technical"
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


# ---------------------------------------------------------------- the top bar and its switch

def top_bar() -> bool:
    """The brand and the Simple / Technical switch. Returns True for the technical view.

    The choice is kept in the address, so a link opens in the view it was copied from.
    """
    current = TECHNICAL if st.query_params.get("view") == "technical" else SIMPLE
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", key="topbar"):
        st.html(BRAND)
        chosen = st.segmented_control("Choose a view", [SIMPLE, TECHNICAL], default=current, key="view",
                                      label_visibility="collapsed") or current
    st.html(RULE)
    if chosen != current:
        if chosen == TECHNICAL:
            st.query_params["view"] = "technical"
        else:
            st.query_params.pop("view", None)
    return chosen == TECHNICAL


# ---------------------------------------------------------------- page 1: home

def home_page(items: list[dict[str, Any]], technical: bool) -> None:
    waiting = [p for p in items if p.get("status") in ("pending", "sent_back")]
    closed = [p for p in items if p not in waiting]
    if technical:
        st.title("Incidents")
        show_totals(items, len(waiting))
        show_demo_panel(technical=True)
    else:
        st.title("What broke, and what should we do?")
        show_lead("When a parcel system goes wrong, TraceRoute finds the cause, shows its proof and "
                  "suggests a fix. You make the final decision.")
        show_demo_panel()

    st.header(f"Needs your decision ({len(waiting)})")
    if not waiting:
        st.markdown("Nothing is waiting for you.")
    for item in waiting:
        incident_row(item, "Review", technical)
    if closed:
        st.header(f"Already decided ({len(closed)})")
        for item in closed:
            incident_row(item, "View", technical)
    if not items:
        st.caption("To see examples, run: python -m approval.samples.load")
    if not technical:
        with st.expander("New here? What the words mean", icon=":material/help:"):
            st.markdown(GLOSSARY)


def show_totals(items: list[dict[str, Any]], waiting: int) -> None:
    usage = [p.get("usage") for p in items if isinstance(p.get("usage"), dict)]

    def average(key: str, form: str) -> str:
        values = [u[key] for u in usage if isinstance(u.get(key), (int, float))]
        return form.format(sum(values) / len(values)) if values else "none"
    show_facts([("Incidents", str(len(items)), ""), ("Open", str(waiting), ""),
                ("Average time", average("time_taken_seconds", "{:.0f} s"), ""),
                ("Average lookups", average("tool_calls", "{:.1f}"), ""),
                ("Average tokens in", average("input_tokens", "{:,.0f}"), "")], dense=True)


def number(value: Any) -> str:
    return f"{value:.2f}" if isinstance(value, (int, float)) and not isinstance(value, bool) else "none"


def incident_row(item: dict[str, Any], label: str, technical: bool) -> None:
    diagnosis = item.get("diagnosis") or {}
    with st.container(key=f"row-{item['incident_id']}"):
        text, action = st.columns([5, 1], vertical_alignment="center")
        with text:
            st.markdown(f"#### {safe(kind(diagnosis))}")
            if technical:
                st.markdown(safe(diagnosis.get("root_cause")))
            else:
                st.markdown(safe(plain(diagnosis)))
            with st.container(horizontal=True, vertical_alignment="center"):
                if item.get("status") != "pending":      # the heading already says these are waiting
                    show_status(item.get("status"))
                name, _ = place(diagnosis.get("affected_component"))
                st.caption(safe(", ".join([item["incident_id"], str(diagnosis.get("failure_class") or "no class"),
                                           str(diagnosis.get("affected_component") or "no component"),
                                           f"confidence {number(diagnosis.get('confidence'))}",
                                           f"v{item.get('version')}"]) if technical
                                else f"{name}, {when(item.get('created_ts'))}"))
        if action.button(label, key=item["incident_id"], width="stretch",
                         type="primary" if label == "Review" else "secondary"):
            st.query_params["incident"] = item["incident_id"]
            st.rerun()


# ---------------------------------------------------------------- page 2: one incident

def incident_page(item: dict[str, Any], technical: bool) -> None:
    diagnosis, advice = item.get("diagnosis") or {}, item.get("recommendation") or {}
    trace = data.trace_of(item)
    alert = data.mask(trace.get("alert")) or {}

    if st.button("All incidents", icon=":material/arrow_back:", type="tertiary"):
        st.query_params.pop("incident", None)
        st.rerun()
    st.title(safe(kind(diagnosis)))
    with st.container(horizontal=True, vertical_alignment="center"):
        show_status(item.get("status"))
        st.caption(safe(f"{item['incident_id']}, version {item.get('version')}, {when(item.get('created_ts'))}"))

    main, side = st.columns([2.3, 1], gap="large")
    with side, st.container(border=True, key="decide"):
        show_decision_panel(item, technical)
    with main:
        if technical:
            technical_diagnosis(item, diagnosis, alert, trace)
        else:
            simple_diagnosis(diagnosis, alert)
        show_recommendation(advice, technical)
        if technical:
            st.header("Evidence and trace")
            show_proof(item, trace, technical)
        else:
            st.header("Check the agent's work")
            with st.expander("Open the proof: what the agent looked at, step by step", icon=":material/search:"):
                show_proof(item, trace, technical)
            st.caption("Want every detail? Choose Technical at the top of the page.")


def simple_diagnosis(diagnosis: dict[str, Any], alert: dict[str, Any]) -> None:
    show_lead(plain(diagnosis))
    where, _ = place(diagnosis.get("affected_component"))
    sure, percent = how_sure(diagnosis.get("confidence"))
    show_facts([
        ("Where", where, ""),
        ("How serious", words(diagnosis.get("severity")), ""),
        ("Started", when(diagnosis.get("incident_start_ts")), ""),
        ("How sure is the agent?", sure, percent)])
    st.header("What happened")
    st.markdown(f"**The alert said:** {safe(alert.get('message'), 'The alert could not be read')}")
    show_quote("The agent's explanation", diagnosis.get("root_cause"))
    chain = dicts(diagnosis.get("causal_chain"))
    if chain:
        st.markdown("#### How the problem spread")
        show_stops([(str(c.get("claim") or "Not stated"), "") for c in chain])
    show_missing(diagnosis)


def technical_diagnosis(item: dict[str, Any], diagnosis: dict[str, Any], alert: dict[str, Any],
                        trace: dict[str, Any]) -> None:
    usage = item.get("usage") or {}
    seconds = usage.get("time_taken_seconds")
    show_facts([
        ("Class", str(diagnosis.get("failure_class") or "none"), ""),
        ("Component", str(diagnosis.get("affected_component") or "none"), ""),
        ("Severity", str(diagnosis.get("severity") or "none"), ""),
        ("Confidence", number(diagnosis.get("confidence")), ""),
        ("Onset", when(diagnosis.get("incident_start_ts"), seconds=True), ""),
        ("Alert", str(alert.get("metric") or "unknown"),
         f"{alert.get('value')}, baseline {alert.get('baseline')}" if alert else ""),
        ("Run", f"{seconds:.0f} s" if isinstance(seconds, (int, float)) else "none",
         f"{usage.get('llm_calls', '?')} AI calls, {usage.get('tool_calls', '?')} lookups")], dense=True)
    st.header("Root cause")
    st.markdown(safe(diagnosis.get("root_cause")))
    st.caption(safe(sources(diagnosis.get("evidence_ids")), "No evidence cited"))
    chain = dicts(diagnosis.get("causal_chain"))
    if chain:
        st.markdown("#### Causal chain")
        show_stops([(str(c.get("claim") or "Not stated"), ", ".join(map(str, listed_ids(c.get("evidence_ids")))))
                    for c in chain], dense=True)
    compared = data.hypotheses_of(trace)
    if compared:
        st.markdown("#### Hypotheses")
        show_table(["Statement", "Class", "Evidence", "Status"],
                   [[str(h.get("statement") or ""), str(h.get("failure_class") or ""),
                     ", ".join(map(str, listed_ids(h.get("evidence_ids")))) or "none",
                     str(h.get("status") or "open")] for h in compared], mark=3)
    show_missing(diagnosis)


def listed_ids(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def show_missing(diagnosis: dict[str, Any]) -> None:
    if diagnosis.get("missing_evidence"):
        st.warning("The agent says it could not find this evidence:")
        show_list(diagnosis["missing_evidence"])


def show_recommendation(advice: dict[str, Any], technical: bool) -> None:
    st.header("Recommendation" if technical else "Suggested fix")
    if not advice:
        st.info("The agent has not suggested a fix for this incident.")
        return
    st.markdown(safe(advice.get("summary")))
    sure, percent = how_sure(advice.get("confidence"))
    if technical:
        st.caption(safe(f"Confidence {number(advice.get('confidence'))}. {sources(advice.get('evidence_ids'))}"))
    else:
        st.caption(safe(f"The agent is {sure.lower()} about this advice ({percent}). "
                        "It is only text. TraceRoute never runs it.") if percent
                   else "This is only text. TraceRoute never runs it.")

    actions = dicts(advice.get("proposed_actions"))
    for action in actions:
        st.markdown(f"**Step {safe(action.get('step'))}: {safe(action.get('description'))}**")
        if action.get("proposed_change_text"):
            st.code(str(action["proposed_change_text"]), language=None, wrap_lines=True)
        name, _ = place(action.get("target_component"))
        st.caption(safe(f"{action.get('change_type')}, {action.get('target_component')}" if technical
                        else f"{words(action.get('change_type'))} change in {name}"))
    if not actions:
        st.markdown("No action is proposed.")

    risk_tab, check_tab, undo_tab, affected_tab, other_tab = st.tabs(
        ["Risks", "Validation", "Rollback", "Impact", "Alternatives"] if technical
        else ["What could go wrong", "How to check it", "How to undo it", "Who is affected", "Other options"])
    with risk_tab:
        risks = dicts(advice.get("risks"))
        for risk in risks:
            level = str(risk.get("likelihood") or "not stated")
            st.markdown(f"**{safe(risk.get('risk'))}** :{LIKELY.get(level, 'gray')}-badge[{safe(level)} chance]  \n"
                        f"To reduce it: {safe(risk.get('mitigation'))}")
        if not risks:
            st.caption("Not provided.")
    with check_tab:
        show_list(advice.get("validation_approach"), numbered=True)
    with undo_tab:
        show_list(advice.get("rollback_plan"), numbered=True)
    with affected_tab:
        impact = advice.get("impact") if isinstance(advice.get("impact"), dict) else {}
        st.markdown("\n".join([
            f"- **Customers and business:** {safe(impact.get('business_impact'))}",
            f"- **Hubs or packages:** {safe(listed(impact.get('affected_hubs_or_packages')))}",
            f"- **Parts of the system:** {safe(listed(impact.get('affected_components')))}",
            f"- **Downtime:** {safe(impact.get('expected_downtime'))}"]))
    with other_tab:
        others = dicts(advice.get("alternatives_considered"))
        for other in others:
            st.markdown(f"**{safe(other.get('option'))}**  \nNot chosen because: "
                        f"{safe(other.get('why_not_chosen'))}")
        if not others:
            st.caption("Not provided.")


def show_proof(item: dict[str, Any], trace: dict[str, Any], technical: bool) -> None:
    evidence, history = item.get("evidence") or [], item.get("history") or []
    names = [f"Evidence ({len(evidence)})", "Timeline", "Reasoning trace", f"Decisions ({len(history)})"]
    tabs = st.tabs([*names, "Raw JSON"] if technical else names)
    with tabs[0]:
        show_evidence(evidence, data.tool_calls(trace))
    with tabs[1]:
        show_timeline(item.get("diagnosis") or {})
    with tabs[2]:
        show_trace(trace, item.get("usage") or {})
    with tabs[3]:
        show_history(history)
    if technical:
        with tabs[4]:
            st.json(data.mask({k: v for k, v in item.items() if k != "evidence"}), expanded=1)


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
    technical = top_bar()
    items = data.packages()
    wanted = st.query_params.get("incident")
    chosen = next((p for p in items if p["incident_id"] == wanted), None)
    # A new key for each page and view, so that a change of view settles in softly.
    with st.container(key=f"view-{'technical' if technical else 'simple'}-{wanted or 'home'}"):
        if chosen:
            incident_page(chosen, technical)
            return
        if wanted:
            st.warning("That incident was not found.")
        home_page(items, technical)


main()
