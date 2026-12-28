"""Wipes the platform's data so the generator loads fresh, healthy history.

Removes only what the platform made. Traces, prompts and code are not touched.
"""
import shutil

from common import ALERTS, ANSWER, DEPLOYS, LOGS, RUNTIME, connect, restore_settings

if __name__ == "__main__":
    connect().execute("TRUNCATE scan_events, shipments, etl_runs RESTART IDENTITY")
    restore_settings()
    shutil.rmtree(RUNTIME, ignore_errors=True)
    ANSWER.unlink(missing_ok=True)
    for name in ("generator.log", "ingestion.log", "etl.log", "carrier_api.log", "alerts.jsonl"):
        (LOGS / name).unlink(missing_ok=True)
    for path in ALERTS.glob("ALT-*.json"):
        path.unlink()
    DEPLOYS.unlink(missing_ok=True)
    print("Old data removed.")
