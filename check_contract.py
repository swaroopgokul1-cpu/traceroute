"""Check that each part of TraceRoute follows CONTRACT.md.

Run from the repo root:
    python3 check_contract.py a      (platform)
    python3 check_contract.py b      (tools)
    python3 check_contract.py c      (agent and eval)
    python3 check_contract.py all    (everything)

It only reads files. It never runs the project's code, and it needs no packages.
PASS = fine, WARN = look at it, FAIL = must be fixed.
"""
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVICES = ("generator", "ingestion", "etl")
METRICS = ("on_time_rate", "scan_volume", "ingestion_lag_seconds", "etl_error_count")
LOG_KEYS = {"ts", "service", "level", "message"}
DEPLOY_KEYS = {"ts", "service", "commit", "author", "message", "config_change"}
ALERT_KEYS = {"alert_id", "ts", "metric", "value", "baseline", "message"}
DIAGNOSIS_KEYS = {
    "incident_id", "is_real_incident", "failure_class", "severity",
    "affected_component", "incident_start_ts", "root_cause", "causal_chain",
    "confidence", "evidence_ids", "missing_evidence", "timeline",
}
FAILURE_CLASSES = {
    "data_delay", "data_loss", "data_quality", "code_regression", "config_change",
    "infrastructure", "upstream_source", "demand_change", "false_alarm", "unknown",
}
SEVERITIES = {"none", "low", "medium", "high", "critical"}
TOOL_FUNCTIONS = {
    "run_sql": ["query"],
    "read_logs": ["service", "start_ts", "end_ts", "level"],
    "get_metric": ["name", "start_ts", "end_ts"],
    "get_deploy_history": ["start_ts", "end_ts"],
    "call_tool": ["name", "args"],
    "reset_evidence": [],
}
SECRET_PATTERNS = {
    "Google API key": r"AIza[0-9A-Za-z_\-]{35}",
    "Anthropic API key": r"sk-ant-[0-9A-Za-z_\-]{20,}",
    "GitHub token": r"gh[pousr]_[0-9A-Za-z]{36}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
}

counts = {"PASS": 0, "WARN": 0, "FAIL": 0}


def report(status, message):
    counts[status] += 1
    print(f"  {status}  {message}")


def check(ok, message, problem="", level="FAIL"):
    if ok:
        report("PASS", message)
    else:
        report(level, f"{message}: {problem}" if problem else message)
    return ok


def read(path):
    return path.read_text(encoding="utf-8", errors="replace")


def need_file(relative):
    return check((ROOT / relative).is_file(), f"{relative} exists", "file is missing")


def functions_in(folder):
    """Return {function name: [argument names]} for top-level functions in a folder."""
    found = {}
    for path in sorted((ROOT / folder).rglob("*.py")):
        if "test" in path.name:
            continue
        try:
            tree = ast.parse(read(path))
        except SyntaxError as error:
            report("FAIL", f"{path.relative_to(ROOT)} has a syntax error on line {error.lineno}")
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found[node.name] = [arg.arg for arg in node.args.args]
    return found


