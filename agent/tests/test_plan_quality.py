"""Weak spots in a complete plan: asked about once, never a reason to lose the plan."""
import copy
import json

import pytest

from agent.contract import plain_text
from agent.recommendation_checker import (BAD_UNDO, NO_COUNT, NO_DATA_CHECK, find_weak_spots,
                                          undo_brings_back_the_cause)
from agent.recommender import format_recommendation

from .fake_gemini import FakeGemini
from .test_agent import DETECT, GOOD, HYPOTHESES, INVESTIGATE, OBSERVE, PLAN, RECOMMEND, run_cli, submit

SOLVED = [OBSERVE, [DETECT, HYPOTHESES], INVESTIGATE, [submit()]]
REVERT = [{**PLAN["proposed_actions"][0], "change_type": "code",
           "proposed_change_text": "Roll back release a1b2c3d"}]


def plan(**changes):
    return format_recommendation("INC-1", {**copy.deepcopy(PLAN), **changes})


def weak(can_count=True, diagnosis=GOOD, **changes):
    return find_weak_spots(plan(**changes), diagnosis, can_count)


def test_a_good_plan_has_no_weak_spots():
    assert weak() == []


@pytest.mark.parametrize("actions, undo, bad", [
    (REVERT, "If errors rise, re-apply release a1b2c3d", True),
    (REVERT, "If errors do not stop, redeploy the release", True),
    ([{**REVERT[0], "proposed_change_text": "Go back to the previous version"}], "Re-apply it", True),
    (REVERT, "Do not re-apply the release", False),
    (REVERT, "Re-apply the release only after it is corrected and tested", False),
    (REVERT, "Stop and call the owner of the service", False),
    (PLAN["proposed_actions"], "Set consumer_workers back to 2", True),
    (PLAN["proposed_actions"], "consumer_workers: 8 -> 2", True),
    (PLAN["proposed_actions"], "Never set consumer_workers back to 2", False),
    (PLAN["proposed_actions"], "Set consumer_workers to 20", False)])
def test_an_undo_step_must_not_bring_back_the_cause(actions, undo, bad):
    assert undo_brings_back_the_cause(plan(proposed_actions=actions, rollback_plan=[undo]), GOOD) is bad


def test_returning_to_a_harmless_old_value_is_fine():
    other = [{**PLAN["proposed_actions"][0], "proposed_change_text": "timeout_seconds: 30 -> 60"}]
    assert weak(proposed_actions=other, rollback_plan=["Set timeout_seconds back to 30"]) == []


def test_the_data_must_be_checked_not_only_the_runs():
    assert weak(validation_approach=["The next three runs complete with status success"]) == [NO_DATA_CHECK]
    assert weak(validation_approach=["The runs succeed", "No shipments are missing"]) == []


def test_parcels_are_counted_when_they_can_be():
    impact = {**PLAN["impact"], "affected_hubs_or_packages": "Not measured"}
    assert weak(impact=impact) == [NO_COUNT] and weak(can_count=False, impact=impact) == []


def test_no_extra_demands_without_a_proposed_fix():
    assert weak(diagnosis={**GOOD, "is_real_incident": False}, validation_approach=["It runs"]) == []
    assert weak(confidence=0.3, validation_approach=["It runs"]) == []


def test_the_agent_counts_then_improves_the_plan(tmp_path):
    lazy = [("submit_recommendation", {**PLAN, "impact": {
        **PLAN["impact"], "affected_hubs_or_packages": "not measured"}})]
    count = [("run_sql", {"query": "SELECT count(DISTINCT package_id) FROM scan_events"})]
    with FakeGemini([*SOLVED, lazy, count, RECOMMEND]) as api:
        done, files = run_cli(api, tmp_path)
    assert done.returncode == 0 and api.violations == []
    assert "Count the affected parcels" in json.dumps(api.requests[5])
    assert "240 parcels" in files["recommendation.json"]


def test_the_report_shows_evidence_that_only_the_plan_cites(tmp_path):
    count = [("run_sql", {"query": "SELECT count(DISTINCT package_id) AS late_parcels FROM scan_events"})]
    with FakeGemini([*SOLVED, count, [("submit_recommendation", {**PLAN, "evidence_ids": ["E3", "E7"]})]]) as api:
        _, files = run_cli(api, tmp_path)
    assert "E7" not in json.loads(files["diagnosis.json"])["evidence_ids"]
    assert "### E7: run_sql" in files["report.md"] and "late_parcels" in files["report.md"]


def test_it_is_asked_only_once_and_a_doubtful_undo_step_is_flagged(tmp_path):
    bad = [("submit_recommendation", {**PLAN, "rollback_plan": ["Set consumer_workers back to 2"]})]
    with FakeGemini([*SOLVED, bad, bad]) as api:
        run_cli(api, tmp_path)
    saved = json.loads(files_of(tmp_path)["recommendation.json"])
    assert len(api.requests) == 6 and BAD_UNDO.split(".")[0] in json.dumps(api.requests[-1])
    assert saved["summary"] == PLAN["summary"] and "may bring back the known cause" in saved["risks"][-1]["risk"]


def test_an_accepted_plan_is_kept_if_the_improvement_fails(tmp_path):
    first = [("submit_recommendation", {**PLAN, "validation_approach": ["The next three runs succeed"]})]
    broken = [("submit_recommendation", {**PLAN, "risks": []})]
    for number, then in enumerate(("refusal", broken)):
        folder = tmp_path / str(number)
        folder.mkdir()
        with FakeGemini([*SOLVED, first, then]) as api:
            run_cli(api, folder)
        files = files_of(folder)
        assert json.loads(files["recommendation.json"])["summary"] == PLAN["summary"]
        assert json.loads(files["verification.json"])["recommendation_check"]["status"] == "passed"


def test_quotes_are_shown_normally(tmp_path):
    assert plain_text('label \\"X\\" and \\\\"Y\\\\"') == 'label "X" and "Y"' and plain_text(None) == ""
    exact = 'curl -d "{\\"a\\": 1}"'
    kept = plan(proposed_actions=[{**PLAN["proposed_actions"][0], "proposed_change_text": exact}])
    assert kept["proposed_actions"][0]["proposed_change_text"] == exact      # an exact change is never edited
    quoted = [submit(root_cause='The setting \\"consumer_workers\\" was cut.')]
    with FakeGemini([*SOLVED[:-1], quoted, RECOMMEND]) as api:
        run_cli(api, tmp_path)
    files = files_of(tmp_path)
    assert json.loads(files["diagnosis.json"])["root_cause"] == 'The setting "consumer_workers" was cut.'
    assert 'The setting "consumer_workers" was cut.' in files["report.md"]


def files_of(folder):
    run = next(p for p in folder.iterdir() if p.is_dir())
    return {p.name: p.read_text(encoding="utf-8") for p in run.iterdir()}
