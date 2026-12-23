"""Timestamps: everything is UTC, written as ISO 8601 with Z."""
from datetime import datetime, timezone

from tools.errors import ToolError


def parse_ts(value, name="timestamp"):
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            raise ToolError(
                f"{name} must be ISO 8601, e.g. 2026-12-23T04:00:00Z (got {value!r})"
            ) from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def parse_window(start_ts, end_ts):
    start, end = parse_ts(start_ts, "start_ts"), parse_ts(end_ts, "end_ts")
    if end <= start:
        raise ToolError("end_ts must be later than start_ts")
    return start, end


def to_iso(value):
    return parse_ts(value).isoformat().replace("+00:00", "Z")
