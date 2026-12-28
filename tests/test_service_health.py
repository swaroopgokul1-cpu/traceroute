"""Tests for get_service_health.

The carrier_api tests need nothing. The others use the test database and are
skipped if it is not running:
    docker compose -f tools/dev/docker-compose.yml up -d --wait
"""
import json

import pytest

from tools import call_tool
from tools.db import connect
from tools.errors import PlatformUnavailable


@pytest.fixture
def db():
    try:
        connect().close()
    except PlatformUnavailable:
        pytest.skip("test database not running: docker compose -f tools/dev/docker-compose.yml up -d --wait")


@pytest.fixture
def logs(tmp_path, monkeypatch):
    """Returns a function that writes a made-up log file for one service."""
    monkeypatch.setenv("LOGS_DIR", str(tmp_path))

    def write(service, *lines):
        text = "".join(json.dumps({"ts": f"2026-12-23T{time}:00Z", "service": service,
                                   "level": level, "message": message}) + "\n"
                       for time, level, message in lines)
        (tmp_path / f"{service}.log").write_text(text, encoding="utf-8")
    return write


def record(service, start="04:00", end="05:00"):
    return call_tool("get_service_health", {"service": service, "start_ts": f"2026-12-23T{start}:00Z",
                                            "end_ts": f"2026-12-23T{end}:00Z"})


def health(service, start="04:00", end="05:00"):
    return record(service, start, end)["result"]


def summary(answered, refused, average):
    return f"Answered {answered} requests in the last minute, {refused} refused, average {average} ms"


# ---------- carrier_api: no database needed ----------

def test_carrier_api_adds_up_the_minutes(logs):
    logs("carrier_api", ("03:59", "INFO", summary(50, 50, 999)),      # before the range
         ("04:01", "INFO", summary(10, 0, 80)), ("04:02", "INFO", summary(30, 10, 120)),
         ("05:01", "INFO", summary(50, 50, 999)))                     # after the range
    assert health("carrier_api") == {
        "error_rate": 0.2, "last_success_ts": "2026-12-23T04:02:00Z", "latency_ms": 110.0}


def test_carrier_api_that_refuses_everything(logs):
    logs("carrier_api", ("03:50", "INFO", summary(10, 0, 80)), ("04:01", "INFO", summary(0, 12, 0)),
         ("04:01", "WARN", "Refused a request from etl: HTTP 401 Unauthorized, the API key is not valid"))
    assert health("carrier_api") == {
        "error_rate": 1.0, "last_success_ts": "2026-12-23T03:50:00Z", "latency_ms": None}


def test_a_silent_service_is_null_and_not_zero(logs):
    logs("carrier_api")
    assert health("carrier_api") == {"error_rate": None, "last_success_ts": None, "latency_ms": None}


def test_health_gets_an_evidence_id(logs):
    logs("carrier_api")
    result = record("carrier_api")
    assert result["evidence_id"] == "E1" and result["tool"] == "get_service_health"


# ---------- Bad requests ----------

@pytest.mark.parametrize("service", ["printer", "../../.env", ""])
def test_unknown_service_is_refused(service):
    assert "Use one of" in health(service)["error"]


def test_end_before_start_is_refused():
    assert "later than" in health("etl", "05:00", "04:00")["error"]


def test_missing_log_is_reported(logs):
    assert "Cannot read carrier_api.log" in health("carrier_api")["error"]


# ---------- Services that need the test database ----------

def test_etl_counts_failed_runs(db, logs):
    logs("etl")
    healthy, broken = health("etl", "02:00", "03:00"), health("etl", "04:29", "04:40")
    assert healthy["error_rate"] == 0 and healthy["latency_ms"] > 0
    assert broken["error_rate"] == 1.0
    assert broken["last_success_ts"] < "2026-12-23T04:29:00Z"         # it last worked before the range


def test_etl_counts_runs_that_could_not_start(db, logs):
    logs("etl", *[(f"03:0{n}", "ERROR", "Run could not start: login refused") for n in range(1, 5)])
    assert health("etl", "03:01", "03:09")["error_rate"] == 1.0


def test_ingestion_shows_the_slowdown(db, logs):
    logs("ingestion")
    assert health("ingestion", "03:00", "03:30")["latency_ms"] == 5000
    assert health("ingestion", "04:30", "04:50")["latency_ms"] == 300000
    assert health("ingestion", "03:00", "03:30")["error_rate"] == 0


def test_generator_and_db(db, logs):
    logs("generator", ("04:01", "INFO", "sent"), ("04:02", "ERROR", "hub not reachable"))
    generator = health("generator")
    assert generator["error_rate"] == 0.5 and generator["latency_ms"] is None
    assert generator["last_success_ts"] == "2026-12-23T05:00:00Z"
    database = health("db")
    assert database["last_success_ts"] and database["error_rate"] is None
