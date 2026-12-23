"""Safety tests. No database needed."""
import json
import time

import pytest

from tools import call_tool, get_evidence, get_schemas, reset_evidence
from tools.evidence import EvidenceStore
from tools.masking import mask
from tools.registry import FUNCTIONS
from tools.sql_guard import SQLGuardError, check_sql, guard_sql


# ---------- SQL guard ----------

def test_delete_blocked():
    with pytest.raises(SQLGuardError, match="SELECT"):
        check_sql("DELETE FROM shipments")


def test_multi_statement_blocked():
    with pytest.raises(SQLGuardError, match="one statement"):
        check_sql("SELECT 1; SELECT 2")


@pytest.mark.parametrize("query", [
    "INSERT INTO etl_runs VALUES (1)", "UPDATE shipments SET eta_ts = NULL", "DROP TABLE shipments",
    "ALTER TABLE shipments ADD x int", "TRUNCATE shipments", "GRANT ALL ON shipments TO agent_reader",
    "COPY shipments TO '/tmp/x'", "CREATE TABLE x (a int)", "SET transaction_read_only = off",
    "EXPLAIN ANALYZE DELETE FROM shipments", "", ";", "-- only a comment",
    "SELECT * INTO copy_table FROM shipments", "SELECT * FROM shipments FOR UPDATE",
    "WITH x AS (DELETE FROM shipments RETURNING *) SELECT * FROM x",
    "wItH x AS (uPdAtE shipments SET eta_ts = NULL RETURNING *) SELECT * FROM x",
])
def test_writes_blocked(query):
    with pytest.raises(SQLGuardError):
        check_sql(query)


@pytest.mark.parametrize("query", [
    "SELECT 1 /* hi */", "SELECT 1 -- hi", "/* SELECT */ DELETE FROM shipments",
    "SELECT 1; -- x\nDELETE FROM shipments", "SELECT 1 /* a /* b */ ; DELETE FROM shipments */",
    r"SELECT 'a\'; DELETE FROM shipments; --'",            # sqlparse alone sees one string here
    "SELECT $$ x $$; DELETE FROM shipments", "SELECT $a$'$a$; DELETE FROM shipments --'",
    "SELECT 1) AS x, (SELECT 2",                           # breaks out of the row limit
    "SELECT pg_sleep(60)", 'SELECT "pg_sleep"(60)', r'SELECT U&"\0070g_sleep"(60)',
    "SELECT pg_read_file('/etc/passwd')", "SELECT * FROM pg_stat_activity",
    "SELECT query_to_xml('DELETE FROM shipments', true, true, '')",
])
def test_tricks_blocked(query):
    with pytest.raises(SQLGuardError):
        check_sql(query)


@pytest.mark.parametrize("query", [
    "SELECT * FROM shipments", "select count(*) from scan_events;",
    "WITH x AS (SELECT 1 AS a) SELECT a FROM x",
    "SELECT * FROM etl_runs WHERE error LIKE '%delete; drop -- /* %'",
    "SELECT hub_id, count(*) FROM scan_events GROUP BY hub_id ORDER BY 2 DESC LIMIT 5",
    "SELECT date_trunc('hour', event_ts), replace(hub_id, 'A', 'B') FROM scan_events",
    "SELECT CASE WHEN delivered_ts IS NULL THEN 1 ELSE 0 END AS open_now FROM shipments",
])
def test_normal_selects_allowed(query):
    assert check_sql(query)


def test_row_limit_added():
    assert guard_sql("SELECT * FROM shipments", 50).endswith("LIMIT 50")


# ---------- Masking ----------

@pytest.mark.parametrize("text, secret", [
    ("password=hunter2 user=bob", "hunter2"),
    ('{"password": "two words", "a": 1}', "two words"),
    ("DB_PASSWORD: p@ss,w0rd", "w0rd"),
    ("AWS_SECRET_ACCESS_KEY=abcd/efgh", "efgh"),
    ("using sk-ant-abc123def456ghi789", "abc123def456"),
    ("X-Api-Key: 12345abcde", "12345abcde"),
    ("Authorization: Bearer abc.def.ghi", "abc.def"),
    ("Authorization: Basic dXNlcjpwYXNz", "dXNlcjpwYXNz"),
    ("sent bearer abcdefgh12345", "abcdefgh12345"),
    ("jwt eyJhbGciOi.eyJzdWIi.c2lnbmF0", "eyJzdWIi"),
    ("postgresql://bob:s3cr/et@w@db:5432/app", "s3cr"),
    ("postgresql://bob:s3cr/et@w@db:5432/app", "et@w"),
    ("redis://:onlypass@cache:6379", "onlypass"),
])
def test_secret_masked(text, secret):
    masked = mask(text)
    assert secret not in masked and "[MASKED" in masked
    assert mask(masked) == masked


