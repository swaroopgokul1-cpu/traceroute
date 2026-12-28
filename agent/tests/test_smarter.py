"""Looking upstream, past incidents as hints only, and distrust of flagged results."""
from agent import tools_stub
from agent.contract import DATA_TOOLS, build_tool_schemas
from agent.loop import INVESTIGATION_CALLS, MAX_TOOL_CALLS
from agent.toolbox import Toolbox
from agent.verifier import verify

from .test_agent import BENIGN, CLASSES, GOOD, B
from .test_dismissal import investigation, record

CAUSE = {"is_real_incident": True, "failure_class": "data_quality", "affected_component": "etl service"}
MAP = {"tool": "get_dependency_map", "status": "ok", "args": {}, "result": {
    "db": [], "carrier_api": [], "ingestion": ["db"], "etl": ["ingestion", "carrier_api"]}}


def upgraded(records, **options):
    run = investigation(records, **options)
    run.toolbox.available = DATA_TOOLS
    return run


def test_a_cause_without_a_look_upstream_is_sent_back_once():
    run = upgraded([record("get_metric")], calls_used=MAX_TOOL_CALLS)
    text, is_error = run._submit(CAUSE)
    assert is_error and "get_dependency_map" in text
    assert run.extra_calls == 3                 # the check is possible even with a spent budget
    assert run._submit(CAUSE)[1] is False       # asked once only


def test_unchecked_upstream_services_are_named():
    run = upgraded([MAP, record("read_logs", service="ingestion")])
    text, is_error = run._submit(CAUSE)
    assert is_error and "carrier_api" in text and "ingestion" not in text
    assert "keep your conclusion" in text       # a healthy service must not become the answer


def test_reading_the_map_is_not_enough():
    run = upgraded([record("get_metric")])
    assert "get_dependency_map" in run._submit(CAUSE)[0]
    run.toolbox.evidence["E2"] = MAP            # it reads the map, but checks nothing in it
    text, is_error = run._submit(CAUSE)
    assert is_error and "carrier_api, ingestion" in text
    assert run._submit(CAUSE)[1] is False       # never more than twice


def test_no_question_when_upstream_was_checked():
    run = upgraded([MAP, record("read_logs", service="ingestion"),
                    record("get_service_health", service="carrier_api")])
    assert run._submit(CAUSE)[1] is False


def test_no_question_when_it_could_not_be_answered():
    assert upgraded([], model_calls=INVESTIGATION_CALLS - 1)._submit(CAUSE)[1] is False
    run = upgraded([])
    run.toolbox.available = DATA_TOOLS[:4]      # the map tool is not merged yet
    assert run._submit(CAUSE)[1] is False


def check(evidence):
    return verify(GOOD, evidence, "INC-1", B, CLASSES, BENIGN)


def clean():
    return {f"E{i}": {"status": "ok", "tool": "read_logs"} for i in range(1, 5)}


def test_past_incidents_cannot_prove_a_diagnosis():
    evidence = clean()
    evidence["E3"]["tool"] = evidence["E4"]["tool"] = "search_past_incidents"
    result = check(evidence)
    assert result.status == "inconclusive" and any("hints, not proof" in p for p in result.problems)
    assert not {"E3", "E4"} & set(result.diagnosis["evidence_ids"])


def test_flagged_results_alone_cannot_prove_a_root_cause():
    evidence = clean()
    evidence["E3"]["suspicious_content"] = evidence["E4"]["suspicious_content"] = True
    assert check(evidence).status == "inconclusive"
    del evidence["E4"]["suspicious_content"]    # one clean source is enough
    assert check(evidence).status == "supported"


def test_the_flag_reaches_the_evidence_record():
    box = Toolbox("agent.tools_stub")
    day = {"start_ts": "2026-12-23T08:00:00Z", "end_ts": "2026-12-23T10:30:00Z"}
    assert box.call("read_logs", {"service": "generator", **day})["suspicious_content"] is True
    assert "suspicious_content" not in box.call("read_logs", {"service": "carrier_api", **day})


def test_log_services_follow_what_the_tools_accept(monkeypatch):
    monkeypatch.setattr(tools_stub, "get_schemas", lambda: [{"name": "read_logs", "parameters": {
        "properties": {"service": {"enum": ["etl"]}}}}], raising=False)
    box = Toolbox("agent.tools_stub")
    logs = next(t for t in build_tool_schemas(["unknown"], box.available, box.log_services)
                if t["name"] == "read_logs")
    assert logs["input_schema"]["properties"]["service"]["enum"] == ["etl"]
