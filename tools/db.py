"""Read-only PostgreSQL access as agent_reader.

Check a setup with:  python -m tools.check_db
"""
import math
from datetime import date, datetime, timedelta
from decimal import Decimal

import psycopg

from tools.config import STATEMENT_TIMEOUT_MS, setting
from tools.errors import PlatformUnavailable, ToolError
from tools.timeutil import to_iso


def connect():
    password = setting("AGENT_DB_PASSWORD")
    if not password:
        raise ToolError("AGENT_DB_PASSWORD is not set. Add it to .env (see tools/HANDOFF.md).")
    host = setting("DB_HOST", "127.0.0.1")
    if host == "localhost":
        host = "127.0.0.1"      # on Windows, "localhost" adds about 2 s per call
    try:
        conn = psycopg.connect(
            host=host,
            port=setting("DB_PORT", "5433"),
            dbname=setting("DB_NAME", "traceroute"),
            user=setting("AGENT_DB_USER", "agent_reader"),
            password=password,
            connect_timeout=5,
            options=(
                "-c default_transaction_read_only=on "
                f"-c statement_timeout={STATEMENT_TIMEOUT_MS} -c timezone=UTC"
            ),
        )
    except psycopg.OperationalError as exc:
        raise PlatformUnavailable(f"Cannot connect to the database: {exc}") from exc
    conn.read_only = True
    return conn


def _plain(value):
    """Convert a database value to something json.dumps accepts."""
    if isinstance(value, datetime):
        return to_iso(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    if isinstance(value, Decimal):
        value = int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    return str(value)


def _unique(names):
    """count, count -> count, count_2, so no column is silently lost."""
    result = []
    for name in names:
        candidate, n = name, 2
        while candidate in result:
            candidate, n = f"{name}_{n}", n + 1
        result.append(candidate)
    return result


def fetch(query, params=None, max_rows=None):
    """Run one statement in a read-only transaction. Returns a list of dicts."""
    conn = connect()
    try:
        # prepare=True makes PostgreSQL itself refuse several statements at once.
        cur = conn.execute(query, params, prepare=True)
        rows = cur.fetchall() if max_rows is None else cur.fetchmany(max_rows)
        names = _unique([col.name for col in cur.description])
        return [dict(zip(names, map(_plain, row))) for row in rows]
    except psycopg.errors.QueryCanceled as exc:
        raise ToolError(
            f"Query took longer than {STATEMENT_TIMEOUT_MS / 1000:g}s. Narrow the time range."
        ) from exc
    except psycopg.OperationalError as exc:
        raise PlatformUnavailable(f"Database error: {exc}") from exc
    except psycopg.Error as exc:
        raise ToolError(f"Query failed: {exc}") from exc
    finally:
        conn.close()


def check_read_only():
    """Return (user, problems). An empty problems list means it is safe."""
    row = fetch("SELECT current_user::text AS usr, rolsuper FROM pg_roles WHERE rolname = current_user")[0]
    problems = ["user is a superuser"] if row["rolsuper"] else []
    for table in ("scan_events", "shipments", "etl_runs"):
        for priv, wanted in (("SELECT", True), ("INSERT", False), ("UPDATE", False),
                             ("DELETE", False), ("TRUNCATE", False)):
            has = fetch("SELECT has_table_privilege(%s, %s) AS ok", (table, priv))[0]["ok"]
            if has != wanted:
                problems.append(f"{'can' if has else 'cannot'} {priv} on {table}")
    return row["usr"], problems
