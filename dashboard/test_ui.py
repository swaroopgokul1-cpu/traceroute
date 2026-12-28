"""Tests for the words and pages: python -m pytest dashboard/test_ui.py -v"""
import pytest
from streamlit.testing.v1 import AppTest

from approval import package
from approval.samples import load
from dashboard import ui

APP = str(package.ROOT / "dashboard" / "app.py")


def test_titles_use_plain_words():
    real = {"is_real_incident": True, "failure_class": "code_regression", "affected_component": "etl"}
    assert ui.kind(real) == "A code change broke delivery updates"
    assert ui.kind({**real, "affected_component": "ETL service"}) == "A code change broke delivery updates"
    assert ui.place("alerting_system") == ("Alerting system", "")
    assert ui.kind({**real, "failure_class": "brand_new_type"}) == "Brand new type"
    assert ui.kind({"is_real_incident": False}) == "False alarm: nothing is broken"


def test_times_inside_text_are_readable():
    assert ui.readable("Deployed at 2026-12-24T08:16:43Z.") == "Deployed at 24 Dec 2026, 08:16:43 UTC."
    assert ui.readable("No time here") == "No time here"


def test_every_page_opens(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "APPROVALS", tmp_path / "approvals")
    load.load_all()
    package.create("INC-ODD", {"severity": None, "confidence": "high", "causal_chain": ["x"], "timeline": [{}],
                               "evidence_ids": ["E9"], "root_cause": "<b>x</b> ![a](http://a.b)"},
                   {"risks": "none", "impact": "big", "proposed_actions": [{}]}, tmp_path, {})
    pages = [None, "INC-UNKNOWN", *(p.parent.name for p in package.APPROVALS.glob("*/package.json"))]
    assert len(pages) == 8
    for incident in pages:
        for view in ("simple", "technical"):
            page = AppTest.from_file(APP, default_timeout=30)
            page.query_params["view"] = view
            if incident:
                page.query_params["incident"] = incident
            page.run()
            assert not page.exception, (incident, view)


def test_the_switch_changes_the_view_and_the_address(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "APPROVALS", tmp_path / "approvals")
    page = AppTest.from_file(APP, default_timeout=30).run()
    assert page.title[0].value == "What broke, and what should we do?"
    page.segmented_control(key="view").set_value("Technical").run()
    assert page.title[0].value == "Incidents" and "technical" in page.query_params["view"]
    page.segmented_control(key="view").set_value("Simple").run()
    assert page.title[0].value != "Incidents" and "view" not in page.query_params


def test_every_failure_class_has_a_plain_sentence():
    from check_contract import FAILURE_CLASSES
    for name in FAILURE_CLASSES:
        text = ui.plain({"is_real_incident": True, "failure_class": name, "affected_component": "ETL service"})
        assert name in ui.PLAIN and "{" not in text


@pytest.mark.parametrize("text", ["<script>alert(1)</script>", "![x](http://e.x/a.png)", ":red[x]"])
def test_text_from_the_ai_stays_plain(text):
    assert "<" not in ui.safe(text).replace("\\<", "")
    assert "](" not in ui.safe(text)
    assert ":red[" not in ui.safe(text)
