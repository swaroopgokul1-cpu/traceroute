"""Creates parcels and their scans, like the scanners at ten hubs would.

First start: loads 72 hours of healthy history.
After that: sends new scans every 2 seconds.
"""
import heapq
import math
import random
import time

from common import (DEPLOYS, HUBS, connect, effects, iso, log, make_deploy, parse,
                    run_forever, timedelta, utcnow, write_json)

TICK = 2                # seconds
HISTORY_HOURS = 72
LOOKAHEAD = timedelta(hours=7)   # parcels are booked about 7 hours before they are due
PARCELS_PER_SECOND = 0.34        # daily average, about 2 scans a second
NAMES, WEIGHTS = list(HUBS), list(HUBS.values())
SORTING = ("arrived", "departed")


def busy(moment):
    """How busy the network is: quietest at 3 AM and busiest at 3 PM, India time."""
    india = moment + timedelta(hours=5, minutes=30)
    hour = india.hour + india.minute / 60
    return (0.35 + 0.65 * (0.5 - 0.5 * math.cos(2 * math.pi * (hour - 3) / 24))) / 0.675


def book(number, promised):
    """Make one shipment."""
    dice = random.Random(f"route-{number}")
    origin = dice.choices(NAMES, WEIGHTS)[0]
    dest = origin
    while dest == origin:
        dest = dice.choices(NAMES, WEIGHTS)[0]
    return f"PKG-{number:08d}", origin, dest, promised


def journey(package, origin, dest, promised):
    """Every scan this parcel will get. The same parcel always gets the same journey."""
    dice = random.Random(f"journey-{package}")
    minutes = lambda low, high: timedelta(minutes=dice.uniform(low, high))
    late = dice.random() < 0.05
    delivered = promised + minutes(5, 50) if late else promised - minutes(1.5, 10)
    out = delivered - minutes(25, 55)
    reached = out - minutes(20, 60)
    left = reached - minutes(60, 180)
    sorted_at = left - minutes(15, 60)
    picked = sorted_at - minutes(10, 40)
    steps = [(picked, origin, "picked_up"), (sorted_at, origin, "arrived"),
             (left, origin, "departed"), (reached, dest, "arrived"),
             (out, dest, "out_for_delivery"), (delivered, dest, "delivered")]
    scans = []
    for moment, hub, kind in steps:
        label = package
        if dice.random() < 0.01:     # a smudged or torn label
            spot = dice.randrange(4, 12)
            label = package[:spot] + "?#" + package[spot + 2:]
        scans.append((moment, label, hub, kind))
    return scans


def bookings(number, start, end):
    """Yield new shipments due between start and end."""
    moment = start
    while True:
        moment += timedelta(seconds=random.expovariate(PARCELS_PER_SECOND * busy(moment)))
        if moment >= end:
            return
        number += 1
        yield book(number, moment)


def seed(connection):
    """Load healthy history in one go, so other services see all of it or none."""
    now = utcnow()
    begin = now - timedelta(hours=HISTORY_HOURS)
    shipments, scans = [], []
    for shipment in bookings(0, begin - timedelta(hours=1), now + LOOKAHEAD):
        eta = delivered = None
        for moment, label, hub, kind in journey(*shipment):
            if moment > now:
                continue
            readable = "?" not in label
            if readable and kind == "out_for_delivery":
                eta = moment + timedelta(minutes=40)
            if readable and kind == "delivered":
                delivered = moment
            if moment >= begin:
                taken = min(moment + timedelta(seconds=random.uniform(0.5, 3.5)), now)
                scans.append((label, hub, kind if readable else "quarantined", moment, taken))
        shipments.append((*shipment, eta, delivered))
    scans.sort(key=lambda row: row[3])

    runs, moment = [], begin
    failures = {random.randrange(200, 8000) for _ in range(3)}   # old, harmless blips
    while moment < now - timedelta(seconds=5):
        finish = moment + timedelta(seconds=random.uniform(0.1, 0.6))
        if len(runs) in failures:
            runs.append((moment, finish, "failed", 0,
                         "canceling statement due to lock timeout"))
        else:
            rows = max(0, int(random.gauss(20 * busy(moment), 4)))
            runs.append((moment, finish, "success", rows, None))
        moment += timedelta(seconds=30)

    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("TRUNCATE scan_events, shipments, etl_runs RESTART IDENTITY")
        for table, columns, rows in (
                ("shipments", "package_id, origin_hub, dest_hub, promised_ts, eta_ts, delivered_ts",
                 shipments),
                ("scan_events", "package_id, hub_id, event_type, event_ts, ingested_ts", scans),
                ("etl_runs", "started_ts, finished_ts, status, rows_processed, error", runs)):
            with cursor.copy(f"COPY {table} ({columns}) FROM STDIN") as copy:
                for row in rows:
                    copy.write_row(row)
        write_old_logs(now, runs, scans)
        write_old_deploys(now)
    connection.execute("ANALYZE")


