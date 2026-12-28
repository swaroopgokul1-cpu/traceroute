"""Every 30 seconds (run_every_seconds), turns ingested scans into eta_ts and delivered_ts.

A delivery counts only after the delivery partner (carrier_api) confirms it. Parcels
that are not confirmed yet are asked about again in the next run.

Every run is recorded in etl_runs. A failed run changes nothing, and the next
good run catches up on everything since the last success.
"""
import json
import random
import time
import urllib.error
import urllib.request

import psycopg

from common import (EVENT_TYPES, connect, effects, log, login_refused, run_forever, settings,
                    timedelta, utcnow, wait_until_seeded)

MAX_REQUESTS = 60       # to the delivery partner, in one run

UPDATE_SHIPMENTS = """
UPDATE shipments AS s
SET eta_ts = COALESCE(n.eta_ts, s.eta_ts),
    delivered_ts = COALESCE(n.delivered_ts, s.delivered_ts)
FROM (
  SELECT e.package_id,
         max(e.event_ts) FILTER (WHERE e.event_type = 'out_for_delivery')
           + interval '40 minutes' AS eta_ts,
         min(e.event_ts) FILTER (WHERE e.event_type = 'delivered'
           AND e.package_id = ANY(%(confirmed)s)) AS delivered_ts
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
    "local_time": [("min(e.event_ts)",
                    "min(e.event_ts AT TIME ZONE 'Asia/Kolkata' AT TIME ZONE 'UTC')")],
    "wrong_table": [("FROM scan_events AS e", "FROM scan_event AS e")],
}


def query_for(release):
    text = UPDATE_SHIPMENTS
    for old, new in RELEASES[release]:
        if old not in text:
            raise ValueError(f"release {release} no longer matches the query")
        text = text.replace(old, new)
    return text


# Delivered parcels that still wait for the partner's answer, newest first.
UNCONFIRMED = """
SELECT e.package_id, min(e.ingested_ts)
FROM scan_events AS e JOIN shipments AS s USING (package_id)
WHERE e.event_type = 'delivered' AND e.ingested_ts > %s AND s.delivered_ts IS NULL
GROUP BY e.package_id
ORDER BY 2 DESC
"""

confirmed = set()       # confirmed by the partner, but not saved in shipments yet


def ask_partner(parcels, partner):
    """One request to carrier_api. Returns the parcels it confirmed."""
    request = urllib.request.Request(
        partner["base_url"] + "/v1/confirm", json.dumps({"parcels": parcels}).encode(),
        {"Content-Type": "application/json", "X-Api-Key": partner["api_key"]})
    for attempt in range(partner["retries"] + 1):
        try:
            with urllib.request.urlopen(request, timeout=partner["timeout_ms"] / 1000) as answer:
                return json.load(answer)["confirmed"]
        except urllib.error.HTTPError:
            raise                       # the partner answered, so asking again now won't help
        except OSError:
            if attempt == partner["retries"]:
                raise


def confirm_deliveries(connection):
    """Ask the partner about new deliveries. Returns when the oldest confirmed one came in."""
    waiting = dict(connection.execute(UNCONFIRMED, (utcnow() - timedelta(hours=12),)).fetchall())
    confirmed.intersection_update(waiting)
    ask = [parcel for parcel in waiting if parcel not in confirmed]
    partner = settings("etl")["carrier_api"]
    size = partner["parcels_per_request"]
    problem = None
    for start in range(0, min(len(ask), size * MAX_REQUESTS), size):
        try:
            confirmed.update(ask_partner(ask[start:start + size], partner))
        except urllib.error.HTTPError as error:
            problem = f"carrier_api answered HTTP {error.code} {error.reason}"
            break
        except OSError as error:
            problem = f"carrier_api did not answer: {getattr(error, 'reason', error)}"
            break
    if problem:
        left = sum(parcel not in confirmed for parcel in waiting)
        log("etl", "WARN", f"{problem}. {left} deliveries are not confirmed yet, "
                           "will ask again in the next run")
    return min((waiting[parcel] for parcel in confirmed), default=None)


def run_once(connection):
    since = connection.execute(
        "SELECT max(started_ts) FROM etl_runs WHERE status = 'success'").fetchone()[0]
    since = (since or utcnow() - timedelta(hours=1)) - timedelta(minutes=2)
    run_id = connection.execute(
        "INSERT INTO etl_runs (started_ts, status) VALUES (clock_timestamp(), 'running') "
        "RETURNING run_id").fetchone()[0]
    oldest = confirm_deliveries(connection)
    since = min(since, oldest) if oldest else since
    try:
        with connection.transaction():
            rows = connection.execute(query_for(effects().get("etl_release", "stable")),
                                      {"since": since, "confirmed": list(confirmed)}).rowcount
            disk_ms = effects().get("disk_ms")
            if disk_ms:
                wait = disk_ms / 1000 * random.uniform(4, 8)
                time.sleep(wait)
                log("etl", "WARN", f"Slow database write: updating {rows} shipments took {wait:.1f}s. "
                                   f"Average disk wait {disk_ms} ms, usually 4 ms")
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
        (utcnow() - timedelta(seconds=30), [*EVENT_TYPES, "quarantined"])).fetchall()
    for kind, count in unknown:
        log("etl", "WARN", f"Skipped {count} scans with unknown event_type '{kind}'")


def main():
    connection = connect()
    wait_until_seeded(connection)
    last, interval = utcnow(), 30
    while True:
        if (utcnow() - last).total_seconds() > interval * 3:
            time.sleep(8)       # the laptop slept: let the generator fill the gap first
        last = utcnow()
        refused = login_refused("etl")
        if refused:
            log("etl", "ERROR", f"Run could not start: {refused}")
        else:
            run_once(connection)
        interval = settings("etl")["run_every_seconds"]
        time.sleep(max(1, interval - (utcnow() - last).total_seconds()))


if __name__ == "__main__":
    run_forever("etl", main)
