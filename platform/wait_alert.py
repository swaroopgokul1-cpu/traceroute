"""Waits for the newest alert and prints its path. Used by 'make demo'."""
import sys
import time

from common import ALERTS

if __name__ == "__main__":
    deadline = time.time() + 720
    print("Waiting for an alert (usually 2 to 8 minutes)...", file=sys.stderr, flush=True)
    while time.time() < deadline:
        found = sorted(ALERTS.glob("ALT-*.json"))
        if found:
            print(f"alerts/{found[-1].name}")
            sys.exit(0)
        time.sleep(2)
    print("No alert after 12 minutes. Run 'make check'.", file=sys.stderr)
    sys.exit(1)
