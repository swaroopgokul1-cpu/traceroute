import json

from tools.config import MAX_ROWS, deploys_path
from tools.errors import PlatformUnavailable, ToolError
from tools.masking import mask
from tools.timeutil import parse_ts, parse_window


def get_deploy_history(start_ts, end_ts):
    """Deploys with start_ts <= ts <= end_ts, oldest first."""
    start, end = parse_window(start_ts, end_ts)
    try:
        entries = json.loads(deploys_path().read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            raise ValueError("expected a list")
    except OSError as exc:
        raise PlatformUnavailable(f"Cannot read deploys.json: {exc.strerror}") from exc
    except ValueError as exc:
        raise PlatformUnavailable(f"deploys.json is not valid: {exc}") from exc

    found, unreadable = [], 0
    for entry in entries:
        try:
            ts = parse_ts(entry["ts"])
        except (KeyError, TypeError, ToolError):
            unreadable += 1
            continue
        if start <= ts <= end:
            found.append((ts, entry))
    found.sort(key=lambda pair: pair[0])
    result = [entry for _, entry in found[:MAX_ROWS]]
    if len(found) > MAX_ROWS:
        result.append({"_notice": f"{len(found)} deploys matched; only the oldest {MAX_ROWS} are shown."})
    if unreadable:
        result.append({"_notice": f"{unreadable} deploy entries have no valid timestamp and were skipped."})
    return mask(result)
