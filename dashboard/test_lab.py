"""Tests for the live-demo jobs: python -m pytest dashboard/test_lab.py -v   (no Docker needed)"""
import json
import subprocess
import threading
import time

import pytest

from approval import package
from dashboard import lab as lab_module

ALERT = {"alert_id": "ALT-1", "ts": "2026-12-27T10:00:00Z", "metric": "scan_volume", "value": 1,
         "baseline": 9, "message": "Scan volume is low"}


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "APPROVALS", tmp_path / "approvals")
    monkeypatch.setattr(lab_module, "ALERTS", tmp_path / "alerts")
    monkeypatch.setattr(lab_module, "TRACES", tmp_path / "traces")
    monkeypatch.setattr(lab_module, "EFFECTS", tmp_path / "effects.json")
    (tmp_path / "alerts").mkdir()
    return lab_module.Lab()


def program(monkeypatch, work=lambda: None, code=0, error=""):
    """Replace every real program with a pretend one. Returns the list of commands it was given."""
    commands = []

    def run(command, **options):
        commands.append(command)
        work()
        return subprocess.CompletedProcess(command, code, "", error)
    monkeypatch.setattr(subprocess, "run", run)
    return commands


def finish(lab):
    for _ in range(500):
        if not lab.job:
            return
        time.sleep(0.01)
    raise AssertionError("The job did not finish")


def test_run_agent_ends_with_a_pending_package(lab, tmp_path, monkeypatch):
    (tmp_path / "alerts" / "ALT-1.json").write_text(json.dumps(ALERT), encoding="utf-8")

    def pretend_agent():
        package.create("INC-ALT-1", {"incident_id": "INC-ALT-1"}, {}, tmp_path, {})
    commands = program(monkeypatch, pretend_agent)
    assert lab.run_agent() == ""
    finish(lab)
    assert lab.error == ""
    assert commands[0][1:3] == ["-m", "agent.run"]
    assert package.load("INC-ALT-1")["status"] == "pending"
    assert "already has a package" in lab.run_agent()       # never replaces a human's decision


def test_a_run_without_a_package_is_reported(lab, tmp_path, monkeypatch):
    (tmp_path / "alerts" / "ALT-1.json").write_text(json.dumps(ALERT), encoding="utf-8")
    program(monkeypatch)
    lab.run_agent()
    finish(lab)
    assert "did not save an approval package" in lab.error


def test_run_agent_needs_an_alert(lab):
    assert "no alert" in lab.run_agent()


def test_only_one_job_at_a_time(lab, monkeypatch):
    wait = threading.Event()
    program(monkeypatch, wait.wait)
    assert lab.inject() == ""
    assert "wait" in lab.repair()
    wait.set()
    finish(lab)


def test_nothing_is_broken_twice(lab, tmp_path):
    (tmp_path / "effects.json").write_text('{"from": "2026-12-27T10:00:00Z"}', encoding="utf-8")
    assert "already broken" in lab.inject()


def test_a_failure_is_explained(lab, monkeypatch):
    program(monkeypatch, code=1, error="Cannot connect to the Docker daemon at npipe")
    lab.inject()
    finish(lab)
    assert "Open Docker Desktop" in lab.error


def test_the_agent_and_its_tools_cannot_use_these_buttons():
    for folder in ("agent", "tools"):
        for path in (package.ROOT / folder).rglob("*.py"):
            assert "dashboard" not in path.read_text(encoding="utf-8"), path
