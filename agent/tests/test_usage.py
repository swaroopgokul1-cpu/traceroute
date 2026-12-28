"""usage.json declares everything the rules ask for, and it is true."""
import json

import pytest

from agent.contract import load_prompt

from .fake_api import FakeAPI
from .fake_gemini import FakeGemini
from .test_agent import run_cli
from .test_handover import RUN


@pytest.mark.parametrize("fake, provider", [(FakeAPI, "anthropic_api"), (FakeGemini, "gemini")])
def test_usage_declares_model_settings_prompts_tokens_and_calls(tmp_path, fake, provider):
    with fake(RUN) as api:
        _, files = run_cli(api, tmp_path)
    usage = json.loads(files["usage.json"])
    assert (usage["provider"], usage["model"], usage["model_version"]) == (provider, "fake-model", "fake-model-1")
    assert usage["temperature"] == usage["seed"] == "not set (provider default)"
    assert set(usage["prompt_versions"]) == {"system.md", "kickoff.md", "recommend.md", "rerun.md"}
    assert all(len(v) == 12 for v in [usage["prompt_version"], *usage["prompt_versions"].values()])
    assert usage["input_tokens"] == 5 * 160 and usage["output_tokens"] == 5 * 20
    assert usage["llm_calls"] == 5 and usage["tool_calls"] == sum(usage["tool_calls_by_name"].values()) == 6
    assert usage["time_taken_seconds"] >= 0 and usage["started_at"].endswith("Z")
    # "not set" must be the truth: check what was really sent.
    for request in api.requests:
        sent = json.dumps({**request, **request.get("generationConfig", {})}.keys().__str__())
        assert "temperature" not in sent and "seed" not in sent
    # The trace holds the exact prompts, so a version can always be looked up.
    assert json.loads(files["trace.json"])["prompts"]["recommend.md"] == load_prompt("recommend.md")
