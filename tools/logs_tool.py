import json
from collections import Counter

from tools.config import MAX_ROWS, SERVICES, logs_dir
from tools.errors import PlatformUnavailable, ToolError
from tools.masking import mask
from tools.timeutil import parse_ts, parse_window

_ALIASES = {"WARNING": "WARN"}


def _level(value):
    value = str(value or "").strip().upper()
    return _ALIASES.get(value, value)


def read_logs(service, start_ts, end_ts, level=None):
    """Log lines of one service with start_ts <= ts <= end_ts, oldest first.

    level matches exactly: "ERROR" does not include WARN.
    """
    if service not in SERVICES:        # also stops paths such as ../../.env
        raise ToolError(f"Unknown service {service!r}. Use one of: {', '.join(SERVICES)}")
    start, end = parse_window(start_ts, end_ts)
    wanted = _level(level)
    found, unreadable, hidden = [], 0, Counter()
    try:
        with open(logs_dir() / f"{service}.log", encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                if not raw.strip():
                    continue
                try:
                    line = json.loads(raw)
                    ts = parse_ts(line["ts"])
                except (ValueError, KeyError, TypeError, ToolError):
                    unreadable += 1
                    continue
                if start <= ts <= end:
                    level_here = _level(line.get("level"))
                    if not wanted or level_here == wanted:
                        found.append((ts, line))
                    elif level_here in ("WARN", "ERROR"):
                        hidden[level_here] += 1
    except OSError as exc:
        raise PlatformUnavailable(
            f"Cannot read {service}.log: {exc.strerror or type(exc).__name__}") from exc

    found.sort(key=lambda pair: pair[0])
    lines = [line for _, line in found[:MAX_ROWS]]
    if len(found) > MAX_ROWS:
        levels = dict(Counter(_level(line.get("level")) or "NONE" for _, line in found))
        lines.append({"_notice": f"{len(found)} lines matched; only the oldest {MAX_ROWS} are shown. "
                                 f"All matches by level: {levels}. Filter by level or narrow the time."})
    if hidden:
        # Without this, filtering to INFO or ERROR would make warnings look absent.
        lines.append({"_notice": f"Hidden by the level filter in this range: {dict(hidden)}. "
                                 "Read without a level to see them."})
    if unreadable:
        lines.append({"_notice": f"{unreadable} line(s) in this file are not valid log JSON "
                                 "and were skipped."})
    return mask(lines)
