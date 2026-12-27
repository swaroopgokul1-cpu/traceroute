"""Score the whole agent on random incidents, and write eval/results.md.

    python -m eval.run_eval --sample               try it on fake results: no Docker, no AI key
    python -m eval.run_eval --runs 3               3 secret random incidents, about 8 minutes each
    python -m eval.run_eval --all                  every kind of fault once
    python -m eval.run_eval --faults schema_change only the faults you name
    python -m eval.run_eval --report               write results.md again from the saved runs

For each incident: reset the platform, break something, wait for the alert, run the
agent, and only then open the true answer in eval/ground_truth/. The agent is given
nothing but the alert. Every run is kept, including the ones that go wrong. Add
--fresh to start a new list.

This resets the platform, so its data starts again each time.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from eval.live import read_answer
from eval.run import ROOT, START_TOLERANCE_MINUTES, score

RESULTS_JSON = ROOT / "eval" / "results.json"
RESULTS_MD = ROOT / "eval" / "results.md"
RUNS = ROOT / "traces" / "eval_runs"            # the agent's files for each run, not in Git
SAMPLE_MD = ROOT / "traces" / "eval_sample.md"  # fake results never go in eval/

# Other words for the same part of the system.
SAME_COMPONENT = {"db": ["db", "database", "postgres"],
                  "carrier_api": ["carrier_api", "carrier api", "carrier-api", "delivery partner"]}
HUB = re.compile(r"[A-Z]{3}-\d\d")
PLAN_PARTS = ("risks", "impact", "validation_approach", "rollback_plan")


# ---------- Measure one run ----------

def expected_answer(answer: dict[str, Any]) -> dict[str, Any]:
    """Turn the true answer into what score() compares with."""
    kind, component = answer["failure_class"], str(answer["affected_component"])
    classes = [kind]
    if kind == "infrastructure" and HUB.fullmatch(component):
        classes.append("upstream_source")       # a hub is outside the data platform
    if answer["fault"] == "schema_change":
        classes.append("config_change")         # the new format was switched on by a setting
    expected = {"is_real_incident": answer["is_real_incident"], "failure_class": classes}
    if answer["is_real_incident"]:
        expected["component"] = SAME_COMPONENT.get(component, [component])
        expected["start_ts"] = answer["start_ts"]
    return expected


def count_claims(diagnosis: dict[str, Any], trace: dict[str, Any]) -> tuple[int, int]:
    """Return (claims with real evidence, all claims).

    Claims are the root cause, each step of the causal chain and each timeline event.
    Evidence is real if every ID the claim cites came from a tool call that worked.
    """
    working = {event["evidence_id"] for event in trace["events"]
               if event["type"] == "tool_call" and event.get("status") != "error"}
    cited = [diagnosis["evidence_ids"]]
    cited += [step["evidence_ids"] for step in diagnosis["causal_chain"]]
    cited += [[event["evidence_id"]] for event in diagnosis["timeline"]]
    return sum(bool(ids) and set(ids) <= working for ids in cited), len(cited)


def _filled(value: Any) -> bool:
    """True if there is something in it, and no part of it is empty."""
    if isinstance(value, dict):
        return bool(value) and all(_filled(item) for item in value.values())
    if isinstance(value, list):
        return bool(value) and all(_filled(item) for item in value)
    return value is not None and str(value).strip() != ""


def missing_parts(recommendation: dict[str, Any] | None) -> list[str]:
    return [part for part in PLAN_PARTS if not _filled((recommendation or {}).get(part))]


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def measure(name: str, folder: Path, answer: dict[str, Any]) -> dict[str, Any]:
    """Compare the agent's saved files with the true answer."""
    diagnosis, usage = _read(folder / "diagnosis.json"), _read(folder / "usage.json")
    checks = score(diagnosis, expected_answer(answer))
    supported, claims = count_claims(diagnosis, _read(folder / "trace.json"))
    return {
        "name": name, "fault": answer["fault"], "error": None, "checks": checks,
        "detected": checks["verdict"],
        # The start time is reported separately, because it does not change the fix.
        "diagnosed": all(ok for check, ok in checks.items() if check != "start"),
        "true_class": answer["failure_class"], "given_class": diagnosis["failure_class"],
        "true_cause": answer["cause"], "given_cause": diagnosis["root_cause"],
        "confidence": diagnosis["confidence"], "claims": claims, "claims_supported": supported,
        "missing_parts": missing_parts(_read(folder / "recommendation.json")),
        "seconds": usage["time_taken_seconds"], "input_tokens": usage["input_tokens"],
        "output_tokens": usage["output_tokens"], "tool_calls": usage["tool_calls"],
        "llm_calls": usage["llm_calls"], "model": usage["model"],
        "prompt_version": usage["prompt_version"]}


