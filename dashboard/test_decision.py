"""Tests for the decision panel: python -m pytest dashboard/test_decision.py -v"""
import pytest
from streamlit.testing.v1 import AppTest

from approval import package
from approval.decide import decide

INCIDENT = "INC-TEST-1"
DIAGNOSIS = {"incident_id": INCIDENT, "is_real_incident": True, "root_cause": "Example"}
APP = str(package.ROOT / "dashboard" / "app.py")


@pytest.fixture(autouse=True)
def one_incident(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "APPROVALS", tmp_path / "approvals")
    monkeypatch.setattr("dashboard.decision.rerun_agent", lambda sent, comment: new_version())
    package.create(INCIDENT, DIAGNOSIS, {"summary": "Example fix"}, tmp_path, {})


def new_version():
    """What the agent does after a send back."""
    return package.create(INCIDENT, DIAGNOSIS, {"summary": "Second answer"}, package.APPROVALS, {})


def open_page():
    page = AppTest.from_file(APP, default_timeout=30)
    page.query_params["incident"] = INCIDENT
    return page.run()


def click(page, label):
    next(b for b in page.button if b.label == label).click()
    page.run()
    assert not page.exception
    return package.load(INCIDENT)


def test_approve_needs_a_name_and_is_then_recorded():
    page = open_page()
    assert click(page, "Approve")["status"] == "pending"
    page.text_input[0].input("Hrithik")
    saved = click(page, "Approve")
    assert (saved["status"], saved["history"][-1]["reviewer"]) == ("approved", "Hrithik")
    assert "Approve" not in [b.label for b in page.button]


def test_send_back_creates_version_two():
    page = open_page()
    page.text_input[0].input("Hrithik")
    page.text_area[0].input("Check ingestion again")
    saved = click(page, "Send back")
    assert (saved["status"], saved["version"]) == ("pending", 2)


def test_an_old_tab_cannot_approve_a_newer_version():
    page = open_page()                                      # this tab shows version 1
    page.text_input[0].input("Raghav")
    decide(INCIDENT, "send_back", "Hrithik", "look again")
    new_version()
    saved = click(page, "Approve")
    assert (saved["status"], saved["version"]) == ("pending", 2)
    assert any("newer version" in w.value for w in page.warning)
