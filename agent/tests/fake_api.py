"""A local stand-in for the Anthropic API that replays a script.

It enforces the documented rules that would cause a real 400 error, so tests
catch a badly built request without an API key or cost.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def check_schema(schema: dict) -> None:
    banned = {"minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems", "oneOf", "nullable"}
    assert not banned & set(schema), f"unsupported schema keyword: {banned & set(schema)}"
    if schema.get("type") == "object":
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])
        for child in schema["properties"].values():
            check_schema(child)
    if schema.get("type") == "array":
        check_schema(schema["items"])
    for child in schema.get("anyOf", []):
        assert "type" not in schema
        check_schema(child)


def check_request(body: dict, previous: dict | None) -> None:
    assert not {"temperature", "top_p", "top_k"} & set(body), "sampling parameters are rejected"
    assert body.get("tool_choice", {"type": "auto"})["type"] in ("auto", "none"), "forced tool use"
    assert body.get("thinking", {"type": "adaptive"})["type"] == "adaptive"
    assert body["messages"][-1]["role"] == "user", "prefill is rejected"
    for tool in body.get("tools", []):
        assert tool["strict"] is True
        check_schema(tool["input_schema"])
    if previous:
        assert body["system"] == previous["system"] and body["tools"] == previous["tools"]
        assert body["messages"][:len(previous["messages"])] == previous["messages"], "history edited"
    for i, message in enumerate(body["messages"]):
        assert message["role"] == ("user" if i % 2 == 0 else "assistant")
        if message["role"] == "assistant":
            asked = [b["id"] for b in message["content"] if b["type"] == "tool_use"]
            reply = body["messages"][i + 1]["content"]
            blocks = reply if isinstance(reply, list) else []
            answered = [b["tool_use_id"] for b in blocks[:len(asked)] if b["type"] == "tool_result"]
            assert asked == answered, "every tool_use needs a tool_result, first in the next message"


class FakeAPI:
    """script: a list of steps. A step is a list of (tool, args), a stop_reason
    string, or an int HTTP error status. The last step repeats."""

    check = staticmethod(check_request)

    def __init__(self, script: list):
        self.script, self.requests, self.violations = script, [], []
        self._ids = 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                status, payload = outer.respond(body)
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    def respond(self, body: dict) -> tuple[int, dict]:
        try:
            self.check(body, self.requests[-1] if self.requests else None)
        except AssertionError as exc:
            self.violations.append(str(exc))
            return self.error(400, str(exc))
        self.requests.append(body)
        step = self.script[min(len(self.requests), len(self.script)) - 1]
        if isinstance(step, int):
            return self.error(step, "scripted error")
        return 200, self.reply(step)

    def reply(self, step) -> dict:
        content = [{"type": "thinking", "thinking": "", "signature": f"sig{len(self.requests)}"}]
        reason = step if isinstance(step, str) else "tool_use"
        if isinstance(step, str):
            content.append({"type": "text", "text": "..."})
        else:
            for name, args in step:
                self._ids += 1
                content.append({"type": "tool_use", "id": f"toolu_{self._ids}", "name": name, "input": args})
        return {"id": "msg_1", "type": "message", "role": "assistant", "model": "fake-model-1",
                "content": content, "stop_reason": reason, "stop_sequence": None,
                "usage": {"input_tokens": 100, "output_tokens": 20,
                          "cache_read_input_tokens": 50, "cache_creation_input_tokens": 10}}

    @staticmethod
    def error(status: int, message: str) -> tuple[int, dict]:
        return status, {"type": "error", "error": {"type": "invalid_request_error", "message": message}}
