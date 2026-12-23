"""Call every tool on the sample data in tools/dev:  python -m tools.demo

Needs the test database (see tools/HANDOFF.md). Ignores your .env.
"""
import json
import os
from pathlib import Path

from dotenv import dotenv_values

from tools import call_tool, reset_evidence

WINDOW = {"start_ts": "2026-12-23T03:50:00Z", "end_ts": "2026-12-23T04:20:00Z"}

CALLS = [
    ("get_metric", {"name": "ingestion_lag_seconds", **WINDOW}),
    ("get_deploy_history", WINDOW),
    ("read_logs", {"service": "ingestion", **WINDOW}),
    ("run_sql", {"query": "SELECT status, count(*) AS runs, max(error) AS last_error "
                          "FROM etl_runs GROUP BY status ORDER BY status"}),
    ("run_sql", {"query": "DELETE FROM shipments"}),
]

if __name__ == "__main__":
    os.environ.update(dotenv_values(Path(__file__).parent / "dev" / "dev.env"))
    reset_evidence()
    for tool, args in CALLS:
        print(json.dumps(call_tool(tool, args), indent=2))
