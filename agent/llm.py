"""Thin Anthropic API client: one request in, one plain-dict response out.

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


class LLMError(RuntimeError):
    """The model could not be reached or rejected the request."""


class AnthropicLLM:
    def __init__(self, model: str, effort: str | None = None):
        self.model = model
        self.effort = effort
        # The SDK retries connection errors, 408, 409, 429 and 5xx with backoff.
        self._client = anthropic.Anthropic(max_retries=4, timeout=300)

    @classmethod
    def from_env(cls) -> "AnthropicLLM":
        missing = [n for n in ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL")
                   if not os.getenv(n, "").strip()]
        if missing:
            raise LLMError(f"Set {' and '.join(missing)} in .env (see agent/env.example).")
        return cls(os.environ["ANTHROPIC_MODEL"].strip(),
                   os.getenv("AGENT_EFFORT", "").strip() or None)

    def complete(self, system: str, tools: list[dict[str, Any]],
                 messages: list[dict[str, Any]]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self.model, "max_tokens": MAX_OUTPUT_TOKENS, "system": system,
            "tools": tools, "messages": messages,
            "cache_control": {"type": "ephemeral"},  # reuse the growing prefix cheaply
        }
        if self.effort:
            params["output_config"] = {"effort": self.effort}
        started = time.monotonic()
        try:
            response = self._client.messages.create(**params)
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
