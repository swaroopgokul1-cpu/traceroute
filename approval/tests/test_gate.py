"""Safety tests for the human approval gate.

    python -m pytest approval -v

Each test tries to break one rule. They use a temporary folder, so your real packages in
approvals/ are never touched. No Docker, internet or AI key is needed.
"""
import ast
import hashlib
import inspect
import json
import socket
import subprocess

import pytest

from approval import package, rerun
from approval.decide import NOT_A_PERSON, DecisionError, decide

INCIDENT = "INC-TEST-1"
ROOT = package.ROOT
DIAGNOSIS = {"incident_id": INCIDENT, "is_real_incident": True, "failure_class": "config_change",
             "severity": "high", "affected_component": "ingestion", "root_cause": "Example cause",
             "confidence": 0.8, "evidence_ids": ["E1"]}
RECOMMENDATION = {"incident_id": INCIDENT, "summary": "Example fix", "confidence": 0.7,
                  "evidence_ids": ["E1"], "proposed_actions": [
                      {"step": 1, "description": "Restore the setting", "target_component": "ingestion",
                       "change_type": "config", "proposed_change_text": "on_invalid: quarantine"}]}


@pytest.fixture(autouse=True)
def safe_place(tmp_path, monkeypatch):
    """Before every test: use a temporary folder, and block programs and network calls."""
    monkeypatch.setattr(package, "APPROVALS", tmp_path / "approvals")

    def blocked(*args, **kwargs):
        raise AssertionError("The gate tried to run a program or use the network")
    monkeypatch.setattr(subprocess, "Popen", blocked)      # every way of starting a program uses this
    monkeypatch.setattr("os.system", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)


@pytest.fixture
def trace(tmp_path):
    """A tiny agent trace in which only E1 was really retrieved."""
    path = tmp_path / "trace.json"
    path.write_text(json.dumps({"alert": {"alert_id": "TEST-1"}, "events": [
        {"type": "tool_call", "evidence_id": "E1", "tool": "read_logs",
         "args": {"service": "ingestion"},
         "result": [{"level": "ERROR", "message": "queue blocked"}]}]}), encoding="utf-8")
    return path


@pytest.fixture
def pending(trace):
    return package.create(INCIDENT, DIAGNOSIS, RECOMMENDATION, trace, {"tool_calls": 1})


def project_files():
    """A fingerprint of every platform, tool and agent file."""
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for folder in ("platform", "tools", "agent", "prompts")
            for p in (ROOT / folder).rglob("*")
            if p.is_file() and p.suffix in (".py", ".yaml", ".json", ".sql", ".md")
            and ".runtime" not in p.parts and p.name != "deploys.json"}


# ------------------------------------------------ rule 1: the agent cannot approve its own work

def test_a_new_package_is_always_pending(pending):
    assert pending["status"] == "pending"
    assert pending["history"] == []


def test_the_agent_cannot_ask_for_an_approved_package(trace):
    assert list(inspect.signature(package.create).parameters) == [
        "incident_id", "diagnosis", "recommendation", "trace_path", "usage"]
    sneaky = {**RECOMMENDATION, "status": "approved",
              "history": [{"reviewer": "Hrithik", "decision": "approve"}]}
    made = package.create(INCIDENT, {**DIAGNOSIS, "status": "approved"}, sneaky, trace, {})
    assert made["status"] == "pending"
    assert made["history"] == []


@pytest.mark.parametrize("name", sorted(NOT_A_PERSON) + ["AGENT", "  Agent  "])
def test_an_ai_name_cannot_decide(pending, name):
    with pytest.raises(DecisionError):
        decide(INCIDENT, "approve", name)
    assert package.load(INCIDENT)["status"] == "pending"


