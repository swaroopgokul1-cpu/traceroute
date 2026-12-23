"""The four tools on the sample data in tools/dev.

Database tests are skipped if the test database is not running.
"""
import json

import psycopg
import pytest

from tools import call_tool
from tools.db import check_read_only, connect
from tools.errors import PlatformUnavailable
from tools.metrics_tool import get_metric
from tools.sql_tool import run_sql

HOUR = {"start_ts": "2026-12-23T04:00:00Z", "end_ts": "2026-12-23T05:00:00Z"}


@pytest.fixture
def db():
    try:
        connect().close()
    except PlatformUnavailable:
        pytest.skip("test database not running: docker compose -f tools/dev/docker-compose.yml up -d --wait")


# ---------- Files ----------

def test_read_logs():
    record = call_tool("read_logs", {"service": "ingestion", **HOUR})
    messages = [line.get("message") for line in record["result"]]
    assert "queue_depth=4200 and growing, batch rows=5" in messages
    assert "98765" not in json.dumps(record)
    assert "1 line(s)" in record["result"][-1]["_notice"]


def test_read_logs_level():
    result = call_tool("read_logs", {"service": "ingestion", "level": "ERROR", **HOUR})["result"]
    assert [line["level"] for line in result if "level" in line] == ["ERROR"]


def test_log_limit_reports_total(tmp_path, monkeypatch):
    line = {"ts": "2026-12-23T04:10:00Z", "service": "etl", "level": "INFO", "message": "x"}
    (tmp_path / "etl.log").write_text((json.dumps(line) + "\n") * 250)
    monkeypatch.setenv("LOGS_DIR", str(tmp_path))
    result = call_tool("read_logs", {"service": "etl", **HOUR})["result"]
    assert len(result) == 201 and "250 lines matched" in result[-1]["_notice"]


def test_missing_log_file_is_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGS_DIR", str(tmp_path))
    record = call_tool("read_logs", {"service": "etl", **HOUR})
    assert "Cannot read etl.log" in record["result"]["error"]


def test_deploy_history():
    window = {"start_ts": "2026-12-23T03:00:00Z", "end_ts": "2026-12-23T05:00:00Z"}
    result = call_tool("get_deploy_history", window)["result"]
    assert [d["commit"] for d in result] == ["e4f5a6b"]
    assert result[0]["config_change"]["BATCH_SIZE"] == {"old": 500, "new": 5}
    assert "FakePass" not in json.dumps(result) and "ravi@" not in json.dumps(result)


def test_database_down_is_reported(monkeypatch):
    monkeypatch.setenv("DB_PORT", "1")
    record = call_tool("run_sql", {"query": "SELECT 1"})
    assert "Cannot connect" in record["result"]["error"]


# ---------- Database ----------

def test_user_is_read_only(db):
    assert check_read_only() == ("agent_reader", [])


@pytest.mark.parametrize("statement", [
    "DELETE FROM shipments", "INSERT INTO etl_runs VALUES (99, now(), now(), 'x', 0, '')",
    "CREATE TABLE x (a int)", "CREATE TEMP TABLE x (a int)",
])
def test_database_itself_refuses_writes(db, statement):
    """Even with the guard skipped AND the read-only transaction turned off."""
    conn = connect()
    conn.read_only = False
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(statement)
    conn.close()


def test_run_sql(db):
    assert run_sql("SELECT count(*) AS n FROM shipments WHERE package_id LIKE 'PKG%'") == [{"n": 361}]
    assert run_sql("SELECT 1 AS a, 2 AS a") == [{"a": 1, "a_2": 2}]
    assert run_sql("SELECT min(event_ts) AS t FROM scan_events") == [{"t": "2026-12-23T00:00:00Z"}]


def test_run_sql_row_limit(db):
    rows = run_sql("SELECT event_id FROM scan_events ORDER BY event_id DESC")
    assert len(rows) == 201 and "_notice" in rows[-1]
    assert rows[0] == {"event_id": 2160}


def test_run_sql_masks_and_reports_sql_errors(db):
    record = call_tool("run_sql", {"query": "SELECT error FROM etl_runs WHERE status = 'failed'"})
    text = json.dumps(record)
    assert "Sup3rFake" not in text and "oncall@" not in text and "@db:5432" in text
    bad = call_tool("run_sql", {"query": "SELECT nope FROM shipments"})
    assert "nope" in bad["result"]["error"]


def test_slow_query_is_stopped(db):
    query = "SELECT count(*) FROM scan_events a, scan_events b, scan_events c"
    assert "longer than 5s" in call_tool("run_sql", {"query": query})["result"]["error"]


def values(name, start, end):
    return [p["value"] for p in get_metric(name, f"2026-12-23T{start}:00Z", f"2026-12-23T{end}:00Z")]


def test_metrics(db):
    assert values("ingestion_lag_seconds", "03:00", "03:10") == [5, 5]
    assert values("ingestion_lag_seconds", "04:30", "04:35") == [300]
    assert values("scan_volume", "03:00", "03:10") == [30, 30]
    assert values("on_time_rate", "03:00", "03:10") == [0.8, 1]
    assert values("on_time_rate", "05:00", "05:05") == [0.6667]     # one is still undelivered
    assert values("etl_error_count", "04:25", "04:40") == [0, 1, 0]


def test_metric_buckets(db):
    points = get_metric("scan_volume", "2026-12-23T03:02:00Z", "2026-12-23T03:13:00Z")
    assert [p["ts"] for p in points] == ["2026-12-23T03:00:00Z", "2026-12-23T03:05:00Z"]
    assert values("scan_volume", "12:00", "12:05") == [0]
    assert values("on_time_rate", "12:00", "12:05") == [None]


def test_metric_ignores_the_future(db):
    window = {"start_ts": "2090-01-01T00:00:00Z", "end_ts": "2090-01-01T01:00:00Z"}
    assert "No complete" in call_tool("get_metric", {"name": "scan_volume", **window})["result"]["error"]
