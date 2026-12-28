"""The agent's last act: hand the plan to a human, then stop.

The agent can only create a package that waits for a decision. It has no code to
approve one, and none to carry out what is suggested.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


class HandoverError(RuntimeError):
    """The package could not be created. The files in traces/ are still there."""


def hand_over(incident_id: str, diagnosis: dict[str, Any], recommendation: dict[str, Any],
              trace_path: Path, usage: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Create the approval package. Returns (package, True if the stub was used)."""
    try:
        from approval import package as builder
        is_stub = False
    except ModuleNotFoundError as exc:
        if exc.name not in ("approval", "approval.package"):
            raise HandoverError(f"approval/ needs a missing library: {exc.name}") from exc
        from . import approval_stub as builder      # approval/ is not merged yet
        is_stub = True
    try:
        package = builder.create(incident_id, diagnosis, recommendation, trace_path, usage)
    except Exception as exc:
        raise HandoverError(f"{type(exc).__name__}: {exc}") from exc
    if package.get("status") != "pending":
        raise HandoverError(f"a new package must be pending, but it is {package.get('status')!r}")
    return package, is_stub