def unfinished(name: str, answer: dict[str, Any], error: str) -> dict[str, Any]:
    """A run without a result. It counts as wrong, never as missing."""
    return {"name": name, "fault": answer["fault"], "error": error, "detected": False,
            "diagnosed": False, "true_class": answer["failure_class"], "true_cause": answer["cause"]}


# ---------- Write the report ----------

def _share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({part / whole:.0%})" if whole else "nothing to measure"


def _average(values: list[float], form: str = "{:,.0f}") -> str:
    return form.format(sum(values) / len(values)) if values else "none"


def _cell(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text)).replace("|", "/").strip()


def build_report(rows: list[dict[str, Any]], sample: bool = False) -> str:
    done = [row for row in rows if not row["error"]]
    right = [row["confidence"] for row in done if row["diagnosed"]]
    wrong = [row["confidence"] for row in done if not row["diagnosed"]]
    timed = [row for row in done if "start" in row["checks"]]
    real = [row for row in rows if row["true_class"] != "false_alarm"]
    calm = [row for row in rows if row["true_class"] == "false_alarm"]
    out = ["# Evaluation results", ""]
    if sample:
        out += ["> **FAKE SAMPLE DATA.** These numbers are invented to test the report. "
                "They say nothing about the agent.", ""]
    out += [f"{len(rows)} incidents. The agent was given only the alert, and the true answer was opened "
            "afterwards. Runs that did not finish count as wrong.", "",
            "| Measure | Result |", "|---|---|",
            f"| Detection accuracy (real incident or false alarm) | {_share(sum(r['detected'] for r in rows), len(rows))} |",
            f"| - real incidents recognised | {_share(sum(r['detected'] for r in real), len(real))} |",
            f"| - false alarms recognised | {_share(sum(r['detected'] for r in calm), len(calm))} |",
            f"| Diagnosis accuracy (also the right type and component) | {_share(sum(r['diagnosed'] for r in rows), len(rows))} |",
            f"| Start time within {START_TOLERANCE_MINUTES} minutes | {_share(sum(r['checks']['start'] for r in timed), len(timed))} |",
            f"| Claims with evidence | {_share(sum(r['claims_supported'] for r in done), sum(r['claims'] for r in done))} |",
            f"| Recommendations with risks, impact, validation and rollback | {_share(sum(not r['missing_parts'] for r in done), len(done))} |",
            f"| Average confidence when right | {_average(right, '{:.2f}')} |",
            f"| Average confidence when wrong | {_average(wrong, '{:.2f}')} |",
            f"| Average time | {_average([r['seconds'] for r in done])} seconds |",
            f"| Average tokens | {_average([r['input_tokens'] for r in done])} in, {_average([r['output_tokens'] for r in done])} out |",
            f"| Average tool calls | {_average([r['tool_calls'] for r in done], '{:.1f}')} |",
            f"| Runs that did not finish | {len(rows) - len(done)} |", "",
            "## Every run", "",
            "| Run | Fault | Detected | Diagnosed | Wrong | True type | Given type | Confidence | Evidence | Plan is missing | Seconds | Tokens | Tools |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        start = f"| {r['name']} | {r['fault']} | {'yes' if r['detected'] else 'NO'} | {'yes' if r['diagnosed'] else 'NO'} |"
        if r["error"]:
            out.append(f"{start} {_cell(r['error'])} | {r['true_class']} | | | | | | | |")
            continue
        failed = ", ".join(check for check, ok in r["checks"].items() if not ok) or "none"
        out.append(f"{start} {failed} | {r['true_class']} | {r['given_class']} | {r['confidence']:.2f} | "
                   f"{r['claims_supported']}/{r['claims']} | {', '.join(r['missing_parts']) or 'nothing'} | "
                   f"{r['seconds']:.0f} | {r['input_tokens'] + r['output_tokens']:,} | {r['tool_calls']} |")
    missed = [row for row in done if not row["diagnosed"]]
    if missed:
        out += ["", "## What it got wrong", ""]
        for r in missed:
            out += [f"- **{r['name']}** ({r['fault']})", f"  - True cause: {_cell(r['true_cause'])}",
                    f"  - Agent said: {_cell(r['given_cause'])}"]
    models = sorted({f"{r['model']}, prompts {r['prompt_version']}" for r in done})
    out += ["", "## How it is measured", "",
            "- **Detected:** the agent was right about whether it is a real incident.",
            "- **Diagnosed:** detected, and the failure type and the component are right too.",
            "- **Fair alternatives:** a hub outage may be called `infrastructure` or `upstream_source`, and "
            "`schema_change` may be called `data_quality` or `config_change`. All others need the exact type.",
            "- **Claims:** the root cause, each step of the causal chain and each timeline event. A claim has "
            "evidence if every ID it cites came from a tool call that worked. This shows that the evidence "
            "exists, not that the claim is true.",
            f"- **Model:** {'; '.join(models) or 'none'}", ""]
    return "\n".join(out)


def save(rows: list[dict[str, Any]]) -> None:
    RESULTS_JSON.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    RESULTS_MD.write_text(build_report(rows), encoding="utf-8")


def load_rows() -> list[dict[str, Any]]:
    rows = _read(RESULTS_JSON) or []
    if any("fault" not in row for row in rows):
        raise SystemExit("eval/results.json holds Level 1 results. Rename it to eval/results_level1.json first.")
    return rows


# ---------- Run real incidents ----------

def compose(*args: str, check: bool = True, quiet: bool = False) -> subprocess.CompletedProcess:
    """Run docker compose directly, because Windows has no make."""
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, check=check, text=True,
                          encoding="utf-8", errors="replace", stdout=subprocess.PIPE if quiet else None)


