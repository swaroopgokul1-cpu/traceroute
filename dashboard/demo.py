"""The live demo on the home page: a tracking line, and one clear next button at a time."""
from __future__ import annotations

import streamlit as st

from approval import package
from dashboard.lab import broken_since, incident_for, lab, newest_alert, progress
from dashboard.ui import safe, show_route

STOPS = [
    ("Break", "We break the practice system on purpose"),
    ("Alert", "Monitoring notices a problem"),
    ("Investigate", "The agent looks for the cause"),
    ("Decide", "A person reads the advice and decides"),
    ("Repair", "Make the practice system healthy again"),
]


@st.fragment(run_every=2)      # only this panel is redrawn every 2 seconds, not the whole page
def show_demo_panel(technical: bool = False) -> None:
    job = lab.job
    if st.session_state.get("last_job") != job:
        finished = st.session_state.get("last_job") is not None
        st.session_state["last_job"] = job
        if finished:
            st.rerun(scope="app")      # a job has just ended, so refresh the incident list too

    found, broken = newest_alert(), broken_since()
    incident_id = incident_for(found[1]) if found else None
    done = package.load(incident_id) if incident_id else None
    decided = bool(done) and done["status"] in ("approved", "rejected")

    if job:
        stop = {"inject": 0, "agent": 2, "repair": 4}[job]
    else:
        stop = 4 if decided else 3 if done else 2 if found else 1 if broken else 0

    problem = ""
    with st.container(border=True, key="journey"):
        st.subheader("Live run" if technical else "Try it live")
        show_route(STOPS, stop, busy=bool(job) or stop == 1, short=technical)

        if job == "inject":
            st.markdown("**Breaking something at random.** This takes a few seconds.")
        elif job == "repair":
            st.markdown("**Repairing the practice system.** This takes a minute or two.")
        elif job == "agent":
            steps = progress(incident_id) if incident_id else []
            st.markdown(f"**The agent is investigating.** {len(steps)} steps so far.")
            for step in steps[-3:]:
                st.caption(safe(step["title"]))
        elif stop == 0:
            st.markdown("Ready to start. Break something, and the page won't tell you what.")
        elif stop == 1:
            st.markdown("**Something is broken.** Now we wait for monitoring to notice, "
                        "usually 2 to 8 minutes.")
        elif stop == 2:
            st.markdown(f"**New alert:** {safe(found[1].get('message'))}")
        elif stop == 3:
            st.markdown("**The agent has finished and stopped.** It needs a person to decide.")
        else:
            st.markdown("**The decision is recorded.** Nothing was changed by the agent. "
                        "Repair the practice system to start again.")
        if lab.error and not job:
            st.error(safe(lab.error))

        # One main button: the next thing to do.
        with st.container(horizontal=True):
            if stop == 0:
                if st.button("Inject random incident", icon=":material/bolt:", type="primary",
                             disabled=bool(job)):
                    problem = lab.inject()
            elif stop == 2:
                if st.button("Run agent", icon=":material/search:", type="primary",
                             disabled=bool(job)):
                    problem = lab.run_agent()
            elif stop == 3:
                if st.button("Review and decide", icon=":material/rule:", type="primary"):
                    st.query_params["incident"] = incident_id
                    st.rerun(scope="app")
            if stop > 0 and job != "agent":
                if st.button("Repair practice system", icon=":material/build:",
                             type="primary" if stop == 4 else "secondary", disabled=bool(job)):
                    problem = lab.repair()
        st.caption("These buttons only touch a practice system. The agent cannot use them."
                   + (" Same as: make random-incident, python -m agent.run, make reset." if technical else ""))
    if problem:
        st.error(problem)
    elif lab.job != job:
        st.rerun(scope="fragment")
