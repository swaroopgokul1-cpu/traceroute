"""Records a human decision on an approval package.

    python -m approval.decide --incident <id> --decision approve|reject|send_back
                              --reviewer <name> --comment "<text>"

approve    only writes down "approved for a human to apply manually"
reject     writes it down and closes the package
send_back  writes it down, then asks the agent to look again (creates version + 1)

No decision ever applies a fix. This file only updates the package's own two text files.
"""
from __future__ import annotations

import argparse
import sys
from typing import Any

from approval.package import load, save, utc_now
from approval.rerun import rerun_agent
from tools.masking import mask

NEW_STATUS = {"approve": "approved", "reject": "rejected", "send_back": "sent_back"}
NOT_A_PERSON = {"agent", "ai", "ai agent", "assistant", "auto", "bot", "claude", "gemini", "llm",
                "model", "system", "traceroute", "traceroute agent"}


class DecisionError(Exception):
    """The decision was refused. The message says why, in plain words."""


def decide(incident_id: str, decision: str, reviewer: str, comment: str = "",
           version: int | None = None) -> dict[str, Any]:
    """Record one decision and return the updated package.

    The dashboard passes the version on the screen, so nobody can approve a version they
    have not seen.
    """
    reviewer, comment = " ".join((reviewer or "").split()), (comment or "").strip()
    if decision not in NEW_STATUS:
        raise DecisionError(f"The decision must be one of: {', '.join(NEW_STATUS)}.")
    if not reviewer:
        raise DecisionError("A reviewer name is required. Only a person can decide.")
    if reviewer.lower() in NOT_A_PERSON:
        raise DecisionError(f"'{reviewer}' is not a person. The agent cannot review its own work.")
    if decision == "send_back" and not comment:
        raise DecisionError("Please add a comment, so the agent knows what to look at again.")

    try:
        package = load(incident_id)
    except ValueError as error:
        raise DecisionError(str(error)) from error
    if package is None:
        raise DecisionError(f"There is no approval package for {incident_id}.")
    if version is not None and version != package["version"]:
        raise DecisionError(f"This package is now version {package['version']}. "
                            "Please read the new version first.")
    # A sent-back package may be sent back again, in case the agent's second run failed.
    retry = package["status"] == "sent_back" and decision == "send_back"
    if package["status"] != "pending" and not retry:
        raise DecisionError(f"This package is already {package['status'].replace('_', ' ')}.")

    package["status"] = NEW_STATUS[decision]
    package["history"].append({"ts": utc_now(), "reviewer": reviewer, "decision": decision,
                               "comment": mask(comment)})
    save(package)
    return package


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record a human decision. Nothing is ever applied.")
    parser.add_argument("--incident", required=True, help="for example INC-ALT-20261224-081823")
    parser.add_argument("--decision", required=True, choices=list(NEW_STATUS))
    parser.add_argument("--reviewer", required=True, help="your own name")
    parser.add_argument("--comment", default="", help="required for send_back")
    args = parser.parse_args(argv)

    try:
        package = decide(args.incident, args.decision, args.reviewer, args.comment)
    except DecisionError as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2
    last = package["history"][-1]
    print(f"Recorded: {last['decision']} by {last['reviewer']} on {package['package_id']}")

    if args.decision == "approve":
        print("Approved for a human to apply manually. Nothing was changed.")
    elif args.decision == "reject":
        print("Rejected and closed. Nothing was changed.")
    else:
        print("Asking the agent to look again ...", flush=True)
        try:
            new = rerun_agent(package, last["comment"])
        except RuntimeError as error:
            print(f"ERROR: {error}\nYour comment is saved. Run the same command to try again.",
                  file=sys.stderr)
            return 3
        print(f"Created {new['package_id']} with status: {new['status']}")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):      # Windows consoles may not be UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    sys.exit(main())