def platform(script: str, *args: str, **options: Any) -> subprocess.CompletedProcess:
    return compose("exec", "-T", "generator", "python", f"platform/{script}", *args, **options)


def reset() -> None:
    """The same steps as "make reset"."""
    services = compose("config", "--services", quiet=True).stdout.split()
    compose("stop", *[name for name in services if name != "db"])
    compose("run", "--rm", "-T", "generator", "python", "platform/reset.py")
    compose("up", "-d")
    platform("check.py", "--wait")


def all_faults() -> list[str]:
    """Ask the injector for its list, so new faults are included by themselves."""
    text = platform("inject_fault.py", check=False, quiet=True).stdout
    names = [name.strip() for name in text.partition("Choose one of:")[2].split(",")]
    faults = [name for name in names if name and name != "random"]
    if not faults:
        raise RuntimeError("the fault injector did not list any faults")
    return faults


def run_agent(alert: Path, out: Path, *extra: str) -> int:
    command = [sys.executable, "-m", "agent.run", "--alert", str(alert), "--out", str(out), *extra]
    if "--no-package" in (ROOT / "agent" / "run.py").read_text(encoding="utf-8"):
        command.append("--no-package")          # tests must not fill the approval list
    return subprocess.run(command, cwd=ROOT).returncode


def run_incident(fault: str, name: str) -> dict[str, Any]:
    reset()
    platform("inject_fault.py", fault)
    waiting = platform("wait_alert.py", check=False, quiet=True)
    if waiting.returncode:
        return unfinished(name, read_answer(), "no alert was raised")
    alert = ROOT / waiting.stdout.strip().splitlines()[-1]
    out = RUNS / name
    shutil.rmtree(out, ignore_errors=True)
    code = run_agent(alert, out)
    answer = read_answer()                      # opened only now
    print(f"True cause: {answer['fault']}: {answer['cause']}", flush=True)
    if code:
        return unfinished(name, answer, f"the agent stopped with exit code {code}")
    folder = next(path for path in out.iterdir() if path.is_dir())
    return measure(name, folder, answer)


def run_live(faults: list[str], rows: list[dict[str, Any]]) -> int:
    failed_in_a_row = 0
    for position, fault in enumerate(faults, 1):
        number = 1 + max((int(row["name"].split("-")[1]) for row in rows), default=0)
        name = f"run-{number:02d}"
        print(f"\n=== {name}: incident {position} of {len(faults)} ===", flush=True)
        row = run_incident(fault, name)
        rows.append(row)
        save(rows)                              # after each run, so stopping loses nothing
        print(f"{name}: detected {'yes' if row['detected'] else 'NO'}, "
              f"diagnosed {'yes' if row['diagnosed'] else 'NO'}" + (f" ({row['error']})" if row["error"] else ""))
        failed_in_a_row = failed_in_a_row + 1 if row["error"] else 0
        if failed_in_a_row == 2:
            print("\nStopped: two runs in a row did not finish. Check the messages above. The AI key "
                  "may have reached its daily limit.", file=sys.stderr)
            return 2
    return 0


# ---------- Fake results, to test the report ----------

