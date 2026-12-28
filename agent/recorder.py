"""Writes trace.json and usage.json. Saved after every step, so a crash loses nothing."""
from __future__ import annotations

import hashlib
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .contract import dumps, to_iso
from .llm import MAX_OUTPUT_TOKENS, NOT_SET

OUTPUT_FILES = ["trace.json", "usage.json", "diagnosis.json", "recommendation.json", "changes.json", "verification.json", "report.md"]


class Recorder:
    def __init__(self, folder: Path, incident_id: str, alert: dict[str, Any], provider: str, model: str,
                 effort: str | None, sdk_version: str, tools_module: str, prompts: dict[str, str],
                 rerun: dict[str, Any] | None = None):
        folder.mkdir(parents=True, exist_ok=True)
        for name in OUTPUT_FILES:  # never mix files from two runs
            (folder / name).unlink(missing_ok=True)
        self.folder = folder
        self._t0 = time.monotonic()
        self._tokens: Counter = Counter()
        self._calls: Counter = Counter()
        self._llm_calls = 0
        self._versions: set[str] = set()
        self._finished: dict[str, Any] = {}
        digest = hashlib.sha256("\0".join(prompts.values()).encode("utf-8")).hexdigest()
        self.meta = {
            "incident_id": incident_id, "started_at": to_iso(datetime.now(timezone.utc)),
            "provider": provider, "model": model, "temperature": NOT_SET, "seed": NOT_SET, "effort": effort or "model default", "tools_module": tools_module,
            "max_output_tokens": MAX_OUTPUT_TOKENS, "sdk_version": sdk_version,
            "prompt_version": digest[:12],
            "prompt_versions": {name: hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
                                for name, text in prompts.items()},
        }
        if rerun:
            self.meta["rerun"] = rerun
        self.trace: dict[str, Any] = {**self.meta, "alert": alert, "prompts": prompts, "events": []}
        self.save()

    def event(self, kind: str, phase: str, **data: Any) -> None:
        self.trace["events"].append({
            "seq": len(self.trace["events"]) + 1,
            "at_seconds": round(time.monotonic() - self._t0, 2),
            "phase": phase, "type": kind, **data})
        self.save()

    def llm_call(self, phase: str, new_messages: list[Any], response: dict[str, Any]) -> None:
        self._llm_calls += 1
        self._tokens.update(response["usage"])
        self._versions.add(response["model"])
        # Thinking blocks hold an opaque signature, so record only that they were present.
        content = [{"type": block["type"]} if "thinking" in block["type"] else block
                   for block in response["content"]]
        self.event("llm_call", phase, model=response["model"], request_new_messages=new_messages,
                   response=content, stop_reason=response["stop_reason"],
                   usage=response["usage"], seconds=response["seconds"])

    def tool_call(self, phase: str, record: dict[str, Any], seconds: float) -> None:
        self._calls[record["tool"]] += 1
        self.event("tool_call", phase, seconds=round(seconds, 2), **record)

    def finish(self, stop_reason: str, status: str) -> None:
        self._finished = {"finished_because": stop_reason, "verification_status": status}
        self.save()

    def usage(self) -> dict[str, Any]:
        t = self._tokens
        return {
            "incident_id": self.meta["incident_id"],
            "started_at": self.meta["started_at"],
            "provider": self.meta["provider"],
            "model": self.meta["model"],
            "model_version": ", ".join(sorted(self._versions)) or None,
            **{key: self.meta[key] for key in ("temperature", "seed", "effort", "max_output_tokens",
                                               "prompt_version", "prompt_versions")},
            "sdk_version": self.meta["sdk_version"],
            "tools_module": self.meta["tools_module"],
            "input_tokens": t["input_tokens"] + t["cache_creation_input_tokens"]
            + t["cache_read_input_tokens"],
            "input_tokens_detail": {"uncached": t["input_tokens"],
                                    "cache_write": t["cache_creation_input_tokens"],
                                    "cache_read": t["cache_read_input_tokens"]},
            "output_tokens": t["output_tokens"],
            "llm_calls": self._llm_calls,
            "tool_calls": sum(self._calls.values()),
            "tool_calls_by_name": dict(sorted(self._calls.items())),
            "time_taken_seconds": round(time.monotonic() - self._t0, 2),
            **({"rerun": self.meta["rerun"]} if "rerun" in self.meta else {}),
            **self._finished,
        }

    def write(self, name: str, text: str) -> None:
        # Write then rename, so a crash cannot leave a half-written file.
        temporary = self.folder / (name + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(self.folder / name)

    def save(self) -> None:
        self.write("trace.json", dumps(self.trace, indent=2))
        self.write("usage.json", dumps(self.usage(), indent=2))
