from tools.config import MAX_ROWS
from tools.db import fetch
from tools.masking import mask
from tools.sql_guard import guard_sql


def run_sql(query):
    """Run one read-only SELECT. Returns a list of rows (dicts)."""
    rows = fetch(guard_sql(query, MAX_ROWS + 1), max_rows=MAX_ROWS + 1)
    if len(rows) > MAX_ROWS:
        rows = rows[:MAX_ROWS] + [{
            "_notice": f"More than {MAX_ROWS} rows matched; only the first {MAX_ROWS} are shown. "
                       "Use COUNT/GROUP BY or a narrower filter."}]
    return mask(rows)
