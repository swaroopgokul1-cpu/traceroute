from datetime import datetime, timedelta, timezone

from tools.config import BUCKET_MINUTES, MAX_METRIC_DAYS
from tools.db import fetch
from tools.errors import ToolError
from tools.timeutil import parse_ts, parse_window

BUCKET = timedelta(minutes=BUCKET_MINUTES)

# Definitions come from CONTRACT.md.
# name -> (table, timestamp column that decides the bucket, value, value if empty)
METRICS = {
    # A package that is still undelivered counts as late.
    "on_time_rate": (
        "shipments", "promised_ts",
        "round(avg(CASE WHEN delivered_ts <= promised_ts THEN 1.0 ELSE 0.0 END), 4)", "NULL"),
    "scan_volume": ("scan_events", "event_ts", "count(*)", "0"),
    "ingestion_lag_seconds": (
        "scan_events", "ingested_ts",
        "round((percentile_cont(0.95) WITHIN GROUP "
        "(ORDER BY extract(epoch FROM ingested_ts - event_ts)))::numeric, 2)", "NULL"),
    "etl_error_count": ("etl_runs", "started_ts", "count(*) FILTER (WHERE status = 'failed')", "0"),
}


def _floor(ts):
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    return epoch + ((ts - epoch) // BUCKET) * BUCKET


def get_metric(name, start_ts, end_ts):
    """One {ts, value} per complete 5-minute bucket; ts is the bucket start.

    Buckets still in progress are left out: their low counts would look like
    a drop in volume.
    """
    if name not in METRICS:
        raise ToolError(f"Unknown metric {name!r}. Use one of: {', '.join(METRICS)}")
    start, end = parse_window(start_ts, end_ts)
    if end - start > timedelta(days=MAX_METRIC_DAYS):
        raise ToolError(f"Time range is too long. The maximum is {MAX_METRIC_DAYS} days.")
    # Never report time that has not happened yet. The newest scan is included
    # in case the simulator's clock runs ahead of real time.
    latest = parse_ts(fetch(
        "SELECT greatest(now(), (SELECT max(ingested_ts) FROM scan_events)) AS ts")[0]["ts"])
    first, stop = _floor(start), _floor(min(end, latest))
    if stop <= first:
        raise ToolError(
            f"No complete {BUCKET_MINUTES}-minute bucket in this range. Use an earlier or longer range.")

    table, column, expression, empty = METRICS[name]   # fixed text above, never user input
    return fetch(
        f"""
        WITH filled AS (
          SELECT date_bin(%(size)s::interval, {column}::timestamptz, timestamptz 'epoch') AS ts,
                 {expression} AS value
          FROM {table}
          WHERE {column} >= %(first)s::timestamptz AND {column} < %(stop)s::timestamptz
          GROUP BY 1
        )
        SELECT b.ts AS ts, coalesce(filled.value, {empty}) AS value
        FROM generate_series(%(first)s::timestamptz, %(last)s::timestamptz, %(size)s::interval) AS b(ts)
        LEFT JOIN filled ON filled.ts = b.ts
        ORDER BY b.ts
        """,
        {"first": first, "stop": stop, "last": stop - BUCKET, "size": BUCKET})
