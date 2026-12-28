"""Run from the repo root: python -m pytest agent/tests -q   (no API key needed)"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from agent import tools_stub
from agent.contract import DIAGNOSIS_FIELDS, load_prompt, parse_failure_classes, parse_ts
from agent.llm import ask
from agent.run import load_alert
from agent.toolbox import MAX_RESULT_CHARS, Toolbox, redact_error
from agent.contract import dumps
from agent.verifier import verify

from .fake_api import FakeAPI
from .fake_gemini import FakeGemini

ROOT = Path(__file__).resolve().parents[2]
ALERT = ROOT / "agent" / "examples" / "alert_stub.json"
CLASSES, BENIGN = parse_failure_classes(load_prompt("system.md"))
A, B = "2026-12-23T08:30:00Z", "2026-12-23T10:30:00Z"

DETECT = ("record_detection", {
    "is_real_incident": True, "failure_class": "data_delay", "severity": "high",
    "incident_start_ts": "2026-12-23T09:12:00Z", "summary": "Rate collapsed", "evidence_ids": ["E1"]})
HYPOTHESES = ("record_hypotheses", {"hypotheses": [
    {"id": "H1", "statement": "Processing slowed", "failure_class": "config_change",
     "expected_evidence": "Growing lag", "status": "open", "evidence_ids": []},
    {"id": "H2", "statement": "Trucks were | really late", "failure_class": "demand_change",
     "expected_evidence": "Normal lag", "status": "refuted", "evidence_ids": ["E2"]}]})
GOOD = {
    "is_real_incident": True, "failure_class": "config_change", "severity": "high",
    "affected_component": "ingestion", "incident_start_ts": "2026-12-23T09:12:00Z",
    "root_cause": "A config change cut ingestion workers from 8 to 2.",
    "causal_chain": [{"claim": "Workers were cut", "evidence_ids": ["E3"]},
                     {"claim": "Lag grew", "evidence_ids": ["E2"]}],
    "confidence": 0.9, "evidence_ids": ["E3", "E4"], "missing_evidence": [],
    "timeline": [{"ts": "2026-12-23T09:12:00Z", "event": "Config change", "evidence_id": "E3"}]}
OBSERVE = [("get_metric", {"name": "on_time_rate", "start_ts": A, "end_ts": B}),
           ("get_metric", {"name": "ingestion_lag_seconds", "start_ts": A, "end_ts": B})]
INVESTIGATE = [("get_deploy_history", {"start_ts": A, "end_ts": B}),
               ("read_logs", {"service": "generator", "start_ts": A, "end_ts": B, "level": None}),
               ("get_dependency_map", {"service": None}),
               ("get_service_health", {"service": "db", "start_ts": A, "end_ts": B})]


PLAN = {
    "summary": "Put the ingestion workers back to 8.",
    "proposed_actions": [{"step": 1, "description": "Restore the worker count", "target_component": "ingestion",
                          "change_type": "config", "proposed_change_text": "consumer_workers: 2 -> 8"}],
    "risks": [{"risk": "More load on the database", "likelihood": "low", "mitigation": "Watch it for 10 minutes"}],
    "impact": {"affected_components": ["ingestion", "etl"], "affected_hubs_or_packages": "240 parcels were scanned late",
               "expected_downtime": "none", "business_impact": "Delivery times become correct again"},
    "validation_approach": ["ingestion_lag_seconds is back under 10 within 30 minutes",
                            "Every scan sent since 09:12 is stored once, with no missing rows"],
    "rollback_plan": ["If database errors appear, stop and call the database owner. Do not go back to 2 workers"],
    "alternatives_considered": [{"option": "Wait for the queue to drain", "why_not_chosen": "It keeps growing"}],
    "confidence": 0.85, "evidence_ids": ["E3", "E4"]}
RECOMMEND = [("submit_recommendation", PLAN)]


def submit(**changes):
    return ("submit_diagnosis", {**copy.deepcopy(GOOD), **changes})


def run_cli(api: FakeAPI, tmp_path: Path, *extra, root: Path = ROOT, alert: Path = ALERT, stub=True,
            package=False):
    # Settings here win over .env, so tests never reach a real API.
    env = {**os.environ, "LLM_PROVIDER": "gemini" if isinstance(api, FakeGemini) else "anthropic_api",
           "ANTHROPIC_API_KEY": "test", "LLM_MODEL": "fake-model", "ANTHROPIC_BASE_URL": api.url,
           "GEMINI_API_KEY": "test", "GOOGLE_GEMINI_BASE_URL": api.url, "AGENT_EFFORT": "medium", "NO_PROXY": "127.0.0.1",
           "no_proxy": "127.0.0.1"}
    command = [sys.executable, "-m", "agent.run", "--alert", str(alert), "--out", str(tmp_path), *extra]
    if not package:         # tests must never touch your real approvals/ folder
        command.append("--no-package")
    done = subprocess.run(command + (["--stub"] if stub else []), cwd=root, env=env,
                          capture_output=True, text=True, timeout=120)
    folders = [p for p in tmp_path.iterdir() if p.is_dir()]
    files = {p.name: p.read_text(encoding="utf-8") for p in folders[0].iterdir()} if folders else {}
    return done, files


def check(draft, evidence=None):
    evidence = evidence or {f"E{i}": {"status": "ok"} for i in range(1, 5)}
    return verify(draft, evidence, "INC-1", B, CLASSES, BENIGN)


# ------------------------------------------------------------- whole program
@pytest.fixture(params=[FakeAPI, FakeGemini], ids=["claude", "gemini"])
def fake(request):
    return request.param


def test_full_run_writes_every_file(tmp_path, fake):
    with fake([OBSERVE, [DETECT, HYPOTHESES], INVESTIGATE, [submit()], RECOMMEND]) as api:
        done, files = run_cli(api, tmp_path)
    assert done.returncode == 0, done.stderr
    assert api.violations == []
    assert set(files) == {"trace.json", "usage.json", "diagnosis.json", "verification.json", "report.md",
                          "recommendation.json"}
    diagnosis = json.loads(files["diagnosis.json"])
    assert list(diagnosis) == DIAGNOSIS_FIELDS
    assert diagnosis["incident_id"] == "INC-STUB-001"
    assert diagnosis["evidence_ids"] == ["E2", "E3", "E4"]
    usage = json.loads(files["usage.json"])
    assert usage["tool_calls"] == 6 and usage["llm_calls"] == 5
    assert usage["input_tokens"] == 5 * 160 and usage["output_tokens"] == 100
    assert usage["model_version"] == "fake-model-1"
    trace = json.loads(files["trace.json"])
    assert [e["type"] for e in trace["events"]].count("llm_call") == 5
    assert trace["prompts"]["system.md"] == load_prompt("system.md")
    assert "consumer_workers" in files["report.md"]
    assert "abc123" not in files["trace.json"] and "ops.lead" not in files["trace.json"]


def test_tool_budget_and_phase_order_are_enforced(tmp_path, fake):
    one = ("get_metric", {"name": "scan_volume", "start_ts": A, "end_ts": B})
    with fake([[submit()], [DETECT], [one, one], [HYPOTHESES], [DETECT, HYPOTHESES], [submit()],
                  [one] * 20, [submit()], RECOMMEND]) as api:
        done, files = run_cli(api, tmp_path)
    assert done.returncode == 0 and api.violations == []
    trace = json.loads(files["trace.json"])
    assert json.loads(files["usage.json"])["tool_calls"] == 15
    assert sum(e["type"] == "tool_call_refused" for e in trace["events"]) == 7
    steps = [(e["name"], e["accepted"]) for e in trace["events"] if e["type"] == "step"][:-1]
    assert steps == [("submit_diagnosis", False), ("record_detection", False),
                     ("record_hypotheses", False), ("record_detection", True),
                     ("record_hypotheses", True), ("submit_diagnosis", False),
                     ("submit_diagnosis", True)]


def test_fake_citation_is_returned_then_corrected(tmp_path):
    bad = submit(causal_chain=[{"claim": "Invented", "evidence_ids": ["E99"]}])
    with FakeAPI([OBSERVE, [DETECT, HYPOTHESES], INVESTIGATE, [bad], [submit()], RECOMMEND]) as api:
        done, files = run_cli(api, tmp_path)
    assert json.loads(files["verification.json"])["status"] == "supported"
    assert "E99, which does not exist" in json.dumps(api.requests[-2]["messages"][-1])


def test_repeated_fake_citation_ends_inconclusive(tmp_path):
    bad = submit(evidence_ids=["E99"])
    with FakeAPI([OBSERVE, [DETECT, HYPOTHESES], INVESTIGATE, [bad], [bad], [bad], RECOMMEND]) as api:
        done, files = run_cli(api, tmp_path)
    diagnosis = json.loads(files["diagnosis.json"])
    assert len(api.requests) == 9  # three attempts at the diagnosis, three at the plan
    # An unproven diagnosis must not lead to a fix, even if the model insists.
    assert json.loads(files["recommendation.json"])["summary"].startswith("Investigate further")
    assert diagnosis["confidence"] < 0.5 and diagnosis["missing_evidence"]
    assert diagnosis["root_cause"].startswith("INCONCLUSIVE")
    assert "E99" not in diagnosis["evidence_ids"]


@pytest.mark.parametrize("step", ["refusal", "max_tokens", "end_turn", "schema_enforcement_failed"])
def test_bad_model_endings_still_give_a_diagnosis(tmp_path, step, fake):
    with fake([OBSERVE, step]) as api:
        done, files = run_cli(api, tmp_path)
    assert done.returncode == 0 and api.violations == []
    diagnosis = json.loads(files["diagnosis.json"])
    assert diagnosis["failure_class"] == "unknown" and diagnosis["missing_evidence"]


def test_api_failure_keeps_the_trace(tmp_path, fake):
    with fake([OBSERVE, 401]) as api:
        done, files = run_cli(api, tmp_path)
    assert done.returncode == 3 and "401" in done.stderr
    assert json.loads(files["usage.json"])["tool_calls"] == 2
    assert json.loads(files["diagnosis.json"])["confidence"] == 0


def test_at_most_12_model_calls(tmp_path, fake):
    one = ("get_metric", {"name": "scan_volume", "start_ts": A, "end_ts": B})
    with fake([OBSERVE, [DETECT, HYPOTHESES], [one]]) as api:
        done, files = run_cli(api, tmp_path)
    assert len(api.requests) == 12 and "12 model calls" in done.stdout + files["report.md"]
    diagnosis = json.loads(files["diagnosis.json"])
    assert diagnosis["evidence_ids"] == ["E1"] and diagnosis["confidence"] == 0


def test_ask_returns_text(monkeypatch, fake):
    for name, value in {"LLM_PROVIDER": "gemini" if fake is FakeGemini else "anthropic_api",
                        "LLM_MODEL": "fake-model", "GEMINI_API_KEY": "test", "ANTHROPIC_API_KEY": "test",
                        "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}.items():
        monkeypatch.setenv(name, value)
    with fake(["end_turn"]) as api:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", api.url)
        monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", api.url)
        assert ask("Be brief.", "Hello") == "..."


def test_powershell_utf16_alert_file(tmp_path):
    path = tmp_path / "alert.json"
    path.write_text(ALERT.read_text(encoding="utf-8"), encoding="utf-16")
    assert load_alert(path, parse_ts)["alert_id"] == "STUB-001"


def test_alert_id_cannot_escape_the_traces_folder(tmp_path):
    alert = tmp_path / "alert.json"
    alert.write_text(json.dumps({**json.loads(ALERT.read_text()), "alert_id": "../../evil"}))
    out = tmp_path / "out"
    out.mkdir()
    with FakeAPI(["refusal"]) as api:
        run_cli(api, out, alert=alert)
    assert [p.name for p in out.iterdir()] == ["INC-______evil"]


def test_real_tools_package_and_platform_folder(tmp_path):
    """Swap test: a repo copy with a tools/ package, as the contract describes."""
    repo = tmp_path / "repo"
    shutil.copytree(ROOT / "agent", repo / "agent")
    shutil.copytree(ROOT / "prompts", repo / "prompts")
    (repo / "platform").mkdir()
    (repo / "platform" / "generator.py").write_text("x = 1\n")
    (repo / "tools").mkdir()
    (repo / "tools" / "__init__.py").write_text("from tools.registry import call_tool, reset_evidence\n")
    (repo / "tools" / "registry.py").write_text("from agent.tools_stub import call_tool, reset_evidence\n")
    out = tmp_path / "out"
    out.mkdir()
    with FakeAPI([OBSERVE, [DETECT, HYPOTHESES], INVESTIGATE, [submit()], RECOMMEND]) as api:
        done, files = run_cli(api, out, root=repo, stub=False)
    assert done.returncode == 0, done.stderr
    assert json.loads(files["usage.json"])["tools_module"] == "tools"
    assert json.loads(files["verification.json"])["status"] == "supported"
    (repo / "platform" / "__init__.py").write_text("")
    with FakeAPI(["refusal"]) as api:
        done, _ = run_cli(api, out, root=repo, stub=False)
    assert done.returncode == 2


# ------------------------------------------------------------------ verifier
def test_good_diagnosis_passes():
    result = check(GOOD)
    assert result.status == "supported" and result.problems == []


@pytest.mark.parametrize("change", [
    {"confidence": 0.49}, {"confidence": float("nan")}, {"confidence": 7}, {"confidence": None},
    {"evidence_ids": []}, {"evidence_ids": ["E77"]}, {"causal_chain": []},
    {"causal_chain": [{"claim": "x", "evidence_ids": []}]},
    {"root_cause": "Because of this [E88]"}, {"root_cause": ""},
    {"failure_class": "unknown"}, {"failure_class": "false_alarm"}, {"failure_class": "made_up"}])
def test_weak_diagnosis_is_inconclusive(change):
    result = check({**GOOD, **change})
    assert result.status == "inconclusive"
    assert result.diagnosis["confidence"] < 0.5 and result.diagnosis["missing_evidence"]


def test_failed_tool_call_is_not_evidence():
    evidence = {f"E{i}": {"status": "error"} for i in range(1, 5)}
    assert check(GOOD, evidence).status == "inconclusive"


def test_false_alarm_can_be_supported():
    draft = {**GOOD, "is_real_incident": False, "failure_class": "false_alarm", "severity": "none",
             "causal_chain": [], "incident_start_ts": None}
    assert check(draft).status == "supported"


def test_empty_draft_does_not_crash():
    assert check({}).status == "inconclusive"
    assert check({"causal_chain": "x", "timeline": [1], "evidence_ids": None}).status == "inconclusive"


# ------------------------------------------------------------ tools and code
def test_long_results_are_shortened_and_errors_redacted(monkeypatch):
    monkeypatch.setitem(tools_stub._TOOLS, "run_sql", lambda query: [{"n": i, "text": "x" * 50} for i in range(5000)])
    record = Toolbox("agent.tools_stub").call("run_sql", {"query": "select 1"})
    assert len(dumps(record["result"])) <= MAX_RESULT_CHARS and "5000" in record["note"]
    assert record["result"][-1]["n"] == 4999
    assert "hunter2" not in redact_error("postgresql://u:hunter2@db password=hunter2")


@pytest.mark.parametrize("query", ["DELETE FROM shipments", "SELECT 1; DROP TABLE shipments",
                                   "WITH x AS (DELETE FROM shipments RETURNING 1) SELECT 1"])
def test_stub_sql_is_read_only(query):
    assert Toolbox("agent.tools_stub").call("run_sql", {"query": query})["status"] == "error"


def test_agent_code_names_no_failure_class():
    files = [p for p in (ROOT / "agent").glob("*.py") if p.name != "tools_stub.py"]
    assert len(files) >= 8
    for path in files:
        text = path.read_text(encoding="utf-8")
        for name in set(CLASSES) - {"unknown"}:
            assert not re.search(rf"\b{name}\b", text), f"{path.name} mentions {name}"
