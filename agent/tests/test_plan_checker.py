"""The strict checker for recommendations."""
import copy
import json

import pytest

from agent.recommendation_checker import check_recommendation
from agent.recommender import fallback_recommendation, format_recommendation

from .fake_gemini import FakeGemini
from .test_agent import DETECT, GOOD, HYPOTHESES, INVESTIGATE, OBSERVE, PLAN, RECOMMEND, run_cli, submit

EVIDENCE = {"E1": {"status": "ok", "tool": "get_metric"}, "E2": {"status": "error", "tool": "run_sql"},
            "E3": {"status": "ok", "tool": "get_deploy_history"}, "E4": {"status": "ok", "tool": "read_logs"},
            "E5": {"status": "ok", "tool": "search_past_incidents"},
            "E6": {"status": "ok", "tool": "read_logs", "suspicious_content": True}}
DIAGNOSIS = {**GOOD, "incident_id": "INC-1"}
SOLVED = [OBSERVE, [DETECT, HYPOTHESES], INVESTIGATE, [submit()]]


def check(diagnosis=DIAGNOSIS, **changes):
    draft = format_recommendation("INC-1", {**copy.deepcopy(PLAN), **changes})
    return check_recommendation(draft, diagnosis, EVIDENCE)


def test_a_complete_plan_passes_unchanged():
    plan, problems, corrected = check()
    assert problems == corrected == [] and plan == {"incident_id": "INC-1", **PLAN}


@pytest.mark.parametrize("change, word", [
    ({"risks": []}, "risks"), ({"validation_approach": []}, "validation_approach"),
    ({"rollback_plan": []}, "rollback_plan"), ({"rollback_plan": ["  "]}, "rollback_plan"),
    ({"impact": {}}, "impact"), ({"impact": {**PLAN["impact"], "business_impact": ""}}, "business_impact"),
    ({"alternatives_considered": []}, "alternatives"), ({"summary": ""}, "summary"),
    ({"proposed_actions": []}, "proposed_actions"),
    ({"proposed_actions": [{**PLAN["proposed_actions"][0], "proposed_change_text": ""}]}, "proposed_change_text"),
    ({"proposed_actions": [{**PLAN["proposed_actions"][0], "change_type": "magic"}]}, "change_type"),
    ({"risks": [{"risk": "x", "likelihood": "maybe", "mitigation": "y"}]}, "likelihood"),
    ({"risks": [{"risk": "x", "likelihood": "low", "mitigation": ""}]}, "mitigation"),
    ({"evidence_ids": []}, "evidence_ids"), ({"evidence_ids": ["E99"]}, "evidence_ids"),
    ({"evidence_ids": ["E2"]}, "evidence_ids"), ({"evidence_ids": ["E5", "E6"]}, "evidence_ids"),
    ({"summary": "Undo the change [E99]"}, "E99")])
def test_incomplete_or_unsupported_plans_are_rejected(change, word):
    assert any(word in p for p in check(**change)[1])


def test_small_mistakes_are_corrected_not_rejected():
    plan, problems, corrected = check(confidence=1.0, evidence_ids=["E3", "E99"])
    assert problems == [] and len(corrected) == 2
    assert plan["confidence"] == GOOD["confidence"] and plan["evidence_ids"] == ["E3"]


def test_a_weak_diagnosis_never_leads_to_a_fix():
    weak = {**DIAGNOSIS, "confidence": 0.4}
    problems = check(weak)[1]
    assert any("Investigate further" in p for p in problems) and any("read-only check" in p for p in problems)
    look = {**PLAN["proposed_actions"][0], "change_type": "ops", "proposed_change_text": "Read the ingestion log"}
    assert check(weak, summary="Investigate further: the cause is not proven", proposed_actions=[look])[1] == []


def test_a_false_alarm_needs_no_steps():
    calm = {**DIAGNOSIS, "is_real_incident": False, "failure_class": "false_alarm"}
    assert check(calm, summary="No change is needed", proposed_actions=[])[1] == []


@pytest.mark.parametrize("confidence, ids", [(0.0, []), (0.4, ["E1"]), (0.9, ["E1"])])
def test_our_own_fallback_passes_except_for_evidence_we_never_had(confidence, ids):
    diagnosis = {**DIAGNOSIS, "confidence": confidence, "evidence_ids": ids}
    plan = fallback_recommendation(diagnosis, "test")
    assert check_recommendation(plan, diagnosis, EVIDENCE if ids else {})[1] == []


def test_the_agent_can_correct_a_rejected_plan(tmp_path):
    bad = [("submit_recommendation", {**PLAN, "rollback_plan": []})]
    with FakeGemini([*SOLVED, bad, RECOMMEND]) as api:
        done, files = run_cli(api, tmp_path)
    assert "rollback_plan is empty" in json.dumps(api.requests[-1])
    assert json.loads(files["recommendation.json"])["rollback_plan"] == PLAN["rollback_plan"]
    assert json.loads(files["verification.json"])["recommendation_check"]["status"] == "passed"


def test_a_plan_that_stays_bad_is_replaced(tmp_path):
    bad = [("submit_recommendation", {**PLAN, "risks": []})]
    with FakeGemini([*SOLVED, bad]) as api:
        done, files = run_cli(api, tmp_path)
    assert len(api.requests) == 7               # first attempt and two corrections
    saved = json.loads(files["recommendation.json"])
    assert saved["summary"].startswith("Investigate further") and saved["risks"]
    assert "consumer_workers" not in json.dumps(saved)      # the rejected fix is not passed on
    verification = json.loads(files["verification.json"])["recommendation_check"]
    assert verification["status"] == "replaced" and "risks is empty" in verification["problems"][0]
    assert "rejected by the checker" in files["report.md"]
