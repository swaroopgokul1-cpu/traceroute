"""Shared helpers for the platform services."""
import json
import os
import random
import re
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.umask(0)  # files made inside Docker stay editable on the laptop

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"
ALERTS = ROOT / "alerts"
DEPLOYS = ROOT / "platform" / "deploys.json"
CONFIGS = ROOT / "platform" / "configs"
RUNTIME = ROOT / "platform" / ".runtime"   # private to the platform, no agent tool reads it
EFFECTS = RUNTIME / "effects.json"
GROUND_TRUTH = ROOT / "eval" / "ground_truth"      # true answers, no agent tool reads it
ANSWER = GROUND_TRUTH / "current.json"
SAVED_CONFIGS = RUNTIME / "configs"    # the healthy settings, while a fault has changed them
OLD_ANSWER = RUNTIME / "answer.json"   # temporary copy, until eval/ and dashboard/ use ANSWER

for folder in (LOGS, ALERTS, RUNTIME, GROUND_TRUTH):
    folder.mkdir(parents=True, exist_ok=True)

# hub: share of all parcels
HUBS = {
    "DEL-03": 0.20, "BOM-04": 0.18, "BLR-02": 0.16, "CHN-01": 0.14, "HYD-05": 0.08,
    "CCU-06": 0.07, "PNQ-07": 0.06, "AMD-08": 0.05, "JAI-09": 0.03, "COK-10": 0.03,
}
EVENT_TYPES = ("picked_up", "arrived", "departed", "out_for_delivery", "delivered")


def utcnow():
    return datetime.now(timezone.utc)


def iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def log(service, level, message, moment=None):
    line = json.dumps({"ts": iso(moment or utcnow()), "service": service,
                       "level": level, "message": message})
    with open(LOGS / f"{service}.log", "a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def write_json(path, data):
    """Write a file in one move, so readers never see half of it."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def effects():
    """Behaviour changes that are switched on right now. Empty when healthy."""
    try:
        data = json.loads(EFFECTS.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    return data if utcnow() >= parse(data["from"]) else {}


def settings(service):
    """The service's current settings, from platform/configs/<service>.yaml."""
    import yaml
    return yaml.safe_load((CONFIGS / f"{service}.yaml").read_text(encoding="utf-8"))


def change_setting(service, key, value):
    """Change one line in a settings file and return the old value. 'make reset' undoes it."""
    path = CONFIGS / f"{service}.yaml"
    text = path.read_text(encoding="utf-8")
    line = re.search(rf"^( *{key}: )(.*)$", text, re.M)
    SAVED_CONFIGS.mkdir(parents=True, exist_ok=True)
    if not (SAVED_CONFIGS / path.name).exists():
        shutil.copy(path, SAVED_CONFIGS / path.name)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text[:line.start()] + line[1] + str(value) + text[line.end():],
                         encoding="utf-8")
    os.replace(temporary, path)
    return int(line[2]) if line[2].isdigit() else line[2]


def restore_settings():
    for path in SAVED_CONFIGS.glob("*.yaml"):
        shutil.copy(path, CONFIGS / path.name)


def login_refused(service):
    """The database's error text if this service can't log in right now, otherwise None."""
    if effects().get("login_refused") == service:
        user = settings(service)["database"]["user"]
        return f'connection failed: FATAL: password authentication failed for user "{user}"'


def make_deploy(moment, service, author, message, config_change=None):
    return {"ts": iso(moment), "service": service, "commit": f"{random.getrandbits(28):07x}",
            "author": author, "message": message, "config_change": config_change}


def add_deploy(entry):
    try:
        entries = json.loads(DEPLOYS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        entries = []
    entries.append(entry)
    entries.sort(key=lambda item: item["ts"])
    write_json(DEPLOYS, entries)


def connect(user="APP", autocommit=True):
    """Connect to the database, waiting up to a minute for it to start."""
    import psycopg
    defaults = {"APP": ("app_writer", "local_writer_pw"),
                "AGENT": ("agent_reader", "local_reader_pw")}[user]
    settings = dict(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5433"),
        dbname=os.getenv("DB_NAME", "traceroute"),
        user=os.getenv(f"{user}_DB_USER", defaults[0]),
        password=os.getenv(f"{user}_DB_PASSWORD", defaults[1]),
        autocommit=autocommit,
        connect_timeout=5,
    )
    for attempt in range(30):
        try:
            return psycopg.connect(**settings)
        except psycopg.OperationalError:
            if attempt == 29:
                raise
            time.sleep(2)


def wait_until_seeded(connection):
    """Wait for the generator to load the 72 hours of history."""
    while not connection.execute("SELECT EXISTS (SELECT 1 FROM etl_runs)").fetchone()[0]:
        time.sleep(1)


def run_forever(service, work):
    """Keep a service alive. If the database drops, log it and reconnect."""
    while True:
        try:
            work()
        except Exception as error:  # noqa: BLE001 - a service must not die silently
            text = str(error).strip().splitlines()
            log(service, "ERROR", f"Service restarting after: {text[0] if text else error!r}")
            print(repr(error), flush=True)
            time.sleep(5)


__all__ = [name for name in globals() if not name.startswith("_")] + ["timedelta"]