def write_old_logs(now, runs, scans):
    """Six hours of ordinary log lines."""
    since = now - timedelta(hours=6)
    minute, count, delivered = since, 0, 0
    for label, hub, kind, moment, taken in scans:
        if moment < since:
            continue
        while moment >= minute + timedelta(minutes=1):
            minute += timedelta(minutes=1)
            log("generator", "INFO", f"Sent {count} scans from 10 hubs", minute)
            log("ingestion", "INFO", f"Saved {count} scans, 0 waiting", minute)
            log("carrier_api", "INFO", f"Answered {math.ceil(delivered / 5) + random.randint(0, 1)} "
                                       "requests in the last minute, 0 refused, average "
                                       f"{random.uniform(78, 92):.0f} ms", minute)
            count = delivered = 0
        count += 1
        delivered += kind == "delivered"
        if kind == "quarantined":
            log("ingestion", "WARN", quarantine_text(label, hub), taken)
    for started, finish, status, rows, error in runs:
        if finish >= since:
            if status == "success":
                log("etl", "INFO", f"Run finished, {rows} shipments updated", finish)
            else:
                log("etl", "ERROR", f"Run failed: {error}", finish)


def quarantine_text(label, hub):
    return f"Label {label} from hub {hub} unreadable after 3 attempts, moved to quarantine"


def write_old_deploys(now):
    """Ordinary changes, so a deploy on its own proves nothing."""
    ago = lambda hours: now - timedelta(hours=hours + random.uniform(-0.5, 0.5))
    write_json(DEPLOYS, sorted([
        make_deploy(ago(68), "etl", "Asha R", "Add index hint to shipment update"),
        make_deploy(ago(59), "ingestion", "Vikram S", "Upgrade database driver"),
        make_deploy(ago(47), "generator", "Meera K", "Tidy up hub connection settings",
                    {"connect_timeout_seconds": {"from": 5, "to": 8}}),
        make_deploy(ago(33), "etl", "Asha R", "Shorten lock timeout",
                    {"lock_timeout_seconds": {"from": 10, "to": 5}}),
        make_deploy(ago(22), "ingestion", "Dev P", "Improve wording of log messages"),
        make_deploy(ago(9), "generator", "Meera K", "Update hub display names"),
        make_deploy(ago(3), "etl", "Vikram S", "Remove unused helper code"),
    ], key=lambda item: item["ts"]))


def as_sent(scan, active):
    """Apply whatever is happening at the hubs. Returns None if the scan never arrives."""
    moment, label, hub, kind = scan
    if active and moment >= parse(active["from"]):
        if hub == active.get("hub_offline"):
            return None
        if kind in SORTING and active.get("sorting_paused_until") \
                and moment < parse(active["sorting_paused_until"]):
            return None
        kind = active.get("event_codes", {}).get(kind, kind)
        if random.random() < active.get("blank_labels", 0):
            label = ""
    return label, hub, kind, moment


def copies(scan, active):
    """How many times the scan arrives. Normally once."""
    if active and scan[3] >= parse(active["from"]) and active.get("copies_hub", scan[1]) == scan[1]:
        return active.get("copies", 1)
    return 1


