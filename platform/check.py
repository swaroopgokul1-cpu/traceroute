"""PASS/FAIL health check for the platform. Run it with 'make check'."""
import json
import sys
import time
import urllib.request

import psycopg

from common import (ALERTS, DEPLOYS, EFFECTS, LOGS, connect, settings, utcnow,
                    wait_until_seeded)

failed = 0


def check(name, ok, detail=""):
    global failed
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  (' + str(detail) + ')' if detail != '' else ''}")


def main():
    db = connect()
    if "--wait" in sys.argv:
        print("Waiting for the services to settle (about 45 seconds)...", flush=True)
        wait_until_seeded(db)
        time.sleep(40)
    one = lambda sql: db.execute(sql).fetchone()[0]

    hours = one("SELECT extract(epoch FROM max(event_ts) - min(event_ts)) / 3600 FROM scan_events") or 0
    check("72 hours of history", hours >= 71.9, f"{hours:.1f} hours")
    check("10 hubs", one("SELECT count(DISTINCT hub_id) FROM scan_events") == 10)
    age = one("SELECT extract(epoch FROM now() - max(event_ts)) FROM scan_events") or 9999
    check("generator is sending scans", age < 20, f"newest is {age:.0f}s old")
    waiting = one("SELECT count(*) FROM scan_events WHERE ingested_ts IS NULL "
                  "AND event_ts < now() - interval '20 seconds'")
    check("ingestion is keeping up", waiting == 0, f"{waiting} scans waiting too long")
    good = one("SELECT count(*) FROM etl_runs WHERE status = 'success' "
               "AND started_ts > now() - interval '75 seconds'")
    check("ETL is succeeding", good >= 1, f"{good} good runs in 75s")
    try:
        url = settings("etl")["carrier_api"]["base_url"] + "/health"
        with urllib.request.urlopen(url, timeout=3) as answer:
            check("delivery partner API is answering", answer.status == 200)
    except OSError as error:
        check("delivery partner API is answering", False, error)
    rate = one("SELECT avg((delivered_ts IS NOT NULL AND delivered_ts <= promised_ts)::int) FROM "
               "shipments WHERE promised_ts BETWEEN now() - interval '15 minutes' AND now()") or 0
    check("on-time rate is healthy", rate > 0.8, f"{float(rate):.0%}")

    with connect("AGENT") as reader:
        check("agent_reader can read", reader.execute("SELECT count(*) FROM shipments").fetchone()[0] > 0)
        blocked = 0
        attempts = ("DELETE FROM shipments", "UPDATE etl_runs SET error = 'x'",
                    "INSERT INTO etl_runs (started_ts, status) VALUES (now(), 'failed')",
                    "DROP TABLE scan_events", "CREATE TABLE x (y int)")
        reader.execute("SET default_transaction_read_only = off")   # test the permissions themselves
        for sql in attempts:
            try:
                reader.execute(sql)
            except psycopg.Error:
                blocked += 1
        check("agent_reader cannot write", blocked == len(attempts), f"{blocked} of {len(attempts)} blocked")

    for service in ("generator", "ingestion", "etl", "carrier_api"):
        try:
            rows = [json.loads(line) for line in open(LOGS / f"{service}.log", encoding="utf-8")]
            ok = bool(rows) and all(set(row) == {"ts", "service", "level", "message"} for row in rows)
            check(f"{service}.log is valid", ok, f"{len(rows)} lines")
        except (OSError, json.JSONDecodeError) as error:
            check(f"{service}.log is valid", False, error)
    try:
        check("deploys.json is valid", len(json.loads(DEPLOYS.read_text())) >= 7)
    except (OSError, json.JSONDecodeError) as error:
        check("deploys.json is valid", False, error)

    alerts = len(list(ALERTS.glob("ALT-*.json")))
    if EFFECTS.exists():
        print(f"NOTE  a fault is active, so some FAIL lines are expected. Alerts so far: {alerts}")
    else:
        check("no alerts while healthy", alerts == 0, f"{alerts} alerts")
    print(f"\n{'ALL GOOD' if not failed else str(failed) + ' FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