def test_agent_and_tools_code_never_reach_the_decision_code():
    """The agent may import create() from approval.package, and nothing else from approval."""
    for folder in ("agent", "tools"):
        for path in (ROOT / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert "approval.decide" not in text, f"{path} mentions approval.decide"
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("approval"):
                    names = {(node.module, alias.name) for alias in node.names}
                    assert names <= {("approval", "package"), ("approval.package", "create")}, path


# ------------------------------------------------ rule 2: every decision needs a named human

@pytest.mark.parametrize("decision", ["approve", "reject", "send_back"])
@pytest.mark.parametrize("name", ["", "   ", None])
def test_a_reviewer_name_is_required(pending, decision, name):
    with pytest.raises(DecisionError, match="reviewer name is required"):
        decide(INCIDENT, decision, name, "a comment")
    assert package.load(INCIDENT)["status"] == "pending"


def test_who_when_and_why_are_recorded(pending):
    entry = decide(INCIDENT, "approve", "Hrithik", "Looks right")["history"][-1]
    assert set(entry) == {"ts", "reviewer", "decision", "comment"}
    assert (entry["reviewer"], entry["decision"], entry["comment"]) == (
        "Hrithik", "approve", "Looks right")


def test_nobody_can_approve_a_version_they_have_not_seen(pending, trace):
    package.create(INCIDENT, DIAGNOSIS, RECOMMENDATION, trace, {})      # now version 2
    with pytest.raises(DecisionError, match="now version 2"):
        decide(INCIDENT, "approve", "Hrithik", version=1)


@pytest.mark.parametrize("first", ["approve", "reject"])
def test_a_decision_cannot_be_changed_afterwards(pending, first):
    decide(INCIDENT, first, "Hrithik")
    for second in ("approve", "reject", "send_back"):
        with pytest.raises(DecisionError, match="already"):
            decide(INCIDENT, second, "Hrithik", "a comment")


# ------------------------------------------------ rule 3: approving changes nothing in the system

@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_a_decision_only_changes_the_package(pending, decision):
    before = project_files()
    changed = decide(INCIDENT, decision, "Hrithik")
    assert project_files() == before
    for key in set(pending) - {"status", "history"}:
        assert changed[key] == pending[key], f"{key} was changed"
    files = {p.name for p in package.folder_for(INCIDENT).rglob("*") if p.is_file()}
    assert files == {"package.json", "package.md"}


def test_a_suggested_command_is_never_run(trace, tmp_path):
    target = tmp_path / "hacked.txt"
    action = {"step": 1, "description": "Run this", "target_component": "etl", "change_type": "ops",
              "proposed_change_text": f"echo hacked > {target}"}
    package.create(INCIDENT, DIAGNOSIS, {**RECOMMENDATION, "proposed_actions": [action]}, trace, {})
    decide(INCIDENT, "approve", "Hrithik")
    assert not target.exists()


def test_gate_code_has_no_way_to_change_the_system():
    for name in ("package.py", "decide.py"):
        tree = ast.parse((ROOT / "approval" / name).read_text(encoding="utf-8"))
        imported = {alias.name.split(".")[0] for node in ast.walk(tree)
                    if isinstance(node, ast.Import) for alias in node.names}
        imported |= {(node.module or "").split(".")[0] for node in ast.walk(tree)
                     if isinstance(node, ast.ImportFrom)}
        called = {node.func.id for node in ast.walk(tree)
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        assert not imported & {"os", "subprocess", "psycopg", "socket", "requests", "docker", "platform"}
        assert not called & {"exec", "eval", "compile", "__import__"}


# ------------------------------------------------ send back: the agent looks again, then stops again

def test_send_back_makes_a_new_pending_version(pending, trace, monkeypatch):
    def pretend_agent(command, **options):
        package.create(INCIDENT, DIAGNOSIS, RECOMMENDATION, trace, {})
        return subprocess.CompletedProcess(command, 0, "", "")
    monkeypatch.setattr(subprocess, "run", pretend_agent)
    sent = decide(INCIDENT, "send_back", "Hrithik", "Check ingestion again")
    assert sent["status"] == "sent_back"
    new = rerun.rerun_agent(sent, "Check ingestion again")
    assert (new["version"], new["status"]) == (2, "pending")
    assert new["history"] == sent["history"]
    old = package.folder_for(INCIDENT) / "versions" / "package-v1.json"
    assert json.loads(old.read_text(encoding="utf-8"))["status"] == "sent_back"


def test_send_back_needs_a_comment(pending):
    with pytest.raises(DecisionError, match="comment"):
        decide(INCIDENT, "send_back", "Hrithik", "  ")


def test_only_the_agent_can_be_started_and_a_comment_is_never_a_command(pending, monkeypatch):
    started = []

    def fake_run(command, **options):
        started.append((command, options))
        return subprocess.CompletedProcess(command, 1, "", "stopped by the test")
    monkeypatch.setattr(subprocess, "run", fake_run)
    comment = "check etl & del /q * ; rm -rf /"
    sent = decide(INCIDENT, "send_back", "Hrithik", comment)
    with pytest.raises(RuntimeError):
        rerun.rerun_agent(sent, comment)
    (command, options), = started
    assert command[1:3] == ["-m", "agent.run"]
    assert f"--reviewer-comment={comment}" in command       # one single piece of text
    assert not options.get("shell")


# ------------------------------------------------ honest and safe content

def test_evidence_the_agent_never_retrieved_is_marked(trace):
    made = package.create(INCIDENT, {**DIAGNOSIS, "evidence_ids": ["E1", "E99"]}, None, trace, {})
    found = {e["evidence_id"]: e["short_summary"] for e in made["evidence"]}
    assert "queue blocked" in found["E1"]
    assert "NOT IN THE TRACE" in found["E99"]


def test_secrets_are_masked(trace):
    made = package.create(INCIDENT, {**DIAGNOSIS, "root_cause": "password=hunter2 for a@b.com"},
                          RECOMMENDATION, trace, {})
    decide(INCIDENT, "reject", "Hrithik", "the token=abc123xyz is visible")
    saved = "".join(p.read_text(encoding="utf-8")
                    for p in package.folder_for(INCIDENT).glob("package.*"))
    assert made["package_id"] in saved
    for secret in ("hunter2", "a@b.com", "abc123xyz"):
        assert secret not in saved


@pytest.mark.parametrize("name", ["../agent", "a/b", "a\\b", "C:evil", "", ".."])
def test_an_incident_id_cannot_point_to_another_folder(trace, name):
    with pytest.raises(ValueError):
        package.create(name, {}, {}, trace, {})
    with pytest.raises(DecisionError):
        decide(name, "approve", "Hrithik")
