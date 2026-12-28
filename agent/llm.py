"""Model clients: one request in, one plain-dict response out.

create_llm() picks Gemini or Claude from .env. The Gemini client is in llm_gemini.py.

Current Claude models reject temperature, forced tool_choice, and edits to
earlier turns, and always think. So this client sends none of those options and
the loop only ever appends to the message list.
"""
from __future__ import annotations

import os
import time
from typing import Any

import anthropic

MAX_OUTPUT_TOKENS = 20_000  # includes thinking; above ~21k the SDK requires streaming
MAX_RETRIES = 3             # after a rate limit or temporary server error
# Never sent, so the provider's defaults apply. Current Claude models reject them, and leaving
# them out keeps both providers alike. Runs can therefore differ slightly.
NOT_SET = "not set (provider default)"
RATE_LIMIT_HELP = ("Rate limit reached (HTTP 429), still failing after 3 retries. Wait a few minutes. "
                   "If it keeps failing, the key's daily limit is used up.")


class LLMError(RuntimeError):
    """The model could not be reached or rejected the request."""


class AnthropicLLM:
    provider = "anthropic_api"
    sdk_version = f"anthropic {anthropic.__version__}"

    def __init__(self, model: str, effort: str | None = None):
        self.model = model
        self.effort = effort
        # The SDK retries connection errors, 408, 409, 429 and 5xx with backoff.
        self._client = anthropic.Anthropic(max_retries=MAX_RETRIES, timeout=300)

    def complete(self, system: str, tools: list[dict[str, Any]],
                 messages: list[dict[str, Any]]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self.model, "max_tokens": MAX_OUTPUT_TOKENS, "system": system,
            "messages": messages,
            "cache_control": {"type": "ephemeral"},  # reuse the growing prefix cheaply
        }
        if tools:
            params["tools"] = tools
        if self.effort:
            params["output_config"] = {"effort": self.effort}
        started = time.monotonic()
        try:
            response = self._client.messages.create(**params)
        except anthropic.RateLimitError as exc:
            raise LLMError(RATE_LIMIT_HELP) from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIError as exc:
            raise LLMError(f"Anthropic API error: {type(exc).__name__}: {exc}") from exc
        usage = response.usage
        return {
            "model": response.model,
            "stop_reason": response.stop_reason,
            # Unmodified blocks: thinking blocks must be sent back exactly as received.
            "content": [block.to_dict() for block in response.content],
            "usage": {
                "input_tokens": usage.input_tokens or 0,
                "cache_creation_input_tokens": usage.cache_creation_input_tokens or 0,
                "cache_read_input_tokens": usage.cache_read_input_tokens or 0,
                "output_tokens": usage.output_tokens or 0,
            },
            "seconds": round(time.monotonic() - started, 2),
        }


def create_llm() -> Any:
    """Build the client chosen by LLM_PROVIDER and LLM_MODEL in .env."""
    def setting(name: str) -> str:
        return os.getenv(name, "").strip()

    provider = setting("LLM_PROVIDER").lower() or "gemini"
    key_names = {"gemini": "GEMINI_API_KEY", "anthropic_api": "ANTHROPIC_API_KEY"}
    if provider not in key_names:
        raise LLMError("LLM_PROVIDER in .env must be gemini or anthropic_api.")
    missing = [n for n in (key_names[provider], "LLM_MODEL") if not setting(n)]
    if missing:
        raise LLMError(f"Set {' and '.join(missing)} in .env (copy the names from .env.example).")
    effort = setting("AGENT_EFFORT").lower() or None
    if effort not in (None, "low", "medium", "high"):
        raise LLMError("AGENT_EFFORT in .env must be low, medium, high or empty.")
    if provider == "gemini":
        from .llm_gemini import GeminiLLM
        return GeminiLLM(setting("GEMINI_API_KEY"), setting("LLM_MODEL"), effort)
    return AnthropicLLM(setting("LLM_MODEL"), effort)


def ask(system_prompt: str, user_prompt: str) -> str:
    """One question, one text answer, from whichever provider .env selects.

    For simple uses elsewhere in the project. The investigation loop needs tool
    calling, so it uses complete() on the same clients instead.
    """
    response = create_llm().complete(system_prompt, [], [{"role": "user", "content": user_prompt}])
    text = "".join(b["text"] for b in response["content"] if b["type"] == "text").strip()
    if not text:
        raise LLMError(f"The model gave no answer (stopped with '{response['stop_reason']}').")
    return text