def check_json_lines(relative, keys):
    path = ROOT / relative
    if not path.is_file():
        report("WARN", f"{relative} not found yet (start the platform first)")
        return
    lines = [line for line in read(path).splitlines() if line.strip()]
    if not lines:
        report("WARN", f"{relative} is empty")
        return
    for number, line in enumerate(lines, 1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            report("FAIL", f"{relative} line {number} is not valid JSON")
            return
        missing = keys - set(row) if isinstance(row, dict) else keys
        if missing:
            report("FAIL", f"{relative} line {number} is missing {sorted(missing)}")
            return
    report("PASS", f"{relative} has the right format ({len(lines)} lines)")


def check_common():
    print("\nShared rules")
    need_file("CONTRACT.md")
    need_file(".env.example")
    check(not (ROOT / "platform/__init__.py").exists(),
          "platform/__init__.py does not exist", "delete it, it breaks Python")
    result = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        report("WARN", "could not list Git files, so secrets were not checked")
        return
    tracked = result.stdout.splitlines()
    check(".env" not in tracked, ".env is not in Git", "run: git rm --cached .env")
    leaks = []
    for name in tracked:
        path = ROOT / name
        if path.is_file() and path.stat().st_size < 2_000_000:
            text = read(path)
            leaks += [f"{label} in {name}" for label, pattern in SECRET_PATTERNS.items()
                      if re.search(pattern, text)]
    check(not leaks, "no API keys in tracked files", "; ".join(leaks))


def check_a():
    print("\nPart A: platform")
    for name in ("docker-compose.yml", "Makefile", "requirements.txt", "platform/inject.py"):
        need_file(name)
    makefile = ROOT / "Makefile"
    if makefile.is_file():
        targets = set(re.findall(r"^([A-Za-z_-]+)\s*:", read(makefile), re.M))
        missing = {"up", "demo", "inject", "eval", "down"} - targets
        check(not missing, "Makefile has all five commands", f"missing {sorted(missing)}")
    source = "\n".join(read(p) for p in (ROOT / "platform").rglob("*")
                       if p.is_file() and p.suffix in {".py", ".sql", ".sh"})
    for word in ("scan_events", "shipments", "etl_runs", "agent_reader"):
        check(word in source, f"platform code mentions {word}", "not found")
    if not (ROOT / "platform/deploys.json").is_file():
        report("WARN", "platform/deploys.json not found yet (start the platform first)")
    else:
        try:
            rows = json.loads(read(ROOT / "platform/deploys.json"))
        except json.JSONDecodeError:
            report("FAIL", "platform/deploys.json is not valid JSON")
        else:
            good = isinstance(rows, list) and all(
                isinstance(row, dict) and DEPLOY_KEYS <= set(row) for row in rows)
            check(good, "platform/deploys.json has the right format",
                  f"needs a list with {sorted(DEPLOY_KEYS)}")
    for service in SERVICES:
        check_json_lines(f"logs/{service}.log", LOG_KEYS)
    check_json_lines("logs/alerts.jsonl", ALERT_KEYS)


def check_b():
    print("\nPart B: tools")
    need_file("tools/__init__.py")
    found = functions_in("tools")
    for name, wanted in TOOL_FUNCTIONS.items():
        if check(name in found, f"tools has {name}()", "function is missing"):
            check(found[name][:len(wanted)] == wanted, f"{name}() has the right arguments",
                  f"expected {wanted}, found {found[name]}")
    init = ROOT / "tools/__init__.py"
    if init.is_file():
        text = read(init)
        for name in ("call_tool", "reset_evidence"):
            check(name in text, f"tools/__init__.py provides {name}", "import it there")
    source = "\n".join(read(p) for p in (ROOT / "tools").rglob("*.py") if "test" not in p.name)
    check("AGENT_DB_USER" in source, "tools connect as the read-only user",
          "AGENT_DB_USER is not used")
    check("APP_DB_USER" not in source and "app_writer" not in source,
          "tools never use the writer account", "remove app_writer / APP_DB_USER")
    missing = [name for name in METRICS if name not in source]
    check(not missing, "all four metrics are supported", f"missing {missing}")


def check_diagnosis(path):
    name = path.relative_to(ROOT)
    try:
        data = json.loads(read(path))
    except json.JSONDecodeError:
        report("FAIL", f"{name} is not valid JSON")
        return
    if not isinstance(data, dict):
        report("FAIL", f"{name} must be one JSON object")
        return
    problems = []
    missing = DIAGNOSIS_KEYS - set(data)
    if missing:
        problems.append(f"missing {sorted(missing)}")
    if data.get("failure_class") not in FAILURE_CLASSES:
        problems.append(f"failure_class {data.get('failure_class')!r} is not allowed")
    if data.get("severity") not in SEVERITIES:
        problems.append(f"severity {data.get('severity')!r} is not allowed")
    confidence = data.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) \
            or not 0 <= confidence <= 1:
        problems.append("confidence must be a number from 0 to 1")
    for key in ("causal_chain", "evidence_ids", "missing_evidence", "timeline"):
        if not isinstance(data.get(key), list):
            problems.append(f"{key} must be a list")
    if data.get("evidence_ids") == []:
        problems.append("evidence_ids is empty")
    check(not problems, f"{name} follows the contract", "; ".join(problems))


def check_c():
    print("\nPart C: agent and eval")
    for name in ("agent/__init__.py", "agent/llm.py", "agent/run.py",
                 "eval/__init__.py", "eval/run.py"):
        need_file(name)
    found = functions_in("agent")
    if check("ask" in found, "agent has ask()", "function is missing"):
        check(len(found["ask"]) >= 2, "ask() takes a system prompt and a user prompt",
              f"found {found['ask']}")
    source = "\n".join(read(p) for p in (ROOT / "agent").rglob("*.py") if "test" not in p.name)
    check("call_tool" in source, "agent uses call_tool", "not found")
    check("reset_evidence" in source, "agent uses reset_evidence", "not found")
    prompts = [p for p in (ROOT / "prompts").rglob("*")
               if p.is_file() and p.name != ".gitkeep" and p.stat().st_size > 0]
    check(prompts, f"prompts/ has {len(prompts)} files", "no prompts found")
    diagnoses = sorted((ROOT / "traces").glob("*/diagnosis.json"))
    if not diagnoses:
        report("WARN", "no traces/<incident_id>/diagnosis.json yet (run the agent first)")
    for path in diagnoses:
        check_diagnosis(path)


def main():
    parts = {"a": [check_a], "b": [check_b], "c": [check_c], "all": [check_a, check_b, check_c]}
    choice = sys.argv[1].lower() if len(sys.argv) == 2 else ""
    if choice not in parts:
        print("Usage: python3 check_contract.py a|b|c|all")
        return 2
    check_common()
    for run in parts[choice]:
        run()
    print(f"\n{counts['PASS']} passed, {counts['WARN']} warnings, {counts['FAIL']} failed")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
