"""The run ends with a pending approval package, and then stops."""
import json
import re
import shutil

import pytest

from .fake_gemini import FakeGemini
from .test_agent import DETECT, HYPOTHESES, INVESTIGATE, OBSERVE, PLAN, RECOMMEND, ROOT, run_cli, submit

RUN = [OBSERVE, [DETECT, HYPOTHESES], INVESTIGATE, [submit()], RECOMMEND]
FIELDS = ["package_id", "incident_id", "created_ts", "status", "diagnosis", "recommendation",
          "evidence", "trace_path", "usage", "history", "version"]


@pytest.fixture
def project(tmp_path):
    """A copy of the project without approval/, so real packages are never touched."""
    repo = tmp_path / "repo"
    for name in ("agent", "prompts"):
        shutil.copytree(ROOT / name, repo / name)
    (repo / "traces").mkdir()
    return repo


def go(project, script=RUN):
    with FakeGemini(script) as api:
        done, _ = run_cli(api, project / "traces", root=project, package=True)
    path = project / "approvals" / "INC-STUB-001" / "package.json"
    return done, json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def test_a_run_ends_with_a_pending_package_and_stops(project):
    done, package = go(project)
    assert done.returncode == 0, done.stderr
    assert list(package) == FIELDS
    assert (package["status"], package["version"], package["history"]) == ("pending", 1, [])
    assert package["recommendation"]["summary"] == PLAN["summary"]
    assert package["trace_path"] == "traces/INC-STUB-001"
    assert [e["evidence_id"] for e in package["evidence"]] == ["E2", "E3", "E4"]
    assert done.stdout.strip().splitlines()[-1].startswith("STOPPED. A human must now approve")


def test_saved_files_match_the_package(project):
    _, package = go(project)
    folder = project / "traces" / "INC-STUB-001"
    saved = json.loads((folder / "usage.json").read_text(encoding="utf-8"))
    for key in ("model", "tool_calls", "llm_calls", "input_tokens", "output_tokens", "finished_because"):
        assert saved[key] == package["usage"][key]


def test_a_second_run_makes_version_2(project):
    go(project)
    assert go(project)[1]["package_id"] == "INC-STUB-001-v2"


def test_a_failed_run_does_not_replace_a_good_package(project):
    go(project)
    done, package = go(project, [OBSERVE, 401])
    assert done.returncode == 3 and "No approval package was created" in done.stderr
    assert package["version"] == 1


def test_the_real_builder_is_used_once_it_is_merged(project):
    (project / "approval").mkdir()
    (project / "approval" / "__init__.py").write_text("")
    builder = "def create(incident_id, diagnosis, recommendation, trace_path, usage):\n    return {}\n"
    (project / "approval" / "package.py").write_text(
        builder.format('{"package_id": "REAL-v1", "status": "pending"}'))
    assert "REAL-v1, status pending\n" in go(project)[0].stdout
    (project / "approval" / "package.py").write_text(
        builder.format('{"package_id": "REAL-v1", "status": "approved"}'))
    assert go(project)[0].returncode == 4       # the agent never accepts an approved package


def test_the_agent_has_no_way_to_apply_or_approve_anything():
    """approval/tests/test_gate.py also checks that agent/ never reaches the decision code."""
    for path in (ROOT / "agent").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for word in ("subprocess", "os.system", "exec(", "eval("):
            assert word not in text, f"{path.name} contains {word}"
        assert not re.search(r"""["']approved["']""", text), path.name
