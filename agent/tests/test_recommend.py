"""The Recommend step: order, contract format, and honest fallbacks."""
import json

from agent.contract import RECOMMENDATION_FIELDS, load_prompt
from agent.recommender import format_recommendation

from .fake_gemini import FakeGemini
from .test_agent import DETECT, HYPOTHESES, INVESTIGATE, OBSERVE, PLAN, RECOMMEND, run_cli, submit

LOOK_AGAIN = [("submit_recommendation", {
    **PLAN, "summary": "Investigate further: the cause is not proven", "confidence": 0,
    "proposed_actions": [{"step": 1, "description": "Collect the missing data", "target_component": "ingestion",
                          "change_type": "ops", "proposed_change_text": "Read the ingestion log for the last hour"}]})]
SOLVED = [OBSERVE, [DETECT, HYPOTHESES], INVESTIGATE]


def test_recommendation_is_saved_in_the_contract_format(tmp_path):
    with FakeGemini([*SOLVED, [submit()], RECOMMEND]) as api:
        done, files = run_cli(api, tmp_path)
    assert done.returncode == 0 and api.violations == []
    saved = json.loads(files["recommendation.json"])
    assert list(saved) == RECOMMENDATION_FIELDS
    assert saved == {"incident_id": "INC-STUB-001", **PLAN}
    for text in ("How to undo it", "consumer_workers: 2 -> 8", "Nothing has been changed"):
        assert text in files["report.md"]


def test_the_prompt_arrives_with_the_checked_diagnosis_only_after_it_is_accepted(tmp_path):
    with FakeGemini([*SOLVED, [submit()], RECOMMEND]) as api:
        run_cli(api, tmp_path)
    marker = "Now write a recommendation for the human engineer"
    assert marker in load_prompt("recommend.md")
    assert marker not in json.dumps(api.requests[3]) and marker in json.dumps(api.requests[4])
    assert "{{DIAGNOSIS_JSON}}" not in json.dumps(api.requests[4])


def test_it_cannot_be_submitted_early(tmp_path):
    early = [("submit_recommendation", PLAN)]
    with FakeGemini([early, *SOLVED, [submit()] + early, RECOMMEND]) as api:
        done, files = run_cli(api, tmp_path)
    steps = [(e["name"], e["accepted"]) for e in json.loads(files["trace.json"])["events"] if e["type"] == "step"]
    assert [ok for name, ok in steps if name == "submit_recommendation"] == [False, False, True]


def test_turns_are_kept_for_the_recommendation(tmp_path):
    """An investigation that never concludes still ends with a recommendation."""
    with FakeGemini([*SOLVED, *[INVESTIGATE[:1]] * 6, LOOK_AGAIN]) as api:
        done, files = run_cli(api, tmp_path)
    assert len(api.requests) == 10
    assert json.loads(files["diagnosis.json"])["confidence"] == 0
    assert json.loads(files["usage.json"])["finished_because"] == "recommendation submitted"


def test_no_recommendation_from_the_model_gives_an_honest_one(tmp_path):
    with FakeGemini([*SOLVED, [submit()], "refusal"]) as api:
        done, files = run_cli(api, tmp_path)
    saved = json.loads(files["recommendation.json"])
    assert saved["summary"].startswith("Investigate further") and saved["confidence"] < 0.5
    assert all(a["proposed_change_text"].startswith("No change") for a in saved["proposed_actions"])
    assert saved["risks"] and saved["rollback_plan"] and saved["validation_approach"]
    assert json.loads(files["diagnosis.json"])["confidence"] == 0.9     # the diagnosis is kept


def test_messy_drafts_do_not_crash():
    for draft in ({}, {"risks": "x", "impact": [], "proposed_actions": [1, {}], "confidence": "high"}):
        saved = format_recommendation("INC-1", draft)
        assert list(saved) == RECOMMENDATION_FIELDS and saved["proposed_actions"] == []


def test_a_late_dismissal_is_challenged_and_can_still_be_corrected(tmp_path):
    """With few turns left, the challenge used to be skipped and a real incident was missed."""
    window = {"start_ts": "2026-12-22T09:00:00Z", "end_ts": "2026-12-22T10:00:00Z"}
    checks = [("run_sql", {"query": "SELECT 1"}), ("get_deploy_history", window),
              *(("read_logs", {"service": s, **window}) for s in ("generator", "ingestion", "etl"))]
    dismissal = {**submit()[1], "is_real_incident": False, "failure_class": "false_alarm",
                 "severity": "none", "confidence": "0.9"}
    look = [("run_sql", {"query": "SELECT count(*) FROM shipments"})]
    with FakeGemini([*SOLVED, *[INVESTIGATE[:1]] * 4, checks, [("submit_diagnosis", dismissal)],
                     look, [submit()], RECOMMEND]) as api:
        done, files = run_cli(api, tmp_path)
    assert done.returncode == 0 and api.violations == [] and len(api.requests) == 12
    assert "Every dismissal is challenged once" in json.dumps(api.requests[9])
    assert json.loads(files["diagnosis.json"])["is_real_incident"] is True
    assert json.loads(files["usage.json"])["finished_because"] == "recommendation submitted"