def test_email_masked():
    assert mask("mail ravi.k+1@example.co.in now") == "mail [MASKED_EMAIL] now"


@pytest.mark.parametrize("phone", [
    "9876543210", "+91 98765 43210", "+91-9876543210", "+919876543210", "09876543210",
    "+1 415 555 0132", "(415) 555-0132", "415-555-0132",
])
def test_phone_masked(phone):
    assert mask(f"call {phone}.") == "call [MASKED_PHONE]."


def test_secrets_masked_inside_structures():
    masked = mask([{"config": {"API_KEY": "abc", "BATCH_SIZE": 5, "DB_PASSWORD": {"old": "x1", "new": "x2"}}},
                   {"key": "DB_PASSWORD", "old": "x3", "new": "x4"}])
    text = json.dumps(masked)
    assert not any(secret in text for secret in ("abc", "x1", "x2", "x3", "x4"))
    assert masked[0]["config"]["BATCH_SIZE"] == 5


@pytest.mark.parametrize("text", [
    "2026-12-23T04:00:00Z", "2026-12-23 04:00:00+05:30", "PKG9876543210", "commit e4f5a6b9876543210",
    "rows=500 queue_depth=4200", "password authentication failed for user", "max_tokens=500",
    "1766462400", "10.0.12.5:5432", "https://db.internal:5432/x",
])
def test_useful_text_not_masked(text):
    assert mask(text) == text


def test_masking_is_fast_on_hostile_text():
    started = time.perf_counter()
    mask("password" * 20_000)
    assert time.perf_counter() - started < 5


# ---------- Evidence ----------

def test_evidence_ids_increment_and_reset():
    records = [call_tool("run_sql", {"query": "DROP TABLE x"}) for _ in range(3)]
    assert [r["evidence_id"] for r in records] == ["E1", "E2", "E3"]
    assert set(records[0]) == {"evidence_id", "tool", "args", "result"}
    assert get_evidence("E2") == records[1]
    reset_evidence()
    assert get_evidence("E1") is None
    assert call_tool("run_sql", {"query": ""})["evidence_id"] == "E1"


def test_evidence_is_masked_and_cannot_be_edited():
    store = EvidenceStore()
    record = store.add("run_sql", {"query": "x = 'a@b.com'"}, ["password=hunter2"])
    assert "a@b.com" not in json.dumps(record) and "hunter2" not in json.dumps(record)
    record["result"].append("invented")
    assert len(store.get("E1")["result"]) == 1


def test_secret_at_cut_point_is_masked():
    record = EvidenceStore().add("run_sql", {}, ["x" * 1990 + " bob@example.com"])
    assert "bob" not in json.dumps(record)


# ---------- Registry ----------

def test_blocked_call_returns_error():
    record = call_tool("run_sql", {"query": "DELETE FROM shipments"})
    assert list(record["result"]) == ["error"] and "Blocked" in record["result"]["error"]


def test_crash_inside_a_tool_is_reported(monkeypatch):
    monkeypatch.setitem(FUNCTIONS, "run_sql", lambda query: 1 / 0)
    assert "ZeroDivisionError" in call_tool("run_sql", {"query": "SELECT 1"})["result"]["error"]


@pytest.mark.parametrize("name, args", [
    ("rm", {}), ("run_sql", {}), ("run_sql", {"query": 5}), ("run_sql", "not json"), ("run_sql", []),
    ("run_sql", {"query": "SELECT 1", "extra": "x"}),
    ("read_logs", {"service": "../../.env", "start_ts": "2026-12-23", "end_ts": "2026-12-24"}),
    ("read_logs", {"service": "etl", "start_ts": "yesterday", "end_ts": "2026-12-24"}),
    ("get_deploy_history", {"start_ts": "2026-12-24", "end_ts": "2026-12-23"}),
])
def test_bad_calls_return_errors(name, args):
    error = call_tool(name, args)["result"]["error"]
    assert error and "crashed" not in error


@pytest.mark.parametrize("provider", ["generic", "anthropic", "openai", "gemini"])
def test_schemas_cover_all_tools(provider):
    text = json.dumps(get_schemas(provider))
    assert all(name in text for name in FUNCTIONS)
