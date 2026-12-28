"""Gemini API client with the same interface as AnthropicLLM.

The loop keeps one neutral message format. This file translates it to Gemini's
format and back. Gemini requires its earlier replies, including hidden thought
signatures, to be sent back exactly, so each reply carries its original object.
"""
from __future__ import annotations

import time
from typing import Any

import httpx2
from google import genai
from google.genai import errors, types

from .llm import MAX_OUTPUT_TOKENS, MAX_RETRIES, RATE_LIMIT_HELP, LLMError

_BROKEN_OUTPUT = {"MALFORMED_FUNCTION_CALL", "UNEXPECTED_TOOL_CALL", "MALFORMED_RESPONSE", "OTHER"}


class Reply(list):
    """Neutral content blocks, plus the untouched Gemini reply they came from."""

    def __init__(self, blocks: list[dict[str, Any]], original: types.Content | None):
        super().__init__(blocks)
        self.original = original


class GeminiLLM:
    provider = "gemini"
    sdk_version = f"google-genai {genai.__version__}"

    def __init__(self, api_key: str, model: str, effort: str | None = None):
        self.model = model
        self.effort = effort
        self._counter = 0
        self._calls: dict[str, types.FunctionCall] = {}
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(
            timeout=300_000,
            # Free keys have low per-minute limits, so wait and retry patiently.
            retry_options=types.HttpRetryOptions(
                attempts=MAX_RETRIES + 1, initial_delay=10, max_delay=60, exp_base=2,
                http_status_codes=[408, 429, 500, 502, 503, 504])))

    def complete(self, system: str, tools: list[dict[str, Any]],
                 messages: list[dict[str, Any]]) -> dict[str, Any]:
        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            tools=[types.Tool(function_declarations=[types.FunctionDeclaration(
                name=t["name"], description=t["description"],
                parameters_json_schema=t["input_schema"]) for t in tools])] if tools else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=(types.ThinkingConfig(thinking_level=self.effort.upper())
                             if self.effort else None),
        )
        started = time.monotonic()
        try:
            response = self._client.models.generate_content(
                model=self.model, config=config, contents=[self._to_gemini(m) for m in messages])
        except errors.APIError as exc:
            if exc.code == 429:
                raise LLMError(RATE_LIMIT_HELP) from exc
            raise LLMError(f"Gemini API error {exc.code}: {exc.message}") from exc
        except httpx2.HTTPError as exc:
            raise LLMError(f"Gemini API connection error: {type(exc).__name__}") from exc

        candidate = response.candidates[0] if response.candidates else None
        content = candidate.content if candidate else None
        blocks = self._blocks(content)
        finish = candidate.finish_reason.value if candidate and candidate.finish_reason else "BLOCKED"
        usage = response.usage_metadata or types.GenerateContentResponseUsageMetadata()
        cached = usage.cached_content_token_count or 0
        return {
            "model": response.model_version or self.model,
            "stop_reason": self._stop_reason(finish, blocks),
            "content": Reply(blocks, content),
            "usage": {
                "input_tokens": (usage.prompt_token_count or 0) - cached,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": cached,
                # Thinking is billed as output.
                "output_tokens": (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0),
            },
            "seconds": round(time.monotonic() - started, 2),
        }

    @staticmethod
    def _stop_reason(finish: str, blocks: list[dict[str, Any]]) -> str:
        if finish == "STOP":
            return "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
        if finish == "MAX_TOKENS":
            return "max_tokens"
        return "malformed_output" if finish in _BROKEN_OUTPUT else "refusal"

    def _blocks(self, content: types.Content | None) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        for part in (content.parts if content and content.parts else []):
            if part.function_call:
                self._counter += 1
                call_id = f"call_{self._counter}"
                self._calls[call_id] = part.function_call
                blocks.append({"type": "tool_use", "id": call_id, "name": part.function_call.name,
                               "input": part.function_call.args or {}})
            elif part.text and not part.thought:
                blocks.append({"type": "text", "text": part.text})
        return blocks

    def _to_gemini(self, message: dict[str, Any]) -> types.Content:
        content = message["content"]
        if isinstance(content, Reply):
            return content.original
        if isinstance(content, str):
            return types.Content(role="user", parts=[types.Part(text=content)])
        # Tool results. The status line goes inside the last one, because a
        # separate text part would look like a new user turn to Gemini.
        results = [b for b in content if b["type"] == "tool_result"]
        status = " ".join(b["text"] for b in content if b["type"] == "text")
        parts = []
        for block in results:
            call = self._calls[block["tool_use_id"]]
            text = block["content"]
            if block is results[-1] and status:
                text += "\n\n" + status
            payload = {"error" if block.get("is_error") else "result": text}
            parts.append(types.Part(function_response=types.FunctionResponse(
                id=call.id, name=call.name, response=payload)))
        return types.Content(role="user", parts=parts)
