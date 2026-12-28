"""The decision panel: Approve, Reject or Send back.

It uses the same decide() as the command line, so every safety rule is the same here.
A decision is only written down. Nothing is ever applied.
"""
from __future__ import annotations

from typing import Any

import streamlit as st

from approval.decide import DecisionError, decide
from approval.rerun import agent_is_ready, rerun_agent

SAVED = {
    "approve": "Approved for a human to apply manually. Nothing was changed.",
    "reject": "Rejected and closed. Nothing was changed.",
}


def show_message() -> None:
    """Show the result of the last click once, after the page has been redrawn."""
    message = st.session_state.pop("message", None)
    if message:
        kind, text = message
        (st.success if kind == "ok" else st.error)(text)


def show_decision_panel(item: dict[str, Any]) -> None:
    """The form at the side of an incident page."""
    status, package_id = item.get("status"), item["package_id"]
    st.subheader("Your decision")
    seen = f"seen-{item['incident_id']}"
    if st.session_state.get(seen, package_id) != package_id:
        st.warning("A newer version has arrived. Please read it before you decide.")
    st.session_state[seen] = package_id
    if status not in ("pending", "sent_back"):
        st.caption("This version is closed. The decision is in the Decisions tab.")
        return
    if status == "sent_back":
        st.warning("This was sent back, but there is no new version yet. You can ask again.")

    # Remember the reviewer's name when they open another incident.
    st.session_state.setdefault("reviewer_box", st.session_state.get("reviewer", ""))
    # The buttons belong to one version. A click in an old browser tab is ignored, so nobody can
    # approve a version they have not seen.
    # Enter must not press a button, or somebody could approve by accident.
    with st.form(f"decision-{package_id}", enter_to_submit=False):
        reviewer = st.text_input("Your name", key="reviewer_box", max_chars=80,
                                 help="Required. Only a person can decide.")
        comment = st.text_area("Comment", key=f"comment-{package_id}", max_chars=1000,
                               help="Required when you send it back.",
                               placeholder="Why did you decide this? What should be checked again?")
        approve = reject = False
        if status == "pending":
            approve = st.form_submit_button("Approve", key=f"approve-{package_id}", type="primary",
                                            width="stretch", icon=":material/check_circle:")
            reject = st.form_submit_button("Reject", key=f"reject-{package_id}", width="stretch",
                                           icon=":material/cancel:")
        send_back = st.form_submit_button("Send back", key=f"send-back-{package_id}", width="stretch",
                                          icon=":material/undo:")
    st.caption("Approving only records your decision. A human must make the change by hand.")

    decision = "approve" if approve else "reject" if reject else "send_back" if send_back else None
    if decision:
        st.session_state["reviewer"] = reviewer
        record(item, decision, reviewer, comment)


def record(item: dict[str, Any], decision: str, reviewer: str, comment: str) -> None:
    """Write the decision down. For a send back, wait for the agent's new version too."""
    try:
        package = decide(item["incident_id"], decision, reviewer, comment, version=item["version"])
    except DecisionError as error:
        st.error(str(error))
        return
    message = ("ok", SAVED.get(decision))
    if decision == "send_back":
        real = agent_is_ready()
        waiting = "The agent is looking again. This can take a few minutes." if real else "Working ..."
        try:
            with st.spinner(waiting):
                new = rerun_agent(package, package["history"][-1]["comment"])
            st.session_state[f"seen-{item['incident_id']}"] = new["package_id"]
            text = f"Sent back. Version {new['version']} is ready for you to review."
            message = ("ok", text if real else text + " This was a stand-in run without AI.")
        except RuntimeError as error:
            message = ("error", f"Your comment is saved, but the agent did not finish. {error}")
    st.session_state["message"] = message
    st.rerun()
