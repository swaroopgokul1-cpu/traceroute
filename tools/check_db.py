"""Check that the configured database user is safe:  python -m tools.check_db"""
from tools.db import check_read_only
from tools.errors import PlatformUnavailable, ToolError

if __name__ == "__main__":
    try:
        user, problems = check_read_only()
    except (PlatformUnavailable, ToolError) as exc:
        raise SystemExit(f"FAILED: {exc}")
    print(f"Connected as {user}")
    if problems:
        raise SystemExit("PROBLEMS: " + "; ".join(problems))
    print("OK: can read all 3 tables, cannot write")