def _fake_run(folder: Path, real: bool, kind: str, component: str, confidence: float,
              cites: str = "E1", rollback: bool = True) -> None:
    files = {
        "diagnosis.json": {
            "is_real_incident": real, "failure_class": kind, "affected_component": component,
            "incident_start_ts": "2026-12-27T10:02:00Z", "root_cause": f"Invented cause in {component}",
            "causal_chain": [{"claim": "Invented step", "evidence_ids": [cites]}],
            "confidence": confidence, "evidence_ids": ["E1"],
            "timeline": [{"ts": "2026-12-27T10:02:00Z", "event": "Invented event", "evidence_id": "E2"}]},
        "recommendation.json": {
            "risks": [{"risk": "Invented", "likelihood": "low", "mitigation": "Invented"}],
            "impact": {"affected_components": [component], "affected_hubs_or_packages": "not measured",
                       "expected_downtime": "none", "business_impact": "Invented"},
            "validation_approach": ["Invented check"], "rollback_plan": ["Invented step"] if rollback else []},
        "trace.json": {"events": [{"type": "tool_call", "evidence_id": "E1", "status": "ok"},
                                  {"type": "tool_call", "evidence_id": "E2", "status": "ok"},
                                  {"type": "tool_call", "evidence_id": "E3", "status": "error"}]},
        "usage.json": {"time_taken_seconds": 42.0, "input_tokens": 30000, "output_tokens": 2000,
                       "tool_calls": 9, "llm_calls": 5, "model": "fake-model", "prompt_version": "fake"}}
    folder.mkdir(parents=True)
    for name, data in files.items():
        (folder / name).write_text(json.dumps(data), encoding="utf-8")


def sample_rows() -> list[dict[str, Any]]:
    """Five invented runs, measured by the same code as real ones."""
    def answer(fault: str, kind: str, component: str) -> dict[str, Any]:
        return {"fault": fault, "is_real_incident": kind != "false_alarm", "failure_class": kind,
                "affected_component": component, "cause": "Invented true cause",
                "start_ts": "2026-12-27T10:00:00Z"}
    cases = [
        (answer("bad_sql_in_etl", "code_regression", "etl"), (True, "code_regression", "etl job", 0.95)),
        (answer("storage_latency", "infrastructure", "db"), (True, "infrastructure", "PostgreSQL database", 0.85)),
        (answer("false_alarm", "false_alarm", "none"), (False, "false_alarm", "none", 0.90)),
        # A wrong type, a claim that cites a failed tool call, and a plan without a rollback
        (answer("stuck_ingestion", "config_change", "ingestion"),
         (True, "demand_change", "ingestion", 0.55, "E3", False))]
    rows = []
    with tempfile.TemporaryDirectory() as temporary:
        for number, (truth, given) in enumerate(cases, 1):
            folder = Path(temporary) / str(number)
            _fake_run(folder, *given)
            rows.append(measure(f"run-{number:02d}", folder, truth))
    rows.append(unfinished("run-05", answer("schema_change", "data_quality", "generator"),
                           "the agent stopped with exit code 3"))
    return rows


# ---------- Command line ----------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score the agent on random incidents.")
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--runs", type=int, default=3, help="how many secret random incidents (default 3)")
    what.add_argument("--all", action="store_true", help="every kind of fault once")
    what.add_argument("--faults", nargs="+", help="only these faults")
    what.add_argument("--sample", action="store_true", help="fake results: no Docker, no AI key")
    what.add_argument("--report", action="store_true", help="write results.md again from the saved runs")
    parser.add_argument("--fresh", action="store_true", help="forget the saved runs and start a new list")
    args = parser.parse_args(argv)

    if args.sample:
        report = build_report(sample_rows(), sample=True)
        SAMPLE_MD.parent.mkdir(exist_ok=True)
        SAMPLE_MD.write_text(report, encoding="utf-8")
        print(report + f"\nSaved in {SAMPLE_MD.relative_to(ROOT).as_posix()}")
        return 0
    if args.report:
        save(load_rows())
        print("Wrote eval/results.md")
        return 0
    if args.runs < 1:
        parser.error("--runs must be 1 or more")
    rows = [] if args.fresh else load_rows()
    try:
        compose("up", "-d", "--build")
        faults = ["random"] * args.runs
        if args.all or args.faults:
            known = all_faults()
            faults = args.faults or known
            unknown = [name for name in faults if name not in known]
            if unknown:
                print(f"Unknown fault: {', '.join(unknown)}. Choose from: {', '.join(known)}", file=sys.stderr)
                return 2
        print(f"{len(faults)} incidents, about {8 * len(faults)} minutes in total.", flush=True)
        code = run_live(faults, rows)
    except (subprocess.CalledProcessError, OSError, RuntimeError) as error:
        print(f"ERROR: the platform could not run: {error}. Is Docker Desktop open?", file=sys.stderr)
        return 2
    print("\nDone. The report is in eval/results.md")
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")    # some Windows consoles are not UTF-8
    sys.exit(main())
