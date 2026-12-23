"""Runs the read-only data tools and keeps the evidence store.

Works with any module that has run_sql, read_logs, get_metric and
get_deploy_history. Each may return either the raw result or the contract
envelope {evidence_id, tool, args, result}; both are handled.
"""
from __future__ import annotations

import importlib
import re
from typing import Any

from .contract import DATA_TOOLS, dumps

MAX_RESULT_CHARS = 16_000
_ENVELOPE = {"evidence_id", "tool", "args", "result"}


class ToolboxError(RuntimeError):
    """The tools module is missing or incomplete."""


def redact_error(text: str) -> str:
    """Exceptions bypass the tools' masking, so hide credentials here."""
    text = re.sub(r"(://[^:/\s]+:)[^@\s]+@", r"\1***@", text)
    return re.sub(r"(?i)\b(password|passwd|pwd|secret|token|api_key)\b(\s*[=:]\s*)\S+",
                  r"\1\2***", text)[:1000]


def shorten(result: Any, limit: int = MAX_RESULT_CHARS) -> tuple[Any, str | None]:
    """Fit a result in the limit, keeping the start and end. Returns (result, note)."""
    text = dumps(result)
    if len(text) <= limit:
        return result, None
    if isinstance(result, list) and len(result) > 1:
        keep = len(result)
        while keep > 2:
            keep = max(2, int(keep * min(0.9, limit / len(text))))
            shown = result[: (keep + 1) // 2] + result[len(result) - keep // 2:]
            text = dumps(shown)
            if len(text) <= limit:
                return shown, (f"Shortened: showing the first {(keep + 1) // 2} and last "
                               f"{keep // 2} of {len(result)} items. Items in between are hidden. "
                               "Narrow the range or aggregate to see them.")
    return dumps(result)[:limit], f"Shortened: only the first {limit} characters are shown."


class Toolbox:
    def __init__(self, module_name: str):
        self.module_name = module_name
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            raise ToolboxError(f"Cannot import tools module '{module_name}': {exc}") from exc
        missing = [n for n in DATA_TOOLS if not callable(getattr(module, n, None))]
        if missing:
            raise ToolboxError(f"Tools module '{module_name}' lacks: {', '.join(missing)}")
        self._functions = {n: getattr(module, n) for n in DATA_TOOLS}
        self.evidence: dict[str, dict[str, Any]] = {}

    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Run a tool. Errors and empty results are evidence records too."""
        proposed_id, note = None, None
        try:
            result = self._functions[name](**args)
            if isinstance(result, dict) and _ENVELOPE <= set(result):
                proposed_id, result = result["evidence_id"], result["result"]
            failed = isinstance(result, dict) and bool(result.get("error"))
            status = "error" if failed else "ok" if result not in (None, [], {}, "") else "empty"
            result, note = shorten(result)
        except Exception as exc:  # a broken tool must not end the investigation
            result = {"error": redact_error(f"{type(exc).__name__}: {exc}")}
            status = "error"
        record = {"evidence_id": self._claim_id(proposed_id), "tool": name, "args": args,
                  "status": status, "result": result}
        if note:
            record["note"] = note
        self.evidence[record["evidence_id"]] = record
        return record

    def _claim_id(self, proposed: Any) -> str:
        if (isinstance(proposed, str) and re.fullmatch(r"E\d+", proposed)
                and proposed not in self.evidence):
            return proposed
        used = [int(e[1:]) for e in self.evidence]
        return f"E{max(used, default=0) + 1}"
