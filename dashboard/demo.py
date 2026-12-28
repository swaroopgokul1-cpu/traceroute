"""The live-demo panel on the front page. It shows one clear next step at a time."""
from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from approval import package
from dashboard.lab import broken_since, incident_for, lab, newest_alert, progress

WORKING = {
    "inject": "Breaking something at random ...",
    "agent": "The agent is investigating ...",
    "repair": "Repairing the practice system. This takes a minute or two ...",
}


@st.fragment(run_every=2)      # only this panel is redrawn every 2 seconds, not the whole page
def show_demo_panel(safe: Callable[..., str]) -> None:
    job = lab.job
    if st.session_state.get("last_job") != job:
        finished = st.session_state.get("last_job") is not None
        st.session_state["last_job"] = job
        if finished:
            st.rerun(scope="app")      # a job has just ended, so refresh the incident list too

    st.subheader("Live demo")
    st.caption("These buttons break and repair a practice system. The agent cannot use them.")
    found, broken = newest_alert(), broken_since()
    incident_id = incident_for(found[1]) if found else None
    done = package.load(incident_id) if incident_id else None

    if job:
        st.info(WORKING[job])
        if job == "agent" and incident_id:
            steps = progress(incident_id)
            st.caption(f"{len(steps)} steps so far")
            for step in steps[-4:]:
                st.markdown(f"- {safe(step['title'])}")
    elif lab.error:
        st.error(safe(lab.error))
    elif done:
        st.success("The agent has finished and stopped. A human must decide now.")
    elif found:
        st.warning(f"Alert: {safe(found[1].get('message'))}")
    elif broken:
        st.info("Something is broken. Waiting for an alert, usually 2 to 8 minutes.")
    else:
        st.info("Ready. Start by injecting a random incident.")

    problem = ""
    if st.button("Inject random incident", icon=":material/bolt:", width="stretch",
                 type="primary" if not (broken or found) else "secondary",
                 disabled=bool(job or broken)):
        problem = lab.inject()
    if st.button("Run agent", icon=":material/search:", width="stretch",
                 type="primary" if found and not done else "secondary",
                 disabled=bool(job or done or not found)):
        problem = lab.run_agent()
    if done and st.button("Review and decide", icon=":material/rule:", width="stretch", type="primary"):
        st.query_params["incident"] = incident_id
        st.rerun(scope="app")
    if st.button("Repair practice system", icon=":material/build:", width="stretch", disabled=bool(job)):
        problem = lab.repair()
    if problem:
        st.error(problem)
    elif lab.job != job:
        st.rerun(scope="fragment")
