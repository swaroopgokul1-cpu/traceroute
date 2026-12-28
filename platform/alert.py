"""Compares the last few minutes with a baseline and raises one alert per problem.

An alert says that a number looks wrong. It never says why.
It goes to alerts/<alert_id>.json and is also added to logs/alerts.jsonl.
"""
import json
import time

from common import (ALERTS, LOGS, connect, iso, run_forever, timedelta, utcnow, wait_until_seeded,
                    write_json)

CHECK_EVERY = 15
# Checks in a row before an alert. These two wait about 2 minutes longer,
# so that a short blip is not reported and the drop is clear in the data.
CONFIRM = {"scan_volume": 10, "on_time_rate": 8}
CLEAR_AFTER = 20        # healthy checks in a row before a new alert is allowed (5 minutes)


def one(connection, sql, *values):
    return connection.execute(sql, values).fetchone()


def etl_errors(connection, now):
    failed = one(connection, "SELECT count(*) FROM etl_runs WHERE status = 'failed' "
                             "AND started_ts > %s", now - timedelta(minutes=5))[0]
    if failed >= 3:
        usual = one(connection, "SELECT count(*) / 288.0 FROM etl_runs WHERE status = 'failed' "
                                "AND started_ts BETWEEN %s AND %s",
                    now - timedelta(hours=24, minutes=30), now - timedelta(minutes=30))[0]
        return failed, float(usual), f"{failed} ETL runs failed in the last 5 minutes"


def ingestion_lag(connection, now):
    sql = ("SELECT percentile_cont(0.95) WITHIN GROUP "
           "(ORDER BY extract(epoch FROM ingested_ts - event_ts)) "
           "FROM scan_events WHERE ingested_ts BETWEEN %s AND %s")
    lag = one(connection, sql, now - timedelta(minutes=2), now)[0]
    if lag is None:
        lag = one(connection, "SELECT extract(epoch FROM %s - min(event_ts)) FROM scan_events "
                              "WHERE ingested_ts IS NULL", now)[0]
    if lag is not None and lag > 60:
        usual = one(connection, sql, now - timedelta(hours=6), now - timedelta(minutes=30))[0] or 0
        if lag > 5 * usual:
            return float(lag), float(usual), f"Scans take {lag:.0f}s to be ingested, " \
                                             f"normally about {usual:.0f}s"


def scan_volume(connection, now):
    """Compare with the same time yesterday and the day before."""
    end = now - timedelta(seconds=10)
    sql = ("SELECT hub_id, count(*) FROM scan_events WHERE event_ts > %s AND event_ts <= %s "
           "GROUP BY hub_id")

    def count(minutes, days):
        stop = end - timedelta(days=days)
        return dict(connection.execute(sql, (stop - timedelta(minutes=minutes), stop)).fetchall())

    current, first, second = count(3, 0), count(3, 1), count(3, 2)
    silent = any((first.get(hub, 0) + second.get(hub, 0)) / 2 >= 20
                 and current.get(hub, 0) < 0.2 * (first.get(hub, 0) + second.get(hub, 0)) / 2
                 for hub in first)
    usual = (sum(first.values()) + sum(second.values())) / 2
    total = sum(current.values())
    if silent or total < 0.7 * usual or total > 1.4 * usual:
        value = sum(count(5, 0).values())
        usual = (sum(count(5, 1).values()) + sum(count(5, 2).values())) / 2
        change = 100 * (value / usual - 1)
        return value, usual, f"Scan volume in the last 5 minutes is {abs(change):.0f}% " \
                             f"{'above' if change > 0 else 'below'} normal for this time of day"


def on_time_rate(connection, now):
    sql = ("SELECT count(*), avg((delivered_ts IS NOT NULL AND delivered_ts <= promised_ts)::int) "
           "FROM shipments WHERE promised_ts BETWEEN %s AND %s")
    count, rate = one(connection, sql, now - timedelta(minutes=5), now)
    usual = one(connection, sql, now - timedelta(hours=24), now - timedelta(minutes=30))[1]
    if not count or usual is None:
        return None
    rate, usual = float(rate), float(usual)
    noise = (usual * (1 - usual) / count) ** 0.5
    if count >= 20 and rate < usual - max(0.12, 4 * noise):
        return rate, usual, f"Only {rate:.0%} of parcels due in the last 5 minutes were " \
                            f"delivered on time, normally about {usual:.0%}"


CHECKS = {"etl_error_count": etl_errors, "ingestion_lag_seconds": ingestion_lag,
          "scan_volume": scan_volume, "on_time_rate": on_time_rate}


def raise_alert(metric, result, now):
    value, baseline, message = result
    alert = {"alert_id": now.strftime("ALT-%Y%m%d-%H%M%S"), "ts": iso(now), "metric": metric,
             "value": round(value, 3), "baseline": round(baseline, 3), "message": message}
    write_json(ALERTS / f"{alert['alert_id']}.json", alert)
    with open(LOGS / "alerts.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(alert) + "\n")
    print("ALERT", alert, flush=True)


def main():
    connection = connect()
    wait_until_seeded(connection)
    time.sleep(20)                       # let the other services settle
    is_open = any(ALERTS.glob("ALT-*.json"))
    streak, quiet, last = {}, 0, utcnow()
    while True:
        now = utcnow()
        if (now - last).total_seconds() > 90:
            streak = {}
            time.sleep(45)               # the laptop slept: let the gap be filled
            last = utcnow()
            continue
        last = now
        found = {}
        for metric, look in CHECKS.items():
            result = look(connection, now)
            streak[metric] = streak.get(metric, 0) + 1 if result else 0
            if result:
                found[metric] = result
        ready = [metric for metric in found if streak[metric] >= CONFIRM.get(metric, 2)]
        quiet = 0 if found else quiet + 1
        if is_open and quiet >= CLEAR_AFTER:
            is_open = False
        if ready and not is_open:
            raise_alert(ready[0], found[ready[0]], now)
            is_open = True
        time.sleep(CHECK_EVERY)


if __name__ == "__main__":
    run_forever("alert", main)
