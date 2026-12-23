"""Allow exactly one SELECT (or WITH ... SELECT) and cap its rows.

This is one of four layers. The others are the agent_reader role (SELECT
grants only), the read-only transaction, and prepared execution (one
statement per call). See tools/db.py.
"""
import re

import sqlparse
from sqlparse import tokens as T

from tools.config import MAX_ROWS
from tools.errors import ToolError

MAX_QUERY_CHARS = 10_000

BLOCKED_WORDS = {
    "INSERT", "UPDATE", "DELETE", "MERGE", "DROP", "ALTER", "TRUNCATE", "GRANT",
    "REVOKE", "COPY", "CREATE", "INTO", "CALL", "EXECUTE", "VACUUM",
}

# Functions that sleep, touch files, change settings or run SQL from a string.
# pg_ also covers the system catalogs, which the agent has no reason to read.
BLOCKED_NAMES = re.compile(
    r"^(pg_\w*|lo_\w*|dblink\w*|set_config|nextval|setval|"
    r"(query|table|cursor|schema|database)_to_xml\w*)$", re.IGNORECASE)

# Syntax that sqlparse and PostgreSQL read differently, so text could be hidden.
AMBIGUOUS = re.compile(r"""\\['"]|\$\w*\$|`|\x00|\bu&['"]""", re.IGNORECASE)


class SQLGuardError(ToolError):
    pass


def check_sql(query):
    """Return the cleaned query, or raise SQLGuardError saying what to fix."""
    if not isinstance(query, str) or not query.strip():
        raise SQLGuardError("Blocked: the query is empty.")
    if len(query) > MAX_QUERY_CHARS:
        raise SQLGuardError(f"Blocked: the query is longer than {MAX_QUERY_CHARS} characters.")
    if AMBIGUOUS.search(query):
        raise SQLGuardError(
            "Blocked: dollar quotes, backticks, U& strings and backslash-quotes are not allowed.")

    query = query.strip()
    if query.endswith(";"):
        query = query[:-1].rstrip()

    try:
        tokens = [tok for stmt in sqlparse.parse(query) for tok in stmt.flatten()]
    except (sqlparse.exceptions.SQLParseError, RecursionError):
        raise SQLGuardError("Blocked: the query could not be parsed.") from None

    first_word, depth = None, 0
    for tok in tokens:
        if tok.is_whitespace:
            continue
        if tok.ttype in T.Literal.String.Single:
            continue                               # 'text' is only data
        text = tok.value
        if tok.ttype in T.Comment:
            raise SQLGuardError("Blocked: comments are not allowed. Remove them and retry.")
        quoted_name = tok.ttype in T.Literal.String.Symbol
        if not quoted_name:
            if "--" in text or "/*" in text:
                raise SQLGuardError("Blocked: comments are not allowed. Remove them and retry.")
            if ";" in text:
                raise SQLGuardError("Blocked: only one statement per call.")
            for char in text:
                depth += (char == "(") - (char == ")")
                if depth < 0:
                    raise SQLGuardError("Blocked: unbalanced parentheses.")
        words = re.findall(r"\w+", text)
        if first_word is None:
            first_word = words[0].upper() if words else text
            if quoted_name or first_word not in ("SELECT", "WITH"):
                raise SQLGuardError(
                    f"Blocked: the query must start with SELECT or WITH, not {first_word[:30]!r}.")
        for word in words:
            if not quoted_name and word.upper() in BLOCKED_WORDS:
                raise SQLGuardError(f"Blocked: {word.upper()} is not allowed. Access is read-only.")
            if BLOCKED_NAMES.match(word):
                raise SQLGuardError(f"Blocked: {word} is not allowed.")
    if first_word is None:
        raise SQLGuardError("Blocked: the query is empty.")
    if depth:
        raise SQLGuardError("Blocked: unbalanced parentheses.")
    return query


def guard_sql(query, max_rows=MAX_ROWS):
    """Check the query, then wrap it so the database stops at max_rows."""
    return f"SELECT * FROM (\n{check_sql(query)}\n) AS guarded LIMIT {int(max_rows)}"
