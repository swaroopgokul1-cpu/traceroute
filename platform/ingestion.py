"""Takes waiting scans in order, checks the label and marks them as ingested.

A scan is waiting while ingested_ts is empty. A label that can't be read is
normally tried 3 times (label_attempts) and then quarantined (event_type becomes 'quarantined').
"""
import re
import time

from common import (connect, effects, log, login_refused, run_forever, settings, timedelta, utcnow,
                    wait_until_seeded)

TICK = 1
LABEL = re.compile(r"PKG-\d{8}")
DEFAULT_ATTEMPTS = 3


def waiting(connection, limit):
    return connection.execute(
        "SELECT event_id, package_id, hub_id FROM scan_events WHERE ingested_ts IS NULL "
        "ORDER BY event_ts LIMIT %s", (limit,)).fetchall()


def save(connection, ids):
    disk_ms = effects().get("disk_ms")
    if ids and disk_ms:
        time.sleep(len(ids) * disk_ms / 1000)
        log("ingestion", "WARN", f"Slow database write: saving {len(ids)} scans took "
                                 f"{len(ids) * disk_ms / 1000:.1f}s. Average disk wait {disk_ms} ms, "
                                 "usually 4 ms")
    if ids:
        connection.execute("UPDATE scan_events SET ingested_ts = clock_timestamp() "
                           "WHERE event_id = ANY(%s)", (ids,))
    return len(ids)


def quarantine(connection, event_id):
    connection.execute("UPDATE scan_events SET ingested_ts = clock_timestamp(), "
                       "event_type = 'quarantined' WHERE event_id = %s", (event_id,))


def attempts_allowed():
    return settings("ingestion")["label_attempts"]


def retry_slowly(connection, event_id, label, hub):
    """Keep retrying one label. Only one other scan gets through between attempts."""
    pause = settings("ingestion")["retry_pause_seconds"]
    attempt = 0
    saved = 0
    while attempt < attempts_allowed():
        attempt += 1
        count, oldest = connection.execute(
            "SELECT count(*), extract(epoch FROM clock_timestamp() - min(event_ts)) "
            "FROM scan_events WHERE ingested_ts IS NULL").fetchone()
        log("ingestion", "WARN",
            f"Label {label or '(empty)'} from hub {hub} unreadable, attempt {attempt} of {attempts_allowed()}, "
            f"retrying in {pause}s. {count} scans waiting, oldest {float(oldest or 0):.0f}s")
        time.sleep(pause)
        others = [row[0] for row in waiting(connection, 20)
                  if row[0] != event_id and LABEL.fullmatch(row[1])]
        saved += save(connection, others[:1])
    quarantine(connection, event_id)
    log("ingestion", "WARN", f"Label {label or '(empty)'} from hub {hub} unreadable after {attempt} attempts, "
                             "moved to quarantine")
    return saved


def poll(connection):
    """Take the next batch of waiting scans. Returns how many were saved."""
    good, saved = [], 0
    size = settings("ingestion")["batch_size"]
    if effects().get("disk_ms"):
        size = min(size, 10)                # short batches, so the log keeps moving
    for event_id, label, hub in waiting(connection, size):
        if LABEL.fullmatch(label):
            good.append(event_id)
            continue
        allowed = attempts_allowed()
        if allowed > DEFAULT_ATTEMPTS:
            saved += save(connection, good)
            good = []
            saved += retry_slowly(connection, event_id, label, hub)
            break                           # the queue has changed, so read it again
        quarantine(connection, event_id)
        log("ingestion", "WARN", f"Label {label or '(empty)'} from hub {hub} unreadable after "
                                 f"{allowed} attempts, moved to quarantine")
    return saved + save(connection, good)


def main():
    connection = connect()
    wait_until_seeded(connection)
    saved, minute = 0, utcnow() + timedelta(minutes=1)
    last_poll = last_error = utcnow() - timedelta(days=1)
    while True:
        refused = login_refused("ingestion")
        if refused:
            if utcnow() - last_error >= timedelta(seconds=20):
                last_error = utcnow()
                log("ingestion", "ERROR", f"Could not read waiting scans: {refused}")
            time.sleep(TICK)
            continue
        wait = timedelta(seconds=settings("ingestion")["poll_every_seconds"])
        if utcnow() - last_poll >= wait:
            last_poll = utcnow()
            saved += poll(connection)
        if utcnow() >= minute:
            count = connection.execute(
                "SELECT count(*) FROM scan_events WHERE ingested_ts IS NULL").fetchone()[0]
            log("ingestion", "INFO", f"Saved {saved} scans, {count} waiting")
            saved, minute = 0, utcnow() + timedelta(minutes=1)
        time.sleep(TICK)


if __name__ == "__main__":
    run_forever("ingestion", main)
