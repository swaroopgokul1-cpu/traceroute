"""Tests for read_config, get_dependency_map and search_past_incidents. No Docker needed."""
import json
import re

import pytest

from tools import call_tool, get_evidence
from tools.config import REPO_ROOT, SERVICES


def result_of(name, **args):
    return call_tool(name, args)["result"]


def error_of(name, **args):
    return result_of(name, **args)["error"]


# ---------- read_config ----------

def test_read_config_hides_secrets_and_keeps_settings():
    settings = result_of("read_config", service="etl")
    assert settings["run_every_seconds"] == 30
    assert settings["database"]["host"] == "db"
    assert settings["database"]["password"] == "[MASKED_SECRET]"
    assert settings["carrier_api"]["api_key"] == "[MASKED_SECRET]"
    assert settings["last_reviewed"] == "2026-12-01"


@pytest.mark.parametrize("service", ["../../.env", "db", "etl.yaml", ""])
def test_read_config_refuses_other_files(service):
    assert "Use one of" in error_of("read_config", service=service)


def test_read_config_reports_missing_and_broken_files(tmp_path, monkeypatch):
    monkeypatch.setenv("PLATFORM_DIR", str(tmp_path))
    assert "Cannot read" in error_of("read_config", service="etl")
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "etl.yaml").write_text("password: [hunter2")
    error = error_of("read_config", service="etl")
    assert "not valid YAML" in error and "hunter2" not in error


@pytest.mark.parametrize("service", SERVICES)
def test_no_fake_secret_leaks_from_the_real_configs(service, monkeypatch):
    """Gokul marks every fake secret with FAKE-, so none may appear in the output."""
    monkeypatch.setenv("PLATFORM_DIR", "platform")
    raw = (REPO_ROOT / "platform" / "configs" / f"{service}.yaml").read_text(encoding="utf-8")
    assert re.search(r"FAKE-\w", raw), "this file no longer has a fake secret to test"
    settings = result_of("read_config", service=service)
    assert settings["service"] == service
    assert "FAKE-" not in json.dumps(settings)


# ---------- get_dependency_map ----------

def test_dependency_map_for_one_and_for_all():
    assert result_of("get_dependency_map", service="etl") == {"etl": ["db", "ingestion", "carrier_api"]}
    assert set(result_of("get_dependency_map")) == {"db", "carrier_api", "ingestion", "etl"}
    assert set(result_of("get_dependency_map", service=None)) == {"db", "carrier_api", "ingestion", "etl"}
    assert "Unknown service" in error_of("get_dependency_map", service="printer")


# ---------- search_past_incidents ----------

def test_search_puts_the_best_match_first():
    found = result_of("search_past_incidents", query="permission denied in ETL")
    assert [item["incident_id"] for item in found] == ["INC-TEST-002", "INC-TEST-001"]


def test_search_matches_word_forms_and_respects_limit():
    assert len(result_of("search_past_incidents", query="fails failing failed", limit=1)) == 1
    assert len(result_of("search_past_incidents", query="failing", limit=5.0)) == 2
    assert result_of("search_past_incidents", query="volcano") == []


def test_search_masks_emails():
    assert "asha@example.com" not in json.dumps(result_of("search_past_incidents", query="division"))


@pytest.mark.parametrize("args", [
    {"query": "the of and"}, {"query": "etl", "limit": 0}, {"query": "etl", "limit": 21},
    {"query": "etl", "limit": "many"}, {"query": "etl", "limit": True}, {},
])
def test_search_refuses_bad_requests(args):
    assert error_of("search_past_incidents", **args)


# ---------- Shared rules ----------

@pytest.mark.parametrize("name, args", [
    ("read_config", {"service": "etl"}),
    ("get_dependency_map", {}),
    ("search_past_incidents", {"query": "etl"}),
])
def test_every_new_tool_gets_an_evidence_id(name, args):
    record = call_tool(name, args)
    assert record["evidence_id"] == "E1" and record["tool"] == name
    assert get_evidence("E1") == record
    json.dumps(record)
