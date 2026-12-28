"""Entry point: python -m agent.run --alert path/to/alert.json [--stub]

After a human sends a package back, add: --reviewer-comment "<text>" --previous <package.json>
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# The only two lines that choose the tools. --stub uses the first.
STUB_TOOLS_MODULE = "agent.tools_stub"
REAL_TOOLS_MODULE = "tools"
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent


def fail(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 2


def load_alert(path: Path, parse_ts: Any) -> dict[str, Any]:
    alert = json.loads(path.read_bytes())  # detects UTF-8 and the UTF-16 that PowerShell writes
    if not isinstance(alert, dict):
        raise ValueError("the alert file must contain one JSON object")
    missing = [k for k in ("alert_id", "ts", "metric", "value", "baseline", "message") if k not in alert]
    if missing:
        raise ValueError(f"alert is missing: {', '.join(missing)}")
    if not str(alert["alert_id"]).strip():
        raise ValueError("alert_id is empty")
    if parse_ts(alert["ts"]) is None:
        raise ValueError(f"alert ts is not ISO 8601: {alert['ts']!r}")
    return alert


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Investigate one alert, read-only.")
    parser.add_argument("--alert", required=True, type=Path, help="path to the alert JSON file")
    parser.add_argument("--stub", action="store_true", help="use fake tools (no Docker needed)")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "traces", help="output folder")
    parser.add_argument("--reviewer-comment", help="what a human reviewer wants looked at again")
    parser.add_argument("--previous", type=Path, help="the approval package that was sent back")
    parser.add_argument("--no-package", action="store_true",
                        help="for automated tests only: do not create an approval package")
    args = parser.parse_args(argv)

    if (REPO_ROOT / "platform" / "__init__.py").exists():
        return fail("Delete platform/__init__.py. It hides Python's own 'platform' module "
                    "and breaks installed libraries.")
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    try:
        from dotenv import load_dotenv

        from .contract import DATA_TOOLS, dumps, load_prompt, parse_failure_classes, parse_ts
        from .llm import LLMError, create_llm
        from .handover import HandoverError, hand_over
        from .loop import Investigation
        from .recorder import Recorder
        from .report import build_report
        from .rerun import build_rerun_prompt, describe_changes, load_previous
        from .toolbox import Toolbox, ToolboxError
    except ImportError as exc:
        return fail(f"{exc}. Run: pip install -r agent/requirements.txt")

    load_dotenv(REPO_ROOT / ".env")
    try:
        alert = load_alert(args.alert, parse_ts)
        prompts = {n: load_prompt(n) for n in ("system.md", "kickoff.md", "recommend.md", "rerun.md")}
        classes, benign = parse_failure_classes(prompts["system.md"])
        # alert_id becomes a folder name, so allow only safe characters.
        incident_id = "INC-" + re.sub(r"[^A-Za-z0-9_-]", "_", str(alert["alert_id"]))[:80]
        comment = (args.reviewer_comment or "").strip()
        if args.previous and not comment:
            raise ValueError("--previous needs --reviewer-comment, so the agent knows what to look at again")
        previous = load_previous(args.previous, incident_id) if args.previous else None
        if previous and (previous.get("usage") or {}).get("tools_module") == STUB_TOOLS_MODULE:
            args.stub = True        # the first run used fake data, so the second must too
        toolbox = Toolbox(STUB_TOOLS_MODULE if args.stub else REAL_TOOLS_MODULE)
        llm = create_llm()
    except (ImportError, OSError, ValueError, ToolboxError, LLMError) as exc:
        return fail(str(exc))

    rerun_prompt = build_rerun_prompt(prompts["rerun.md"], comment, previous) if comment else ""
    rerun = {"previous_version": previous.get("version") if previous else None,
             "reviewer_comment": comment} if comment else None
    recorder = Recorder(args.out / incident_id, incident_id, alert, llm.provider, llm.model, llm.effort,
                        llm.sdk_version, toolbox.module_name, prompts, rerun)
    if comment:
        print(f"A reviewer sent this back: {comment}")
    print(f"Investigating {incident_id} with {llm.model} and {toolbox.module_name} ...", flush=True)
    waiting = [n for n in DATA_TOOLS if n not in toolbox.available]
    if waiting:
        print(f"Note: not merged yet, so not used: {', '.join(waiting)}")
    outcome = Investigation(incident_id, alert, toolbox, llm, recorder, prompts["system.md"],
                            prompts["kickoff.md"], prompts["recommend.md"], classes, benign,
                            rerun_prompt).run()

    result, usage = outcome.verification, recorder.usage()
    changes = None
    if comment:
        changes = describe_changes(comment, outcome.response_to_reviewer, previous,
                                   result.diagnosis, outcome.recommendation)
        recorder.write("changes.json", dumps(changes, indent=2))
        # The reviewer reads the package, so the answer must be in it.
        outcome.recommendation["summary"] += f" Answer to the reviewer: {outcome.response_to_reviewer}"
    recorder.write("diagnosis.json", dumps(result.diagnosis, indent=2))
    recorder.write("recommendation.json", dumps(outcome.recommendation, indent=2))
    recorder.write("verification.json", dumps(
        {**result.summary(), "recommendation_check": outcome.plan_check}, indent=2))
    recorder.write("report.md", build_report(alert, outcome, toolbox.evidence, usage, changes))

    d = result.diagnosis
    print(f"Result:      {result.status} (confidence {d['confidence']:.2f})")
    print(f"Incident:    {'real' if d['is_real_incident'] else 'not an incident'}, "
          f"{d['failure_class']}, severity {d['severity']}")
    print(f"Root cause:  {d['root_cause']}")
    print(f"Suggestion:  {outcome.recommendation['summary']}")
    print(f"             ({len(outcome.recommendation['proposed_actions'])} steps for a human to review. "
          "Nothing has been changed.)")
    if changes:
        fields = ", ".join(c["field"] for c in changes["differences"]) or "nothing"
        print(f"Changed:     {fields}")
    check = outcome.plan_check
    print(f"Plan check:  {check['status']}" + (f" ({'; '.join(check['problems'])})" if check["problems"] else ""))
    print(f"Usage:       {usage['tool_calls']} tool calls, {usage['input_tokens']} tokens in, "
          f"{usage['output_tokens']} out, {usage['time_taken_seconds']} s")
    print(f"Files:       {recorder.folder}")
    if outcome.llm_failed:
        # An unfinished run must not replace a finished package, so nothing is handed over.
        print(f"No approval package was created, because the AI did not finish.\n"
              f"ERROR: {outcome.stop_reason}", file=sys.stderr)
        return 3
    if args.no_package:
        return 0

    # Last step. trace.json and usage.json are already saved and do not change after this.
    try:
        package, is_stub = hand_over(incident_id, result.diagnosis, outcome.recommendation,
                                     recorder.folder, usage)
    except HandoverError as exc:
        print(f"ERROR: the approval package was not created: {exc}", file=sys.stderr)
        return 4
    print(f"Package:     {package['package_id']}, status {package['status']}"
          + (" (made by the stub, approval/ is not merged yet)" if is_stub else ""))
    print("STOPPED. A human must now approve, reject or send back this plan. Nothing has been changed.")
    return 0


if __name__ == "__main__":
    # Windows consoles may not be UTF-8; never crash on printing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    sys.exit(main())
