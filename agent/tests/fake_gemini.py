"""A local stand-in for the Gemini API. Same scripts as FakeAPI."""
from __future__ import annotations

from .fake_api import FakeAPI


def check_gemini(body: dict, previous: dict | None) -> None:
    contents = body["contents"]
    if previous:
        assert body["systemInstruction"] == previous["systemInstruction"]
        assert body["tools"] == previous["tools"]
        assert contents[:len(previous["contents"])] == previous["contents"], "history edited"
    assert contents[-1]["role"] == "user"
    for i, content in enumerate(contents):
        assert content["role"] == ("user" if i % 2 == 0 else "model")
        calls = [p for p in content["parts"] if "functionCall" in p]
        if calls:
            assert calls[0].get("thoughtSignature"), "missing thought_signature"
            answers = [p["functionResponse"] for p in contents[i + 1]["parts"]]
            assert [(a["id"], a["name"]) for a in answers] == [
                (c["functionCall"]["id"], c["functionCall"]["name"]) for c in calls]


class FakeGemini(FakeAPI):
    check = staticmethod(check_gemini)
    finish = {"max_tokens": "MAX_TOKENS", "refusal": "SAFETY", "end_turn": "STOP",
              "schema_enforcement_failed": "MALFORMED_FUNCTION_CALL"}

    def reply(self, step) -> dict:
        parts = []
        if isinstance(step, str):
            parts.append({"text": "...", "thoughtSignature": "c2ln"})
        else:
            for name, args in step:
                self._ids += 1
                part = {"functionCall": {"id": f"g{self._ids}", "name": name, "args": args}}
                if not parts:
                    part["thoughtSignature"] = "c2ln"  # only the first parallel call has one
                parts.append(part)
        return {"candidates": [{"content": {"role": "model", "parts": parts}, "index": 0,
                                "finishReason": self.finish[step] if isinstance(step, str) else "STOP"}],
                "modelVersion": "fake-model-1",
                "usageMetadata": {"promptTokenCount": 160, "cachedContentTokenCount": 50,
                                  "candidatesTokenCount": 15, "thoughtsTokenCount": 5}}

    @staticmethod
    def error(status: int, message: str) -> tuple[int, dict]:
        return status, {"error": {"code": status, "message": message, "status": "FAILED"}}
