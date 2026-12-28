"""Checks that the sample packages follow the team contract exactly."""
import json

import pytest

from approval import package
from approval.samples import load
from approval.samples.recommendations import SAMPLES

PACKAGE_KEYS = {"package_id", "incident_id", "created_ts", "status", "diagnosis", "recommendation",
                "evidence", "trace_path", "usage", "history", "version"}
RECOMMENDATION_KEYS = {"incident_id", "summary", "proposed_actions", "risks", "impact",
                       "validation_approach", "rollback_plan", "alternatives_considered",
                       "confidence", "evidence_ids"}


@pytest.fixture
def loaded(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "APPROVALS", tmp_path / "approvals")
    assert load.load_all() == len(SAMPLES)
    return {name: package.load(r["incident_id"]) for name, (_, r) in SAMPLES.items()}


def test_samples_follow_the_contract(loaded):
    for item in loaded.values():
        assert set(item) == PACKAGE_KEYS
        advice = item["recommendation"]
        assert set(advice) == RECOMMENDATION_KEYS
        assert advice["summary"].startswith("SAMPLE")
        for action in advice["proposed_actions"]:
            assert action["change_type"] in ("code", "config", "data", "infra", "ops")
        for risk in advice["risks"]:
            assert risk["likelihood"] in ("low", "medium", "high")


def test_every_cited_item_was_really_retrieved(loaded):
    for item in loaded.values():
        assert item["evidence"]
        assert all(e["tool"] != "not found" for e in item["evidence"]), item["incident_id"]


def test_samples_show_different_decisions(loaded):
    assert {name: (item["status"], item["version"]) for name, item in loaded.items()} == {
        "etl": ("pending", 1), "schema": ("pending", 1), "ingestion": ("approved", 2),
        "hub": ("rejected", 1), "false_alarm": ("approved", 1)}


def test_loading_again_changes_nothing(loaded):
    before = json.dumps(loaded, sort_keys=True)
    assert load.load_all() == 0
    after = {name: package.load(r["incident_id"]) for name, (_, r) in SAMPLES.items()}
    assert json.dumps(after, sort_keys=True) == before
