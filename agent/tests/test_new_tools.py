"""The four Level 2 tools: names, inputs and outputs match the contract."""
import inspect
import sys
from types import ModuleType

import pytest

from agent import tools_stub as stub
from agent.contract import DATA_TOOLS, build_tool_schemas
from agent.toolbox import Toolbox

A, B = "2026-12-23T09:30:00Z", "2026-12-23T10:30:00Z"
NEW = {"search_past_incidents": ["query", "limit"], "read_config": ["service"],
       "get_dependency_map": ["service"], "get_service_health": ["service", "start_ts", "end_ts"]}


def result(name, **args):
    record = Toolbox("agent.tools_stub").call(name, args)
    assert record["evidence_id"] == "E1"
    return record


@pytest.mark.parametrize("name", NEW)
def test_inputs_match_the_contract(name):
    assert list(inspect.signature(getattr(stub, name)).parameters) == NEW[name]
    schema = next(t for t in build_tool_schemas(["unknown"]) if t["name"] == name)
    assert list(schema["input_schema"]["properties"]) == NEW[name]


def test_past_incidents_have_every_field_and_respect_the_limit():
    found = result("search_past_incidents", query="etl failed on_time_rate", limit=None)["result"]
    assert len(found) == 3 and found[0]["incident_id"] == "PAST-014"
    assert set(found[0]) == {"incident_id", "date", "title", "symptoms", "root_cause",
                             "fix_applied", "failure_class"}
    assert len(result("search_past_incidents", query="etl failed on_time_rate", limit=1)["result"]) == 1
    assert result("search_past_incidents", query="zebra", limit=5)["status"] == "empty"


def test_config_secrets_are_masked():
    config = result("read_config", service="ingestion")["result"]
    assert config["consumer_workers"] == 2 and config["database"]["password"] == "[MASKED_SECRET]"


def test_dependency_map_for_one_or_all():
    assert result("get_dependency_map", service="etl")["result"] == {
        "etl": ["db", "ingestion", "carrier_api"]}
    assert len(result("get_dependency_map", service=None)["result"]) == 6


def test_health_shows_the_slow_service():
    slow = result("get_service_health", service="ingestion", start_ts=A, end_ts=B)["result"]
    assert set(slow) == {"error_rate", "last_success_ts", "latency_ms"}
    assert slow["latency_ms"] > 1_000_000
    assert result("get_service_health", service="etl", start_ts=A, end_ts=B)["result"]["error_rate"] == 0


def test_unknown_service_is_an_error_not_a_crash():
    assert result("read_config", service="nope")["status"] == "error"


def test_tools_that_are_not_merged_yet_are_not_offered(monkeypatch):
    module = ModuleType("fake_tools")
    module.call_tool, module.reset_evidence = stub.call_tool, stub.reset_evidence
    module.get_schemas = lambda: [{"name": n} for n in DATA_TOOLS[:4]]
    monkeypatch.setitem(sys.modules, "fake_tools", module)
    available = Toolbox("fake_tools").available
    names = [t["name"] for t in build_tool_schemas(["unknown"], available)]
    assert names == [*DATA_TOOLS[:4], "record_detection", "record_hypotheses", "submit_diagnosis",
                     "submit_recommendation"]
