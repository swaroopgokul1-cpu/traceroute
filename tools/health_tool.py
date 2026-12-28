"""get_service_health: a quick health summary of one service. Read-only.

Each service leaves different traces, so each has its own way to measure:

etl          etl_runs table, plus ERROR lines in its log (a run that could not start)
ingestion    scan_events table, plus ERROR lines in its log
carrier_api  the once-a-minute summary lines in its log
generator    its log for errors, scan_events for the last scan sent
db           only the last time anything was saved, because it has no log of its own

A value is None when there is nothing to measure. None never means "healthy".
"""
import json
import re

from tools.config import SERVICES, logs_dir
from tools.db import fetch
from tools.errors import PlatformUnavailable, ToolError
from tools.timeutil import parse_ts, parse_window, to_iso

HEALTH_SERVICES = (*SERVICES, "db")

# "Answered 12 requests in the last minute, 3 refused, average 84 ms"
_SUMMARY = re.compile(r"Answered (\d+) requests.*?(\d+) refused.*?average (\d+(?:\.\d+)?) ms")


def _log_lines(service, end):
    """Every readable log line up to end, as (time, level, message)."""
    lines = []
    try:
        with open(logs_dir() / f"{service}.log", encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                try:
                    line = json.loads(raw)
                    ts = parse_ts(line["ts"])
                except (ValueError, KeyError, TypeError, ToolError):
                    continue            # read_logs reports unreadable lines
                if ts <= end:
                    lines.append((ts, str(line.get("level", "")).upper(), str(line.get("message", ""))))
    except OSError as exc:
        raise PlatformUnavailable(
            f"Cannot read {service}.log: {exc.strerror or type(exc).__name__}") from exc
    return lines


def _count_errors(service, start, end):
    return sum(ts >= start and level == "ERROR" for ts, level, _ in _log_lines(service, end))


def _health(errors, total, last_success, latency_ms):
    return {"error_rate": round(errors / total, 4) if total else None,
            "last_success_ts": to_iso(last_success) if last_success else None,
            "latency_ms": None if latency_ms is None else round(float(latency_ms), 1)}


def _etl(start, end):
    row = fetch(
        """
        SELECT count(*) FILTER (WHERE status = 'success' AND started_ts >= %(start)s) AS good,
               count(*) FILTER (WHERE status = 'failed' AND started_ts >= %(start)s) AS failed,
               max(finished_ts) FILTER (WHERE status = 'success' AND finished_ts <= %(end)s) AS last_success,
               avg(extract(epoch FROM finished_ts - started_ts) * 1000)
                 FILTER (WHERE started_ts >= %(start)s) AS latency_ms
        FROM etl_runs WHERE started_ts <= %(end)s
        """, {"start": start, "end": end})[0]
    # A failed run is in the table and the log. A run that could not even start
    # (such as a refused login) is only in the log, so use the larger number.
    errors = max(row["failed"], _count_errors("etl", start, end))
    return _health(errors, row["good"] + errors, row["last_success"], row["latency_ms"])


def _ingestion(start, end):
    row = fetch(
        """
        SELECT count(*) FILTER (WHERE ingested_ts >= %(start)s) AS total,
               count(*) FILTER (WHERE ingested_ts >= %(start)s AND event_type = 'quarantined') AS bad,
               max(ingested_ts) FILTER (WHERE event_type <> 'quarantined') AS last_success,
               percentile_cont(0.95) WITHIN GROUP (ORDER BY extract(epoch FROM ingested_ts - event_ts) * 1000)
                 FILTER (WHERE ingested_ts >= %(start)s) AS latency_ms
        FROM scan_events WHERE ingested_ts <= %(end)s
        """, {"start": start, "end": end})[0]
    errors = _count_errors("ingestion", start, end)
    return _health(row["bad"] + errors, row["total"] + errors, row["last_success"], row["latency_ms"])


def _carrier_api(start, end):
    answered = refused = spent = errors = 0
    last_success = None
    for ts, level, message in sorted(_log_lines("carrier_api", end)):
        summary = _SUMMARY.search(message)
        if summary:
            good, bad, average = int(summary[1]), int(summary[2]), float(summary[3])
            if good:
                last_success = ts
            if ts >= start:
                answered, refused, spent = answered + good, refused + bad, spent + good * average
        elif level == "ERROR" and ts >= start:
            errors += 1
    failed = refused + errors
    return _health(failed, answered + failed, last_success, spent / answered if answered else None)


def _generator(start, end):
    levels = [level for ts, level, _ in _log_lines("generator", end) if ts >= start]
    last = fetch("SELECT max(event_ts) AS ts FROM scan_events WHERE event_ts <= %s", (end,))[0]["ts"]
    return _health(levels.count("ERROR"), len(levels), last, None)


def _db(start, end):
    last = fetch(
        """
        SELECT greatest((SELECT max(ingested_ts) FROM scan_events WHERE ingested_ts <= %(end)s),
                        (SELECT max(finished_ts) FROM etl_runs WHERE finished_ts <= %(end)s)) AS ts
        """, {"end": end})[0]["ts"]
    return _health(0, 0, last, None)


_MEASURE = {"etl": _etl, "ingestion": _ingestion, "carrier_api": _carrier_api,
            "generator": _generator, "db": _db}


def get_service_health(service, start_ts, end_ts):
    """Return {error_rate, last_success_ts, latency_ms} for start_ts <= time <= end_ts.

    last_success_ts may be earlier than start_ts: it answers "when did this last work?".
    """
    if service not in _MEASURE:
        raise ToolError(f"No health data for {service!r}. Use one of: {', '.join(HEALTH_SERVICES)}")
    start, end = parse_window(start_ts, end_ts)
    return _MEASURE[service](start, end)
