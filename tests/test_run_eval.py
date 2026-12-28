"""Tests for eval/run_eval.py. No Docker or AI key needed."""
import json
import subprocess
from types import SimpleNamespace

import pytest

from eval import run_eval

ANSWER = {"fault": "bad_sql_in_etl", "is_real_incident": True, "failure_class": "code_regression",
          "affected_component": "etl", "cause": "a bad release", "start_ts": "2026-12-27T10:00:00Z"}


@pytest.fixture
def files(tmp_path, monkeypatch):
    """Never touch the real results."""
    monkeypatch.setattr(run_eval, "RESULTS_JSON", tmp_path / "results.json")
    monkeypatch.setattr(run_eval, "RESULTS_MD", tmp_path / "results.md")
    monkeypatch.setattr(run_eval, "SAMPLE_MD", tmp_path / "sample.md")
    monkeypatch.setattr(run_eval, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(run_eval, "ROOT", tmp_path)
    return tmp_path


# ---------- Measuring ----------

def test_sample_numbers_are_exactly_right():
    report = run_eval.build_report(run_eval.sample_rows(), sample=True)
    for line in ["| Detection accuracy (real incident or false alarm) | 4 of 5 (80%) |",
                 "| - real incidents recognised | 3 of 4 (75%) |",
                 "| - false alarms recognised | 1 of 1 (100%) |",
                 "| Diagnosis accuracy (also the right type and component) | 3 of 5 (60%) |",
                 "| Claims with evidence | 11 of 12 (92%) |",
                 "| Recommendations with risks, impact, validation and rollback | 3 of 4 (75%) |",
                 "| Average confidence when right | 0.90 |", "| Average confidence when wrong | 0.55 |",
                 "| Average time | 42 seconds |", "| Average tokens | 30,000 in, 2,000 out |",
                 "| Average tool calls | 9.0 |", "| Runs that did not finish | 1 |"]:
        assert line in report
    assert "FAKE SAMPLE DATA" in report


@pytest.mark.parametrize("fault, kind, component, given, ok", [
    ("storage_latency", "infrastructure", "db", "PostgreSQL database", True),
    ("storage_latency", "infrastructure", "db", "ingestion", False),
    ("carrier_api_rate_limit", "upstream_source", "carrier_api", "Carrier API", True),
    ("real_hub_outage", "infrastructure", "DEL-03", "hub DEL-03", True),
    ("real_hub_outage", "infrastructure", "DEL-03", "hub BOM-04", False),
])
def test_component_names(tmp_path, fault, kind, component, given, ok):
    run_eval._fake_run(tmp_path / "x", True, kind, given, 0.9)
    truth = {**ANSWER, "fault": fault, "failure_class": kind, "affected_component": component}
    assert run_eval.measure("run-01", tmp_path / "x", truth)["diagnosed"] is ok


def test_only_the_listed_alternatives_are_fair():
    def classes(**changes):
        return run_eval.expected_answer({**ANSWER, **changes})["failure_class"]
    assert classes() == ["code_regression"]
    assert classes(failure_class="infrastructure", affected_component="DEL-03") == ["infrastructure", "upstream_source"]
    assert classes(failure_class="infrastructure", affected_component="db") == ["infrastructure"]


def test_a_wrong_start_time_is_reported_but_not_a_wrong_diagnosis(tmp_path):
    run_eval._fake_run(tmp_path / "x", True, "code_regression", "etl", 0.9)
    row = run_eval.measure("run-01", tmp_path / "x", {**ANSWER, "start_ts": "2026-12-27T08:00:00Z"})
    assert row["checks"]["start"] is False and row["diagnosed"] is True


@pytest.mark.parametrize("change, missing", [
    ({"risks": []}, ["risks"]), ({"risks": [{"risk": "x", "mitigation": ""}]}, ["risks"]),
    ({"impact": {"business_impact": " "}}, ["impact"]), ({"rollback_plan": None}, ["rollback_plan"]), ({}, []),
])
def test_missing_parts_of_a_plan(change, missing):
    plan = {"risks": [{"risk": "x"}], "impact": {"a": "b"}, "validation_approach": ["x"], "rollback_plan": ["x"]}
    assert run_eval.missing_parts({**plan, **change}) == missing


def test_no_plan_at_all_is_missing_everything():
    assert run_eval.missing_parts(None) == list(run_eval.PLAN_PARTS)


def test_a_report_without_runs_does_not_crash():
    assert "nothing to measure" in run_eval.build_report([])


# ---------- Running, with a pretend platform and agent ----------

@pytest.fixture
def pretend(files, monkeypatch):
    state = SimpleNamespace(events=[], alert=0, agent=0)
    (files / "alert.json").write_text("{}")

    def platform(script, *args, **options):
        state.events.append(script)
        if script == "inject_fault.py" and not args:
            return SimpleNamespace(returncode=2, stdout="Choose one of: bad_sql_in_etl, false_alarm, random\n")
        return SimpleNamespace(returncode=state.alert if script == "wait_alert.py" else 0, stdout="alert.json\n")

    def agent(alert, out, *extra):
        state.events.append("agent")
        if not state.agent:
            run_eval._fake_run(out / "INC-1", True, "code_regression", "etl", 0.9)
        return state.agent

    def answer():
        state.events.append("answer")
        return ANSWER

    monkeypatch.setattr(run_eval, "platform", platform)
    monkeypatch.setattr(run_eval, "compose", lambda *a, **k: SimpleNamespace(stdout="db\netl\n"))
    monkeypatch.setattr(run_eval, "run_agent", agent)
    monkeypatch.setattr(run_eval, "read_answer", answer)
    return state


def saved():
    return json.loads(run_eval.RESULTS_JSON.read_text())


def test_the_answer_is_opened_only_after_the_agent_has_finished(pretend):
    assert run_eval.main(["--runs", "1"]) == 0
    assert pretend.events == ["check.py", "inject_fault.py", "wait_alert.py", "agent", "answer"]
    assert saved()[0]["diagnosed"] is True and "1 of 1 (100%)" in run_eval.RESULTS_MD.read_text()


def test_runs_are_added_to_the_list_unless_fresh(pretend):
    run_eval.main(["--runs", "2"])
    run_eval.main(["--runs", "1"])
    assert [row["name"] for row in saved()] == ["run-01", "run-02", "run-03"]
    run_eval.main(["--runs", "1", "--fresh"])
    assert [row["name"] for row in saved()] == ["run-01"]


def test_all_uses_the_injectors_own_list(pretend):
    run_eval.main(["--all"])
    assert len(saved()) == 2


def test_an_unknown_fault_is_refused(pretend, capsys):
    assert run_eval.main(["--faults", "volcano"]) == 2
    assert "Choose from: bad_sql_in_etl, false_alarm" in capsys.readouterr().err


def test_no_alert_counts_as_wrong(pretend):
    pretend.alert = 1
    run_eval.main(["--runs", "1"])
    assert saved()[0]["error"] == "no alert was raised" and saved()[0]["detected"] is False
    assert "agent" not in pretend.events


def test_it_stops_after_two_failed_runs(pretend, capsys):
    pretend.agent = 3
    assert run_eval.main(["--runs", "5"]) == 2
    assert len(saved()) == 2 and "daily limit" in capsys.readouterr().err


def test_docker_not_running_gives_a_clear_message(files, monkeypatch, capsys):
    def broken(*args, **options):
        raise subprocess.CalledProcessError(1, "docker")
    monkeypatch.setattr(run_eval, "compose", broken)
    assert run_eval.main(["--runs", "1"]) == 2
    assert "Is Docker Desktop open?" in capsys.readouterr().err


def test_the_sample_never_touches_the_real_results(files):
    assert run_eval.main(["--sample"]) == 0
    assert not run_eval.RESULTS_JSON.exists() and not run_eval.RESULTS_MD.exists()


def test_old_level_1_results_are_never_overwritten(files):
    run_eval.RESULTS_JSON.write_text('[{"name": "practice"}]')
    with pytest.raises(SystemExit, match="Level 1"):
        run_eval.main(["--report"])
