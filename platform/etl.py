"""Every 30 seconds, turns ingested scans into eta_ts and delivered_ts.

Every run is recorded in etl_runs. A failed run changes nothing, and the next
good run catches up on everything since the last success.
"""
import time

import psycopg

from common import (EVENT_TYPES, connect, effects, log, run_forever, timedelta, utcnow,
                    wait_until_seeded)

INTERVAL = 30

UPDATE_SHIPMENTS = """
UPDATE shipments AS s
SET eta_ts = COALESCE(n.eta_ts, s.eta_ts),
    delivered_ts = COALESCE(n.delivered_ts, s.delivered_ts)
FROM (
  SELECT e.package_id,
         max(e.event_ts) FILTER (WHERE e.event_type = 'out_for_delivery')
           + interval '40 minutes' AS eta_ts,
         min(e.event_ts) FILTER (WHERE e.event_type = 'delivered') AS delivered_ts
  FROM scan_events AS e
  WHERE e.ingested_ts >= %(since)s
    AND e.event_type IN ('out_for_delivery', 'delivered')
  GROUP BY e.package_id
) AS n
WHERE s.package_id = n.package_id
  AND (s.eta_ts, s.delivered_ts) IS DISTINCT FROM
      (COALESCE(n.eta_ts, s.eta_ts), COALESCE(n.delivered_ts, s.delivered_ts))
"""

# Text changes that a careless release could make to the query above.
RELEASES = {
    "stable": [],
    "renamed_column": [("min(e.event_ts)", "min(e.scan_ts)")],
    "wrong_type": [("n.delivered_ts, s.delivered_ts)\nFROM", "n.delivered_ts, 'pending')\nFROM")],
    "missing_group": [("  GROUP BY e.package_id\n", "")],
    "wrong_table": [("FROM scan_events AS e", "FROM scan_event AS e")],
}


def query_for(release):
    text = UPDATE_SHIPMENTS
    for old, new in RELEASES[release]:
        if old not in text:
            raise ValueError(f"release {release} no longer matches the query")
        text = text.replace(old, new)
    return text


def run_once(connection):
    since = connection.execute(
        "SELECT max(started_ts) FROM etl_runs WHERE status = 'success'").fetchone()[0]
    since = (since or utcnow() - timedelta(hours=1)) - timedelta(minutes=2)
    run_id = connection.execute(
        "INSERT INTO etl_runs (started_ts, status) VALUES (clock_timestamp(), 'running') "
        "RETURNING run_id").fetchone()[0]
    try:
        with connection.transaction():
            rows = connection.execute(query_for(effects().get("etl_release", "stable")),
                                      {"since": since}).rowcount
    except psycopg.errors.Error as error:
        reason = error.diag.message_primary or str(error).splitlines()[0]
        connection.execute("UPDATE etl_runs SET finished_ts = clock_timestamp(), status = 'failed', "
                           "error = %s WHERE run_id = %s", (reason, run_id))
        log("etl", "ERROR", f"Run {run_id} failed: {reason}")
        return
    connection.execute("UPDATE etl_runs SET finished_ts = clock_timestamp(), status = 'success', "
                       "rows_processed = %s WHERE run_id = %s", (rows, run_id))
    log("etl", "INFO", f"Run {run_id} finished, {rows} shipments updated")
    unknown = connection.execute(
        "SELECT event_type, count(*) FROM scan_events WHERE ingested_ts >= %s "
        "AND event_type <> ALL(%s) GROUP BY event_type",
        (utcnow() - timedelta(seconds=INTERVAL), [*EVENT_TYPES, "quarantined"])).fetchall()
    for kind, count in unknown:
        log("etl", "WARN", f"Skipped {count} scans with unknown event_type '{kind}'")


def main():
    connection = connect()
    wait_until_seeded(connection)
    log("etl", "INFO", "Service started")
    last = utcnow()
    while True:
        if (utcnow() - last).total_seconds() > INTERVAL * 3:
            time.sleep(8)       # the laptop slept: let the generator fill the gap first
        last = utcnow()
        run_once(connection)
        time.sleep(max(1, INTERVAL - (utcnow() - last).total_seconds()))


if __name__ == "__main__":
    run_forever("etl", main)
