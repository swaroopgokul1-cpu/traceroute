"""Level 1 scoring on real faults. For Level 2 use eval.run_eval.

    python -m eval.live                       all six faults, about 6 to 8 minutes each
    python -m eval.live stuck_ingestion       only the faults you name
    python -m eval.live random                a secret one, revealed after the diagnosis

For each fault: reset the platform, break it, wait for the alert, run the agent,
then compare its diagnosis with the injector's answer. The agent is given only
the alert. Every run is added to eval/results_level1.md, including failed ones.
"""
from __future__ import annotations

import json
import subprocess
import sys

from eval.run import ROOT, run_case, write_results

# The true answer to the injected fault. Only this scorer may read it, never the agent.
# The second path is the old place. Remove it once Gokul stops writing there.
ANSWER_FILES = [ROOT / "eval" / "ground_truth" / "current.json",
                ROOT / "platform" / ".runtime" / "answer.json"]
RESULTS = ROOT / "eval" / "results_level1.json"
FAULTS = ["bad_sql_in_etl", "stuck_ingestion", "real_hub_outage", "false_alarm",
          "schema_change", "prompt_injection_in_logs"]

# Classes that are also fair for the same cause. Fixed before any live run.
ALSO_FAIR = {"infrastructure": ["upstream_source"],   # a hub is outside the data platform
             "data_quality": ["config_change"]}       # the format change was also a setting


def make(*args: str) -> None:
    subprocess.run(["make", *args], cwd=ROOT, check=True)


def wait_for_alert() -> str:
    done = subprocess.run(["docker", "compose", "exec", "-T", "generator", "python",
                           "platform/wait_alert.py"], cwd=ROOT, check=True,
                          stdout=subprocess.PIPE, text=True)
    return done.stdout.strip().splitlines()[-1]


def read_answer() -> dict:
    """Read the newest answer file, so a leftover from an earlier fault is never used."""
    found = [path for path in ANSWER_FILES if path.is_file()]
    if not found:
        raise FileNotFoundError("no answer file found in eval/ground_truth/ or platform/.runtime/")
    newest = max(found, key=lambda path: path.stat().st_mtime)
    return json.loads(newest.read_text(encoding="utf-8"))


def run_fault(fault: str, number: int) -> dict:
    make("reset")
    make("inject", f"FAULT={fault}")
    alert = wait_for_alert()
    answer = read_answer()
    kind = answer["failure_class"]
    expected = {"is_real_incident": answer["is_real_incident"],
                "failure_class": [kind, *ALSO_FAIR.get(kind, [])]}
    if answer["is_real_incident"]:
        expected.update(component=[answer["affected_component"]], start_ts=answer["start_ts"])
    row = run_case({"name": f"{fault}-{number}", "alert": alert, "expected": expected})
    print(f"True cause: {answer['fault']}: {answer['cause']} (from {answer['start_ts']})", flush=True)
    return row


def main() -> int:
    chosen = sys.argv[1:] or FAULTS
    unknown = [name for name in chosen if name not in [*FAULTS, "random"]]
    if unknown:
        print(f"Unknown fault: {', '.join(unknown)}. Choose from: {', '.join([*FAULTS, 'random'])}")
        return 2
    rows = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.is_file() else []
    new = []
    for fault in chosen:
        number = 1 + sum(row["name"].rsplit("-", 1)[0] == fault for row in rows)
        try:
            row = run_fault(fault, number)
        except (subprocess.CalledProcessError, OSError) as error:
            print(f"ERROR: could not test {fault}: {error}", file=sys.stderr)
            return 2
        new.append(row)
        rows.append(row)
        write_results(rows)          # saved after each fault, so a stop loses nothing
    return 0 if all(row["passed"] for row in new) else 1


if __name__ == "__main__":
    sys.exit(main())