class HubReports:
    """Writes the log lines that hubs and drivers would cause."""

    def __init__(self):
        self.next_report = None
        self.notes_left = 3
        self.paused = False
        self.announced = False

    def write(self, active, now):
        if not active:
            return
        hub = active.get("hub_offline")
        if hub and not self.announced:
            log("generator", "WARN", f"Hub {hub} reports {active['hub_reason']}")
        if active.get("sorting_paused_until"):
            until = active["sorting_paused_until"]
            if not self.paused and not self.announced:
                self.paused = True
                log("generator", "INFO", "Planned inventory count started, arrival and departure "
                                         f"scans paused at all hubs until {until}")
            elif self.paused and now >= parse(until):
                self.paused = False
                log("generator", "INFO", "Planned inventory count finished, all scans resumed")
        self.announced = True
        if self.next_report and now < self.next_report:
            return
        self.next_report = now + timedelta(seconds=45)
        if hub:
            log("generator", "ERROR", f"Hub {hub} scanner gateway not reachable: connection timed out")
        if active.get("driver_note") and self.notes_left:
            self.notes_left -= 1
            log("generator", "INFO", f"Driver note received: {active['driver_note']}")


def main():
    connection = connect()
    if not connection.execute("SELECT EXISTS (SELECT 1 FROM etl_runs)").fetchone()[0]:
        print("Loading 72 hours of history...", flush=True)
        seed(connection)
        print("History loaded.", flush=True)

    # Pick up where the database left off.
    last = connection.execute("SELECT max(event_ts) FROM scan_events").fetchone()[0]
    number, booked_to = connection.execute(
        "SELECT max(substr(package_id, 5)::int), max(promised_ts) FROM shipments").fetchone()
    upcoming = []
    for row in connection.execute(
            "SELECT package_id, origin_hub, dest_hub, promised_ts FROM shipments "
            "WHERE promised_ts > %s", (last - timedelta(hours=1),)).fetchall():
        for scan in journey(*row):
            if scan[0] > last:
                heapq.heappush(upcoming, scan)

    reports = HubReports()
    first_pass = True
    sent, minute = 0, utcnow() + timedelta(minutes=1)
    while True:
        now = utcnow()
        active = effects()

        fresh = list(bookings(number, booked_to, now + LOOKAHEAD))
        if fresh:
            number += len(fresh)
            booked_to = fresh[-1][3]
            for shipment in fresh:
                for scan in journey(*shipment):
                    if scan[0] > last:
                        heapq.heappush(upcoming, scan)

        rows = []
        while upcoming and upcoming[0][0] <= now:
            row = as_sent(heapq.heappop(upcoming), active)
            if row:
                rows += [row] * copies(row, active)

        # After the laptop sleeps, fill the gap as if the network had kept running.
        # The first pass does the same for the time spent starting up.
        slept = first_pass or (now - last).total_seconds() > 60
        first_pass = False
        with connection.transaction(), connection.cursor() as cursor:
            if fresh:
                cursor.executemany(
                    "INSERT INTO shipments (package_id, origin_hub, dest_hub, promised_ts) "
                    "VALUES (%s, %s, %s, %s)", fresh)
            if slept:
                rows = [(label, hub, kind if "?" not in label else "quarantined", moment,
                         min(moment + timedelta(seconds=2), now)) for label, hub, kind, moment in rows]
            else:
                rows = [(*row, None) for row in rows]
            if rows:
                cursor.executemany(
                    "INSERT INTO scan_events (package_id, hub_id, event_type, event_ts, ingested_ts) "
                    "VALUES (%s, %s, %s, %s, %s)", rows)
        last = now
        sent += len(rows)
        reports.write(active, now)
        if now >= minute:
            hubs = 9 if active.get("hub_offline") else 10
            log("generator", "INFO", f"Sent {sent} scans from {hubs} hubs")
            sent, minute = 0, now + timedelta(minutes=1)
        time.sleep(TICK)


if __name__ == "__main__":
    run_forever("generator", main)
