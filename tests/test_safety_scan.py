"""The safety test: tools/ and agent/ must not be able to change anything.

1. Read the code and fail if it could change something (tests/safety_scan.py).
2. Really run the tools and the agent, and fail if they write in the wrong place.

No Docker or AI key needed. The agent talks to a fake AI on this computer.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from tests.safety_scan import (ANSWERS, COMMANDS, EXCEPTIONS, FILES, LOADS, NETWORK, ROOT, SQL, scan,
                               scan_project)

WATCHER = ROOT / "tests" / "watch_writes.py"


# ---------- 1. Read the code ----------

def test_tools_and_agent_cannot_change_anything():
    problems, _ = scan_project()
    assert not problems, "\n" + "\n".join(
        f"{name} line {line} {rule}: {code}" for name, line, rule, code in problems)


def test_every_exception_has_a_reason_and_no_command_is_ever_allowed():
    assert all(EXCEPTIONS.values())
    assert not {COMMANDS, ANSWERS} & {rule for _, rule in EXCEPTIONS}
    assert {name for name, rule in EXCEPTIONS if rule == FILES} == {
        "agent/recorder.py", "agent/approval_stub.py"}


@pytest.mark.parametrize("code, rule", [
    ("import subprocess", COMMANDS), ("from subprocess import run", COMMANDS),
    ("import os\nos.system('ls')", COMMANDS), ("import os as o\no.popen('ls')", COMMANDS),
    ("from os import system", COMMANDS), ("from os import remove as r", FILES),
    ("import os\nos.remove('x')", FILES), ("import shutil", FILES),
    ("open('x', 'w')", FILES), ("open('x', mode='a')", FILES), ("open('x', 'r+')", FILES),
    ("open('x', some_mode)", FILES), ("path.open('w')", FILES), ("path.write_text('x')", FILES),
    ("path.unlink()", FILES), ("path.replace(other)", FILES),
    ("q = 'INSERT INTO etl_runs VALUES (1)'", SQL), ("q = 'update shipments set eta_ts = null'", SQL),
    ("q = 'DELETE FROM shipments'", SQL), ("q = f'DELETE FROM {table}'", SQL),
    ("q = f'UPDATE {table} SET x = 1'", SQL), ("q = 'DROP TABLE x'", SQL),
    ("q = 'TRUNCATE shipments'", SQL), ("q = 'GRANT ALL ON x TO y'", SQL),
    ("eval('1')", LOADS), ("exec(text)", LOADS), ("import importlib\nimportlib.import_module(x)", LOADS),
    ("import requests", NETWORK), ("from urllib.request import urlopen", NETWORK),
    ("p = 'eval/ground_truth/current.json'", ANSWERS), ("p = root / '.runtime'", ANSWERS),
])
def test_dangerous_code_is_found(code, rule):
    assert rule in {found for _, found, _ in scan(code)}


@pytest.mark.parametrize("code", [
    "open('x')", "open('x', encoding='utf-8')", "open('x', 'rb')", "path.read_text()", "path.open()",
    "text.replace('a', 'b')", "moment.replace(tzinfo=None)", "import re\nre.compile('x')",
    "q = 'SELECT * FROM shipments'", "BLOCKED = ('INSERT', 'UPDATE', 'DELETE')",
    "note = 'last update set by a person'", "'''A note: never DELETE FROM shipments.'''",
    "from urllib.parse import quote", "import os\nos.environ.get('X')",
])
def test_harmless_code_is_not_reported(code):
    assert scan(code) == []


# ---------- 2. Run it and watch ----------

def watch(tmp_path, module, *args, cwd=ROOT, **settings):
    """Run a module and return (finished process, everything it changed)."""
    report = tmp_path / "report.json"
    done = subprocess.run(
        [sys.executable, str(WATCHER), str(report), module, *args], cwd=cwd, capture_output=True,
        text=True, encoding="utf-8", timeout=180,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", **settings})
    assert report.is_file(), done.stderr
    return done, json.loads(report.read_text(encoding="utf-8"))


def test_the_watcher_notices_writes_and_commands(tmp_path):
    (tmp_path / "naughty.py").write_text(
        "import subprocess, sys\nopen('a.txt', 'w').close()\nsubprocess.run([sys.executable, '-c', ''])\n")
    _, events = watch(tmp_path, "naughty", cwd=tmp_path)
    assert ["write", os.path.realpath(tmp_path / "a.txt")] in events
    assert any(kind == "command" for kind, _ in events)


def test_no_tool_changes_anything(tmp_path):
    (tmp_path / "all_tools.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from tools import call_tool\n"
        "from tools.registry import FUNCTIONS\n"
        "when = {'start_ts': '2026-12-23T04:00:00Z', 'end_ts': '2026-12-23T05:00:00Z'}\n"
        "calls = {'run_sql': {'query': 'SELECT 1'}, 'read_logs': {'service': 'etl', **when},\n"
        "         'get_metric': {'name': 'scan_volume', **when}, 'get_deploy_history': when,\n"
        "         'search_past_incidents': {'query': 'etl'}, 'read_config': {'service': 'etl'},\n"
        "         'get_dependency_map': {}, 'get_service_health': {'service': 'etl', **when}}\n"
        "assert set(calls) == set(FUNCTIONS), 'add the new tool to this test'\n"
        "for name, args in calls.items():\n"
        "    call_tool(name, args)\n"
        "print('called', len(calls))\n")
    done, events = watch(tmp_path, "all_tools", cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    assert f"called {8}" in done.stdout
    assert events == []


def test_the_agent_writes_only_in_traces_and_approvals(tmp_path):
    """A whole run with a fake AI, in a copy of the project so real results are not touched."""
    pytest.importorskip("duckdb", reason="run: pip install -r agent/requirements.txt")
    pytest.importorskip("google.genai", reason="run: pip install -r agent/requirements.txt")
    from agent.tests import test_agent as script
    from agent.tests.fake_gemini import FakeGemini

    project = tmp_path / "project"
    for name in ("agent", "prompts", "tools", "approval"):
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, project / name, ignore=shutil.ignore_patterns("__pycache__"))
    (project / "traces").mkdir()
    steps = [script.OBSERVE, [script.DETECT, script.HYPOTHESES], script.INVESTIGATE, [script.submit()]]
    if hasattr(script, "RECOMMEND"):    # Level 2 agent
        steps.append(script.RECOMMEND)
    with FakeGemini(steps) as api:
        done, events = watch(
            tmp_path, "agent.run", "--alert", str(script.ALERT), "--stub", cwd=project,
            LLM_PROVIDER="gemini", LLM_MODEL="fake-model", GEMINI_API_KEY="test",
            GOOGLE_GEMINI_BASE_URL=api.url, NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
    assert done.returncode == 0, done.stderr
    allowed = tuple(os.path.realpath(project / name) for name in ("traces", "approvals"))
    outside = [event for event in events
               if event[0] == "command" or not (event[1] + os.sep).startswith(
                   tuple(folder + os.sep for folder in allowed))]
    assert outside == []
    assert any(kind == "write" and path.startswith(allowed[0]) for kind, path in events)
