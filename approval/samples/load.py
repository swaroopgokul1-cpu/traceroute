"""Fills the dashboard with five sample incidents.

    python -m approval.samples.load           add the ones that are missing
    python -m approval.samples.load --save    also write copies to approval/samples/packages/

The diagnoses, traces and usage come from real Level 1 runs. The recommendations and the
decisions by "Sample Reviewer" are made up. Packages you already have are never changed.
"""
import argparse
import json
from pathlib import Path

from approval import package
from approval.decide import decide
from approval.samples.recommendations import SAMPLES

REVIEWER = "Sample Reviewer"
COPIES = Path(__file__).resolve().parent / "packages"


def make(name: str) -> str | None:
    """Create one sample as a pending package. Returns None if the incident already exists."""
    run, recommendation = SAMPLES[name]
    incident_id = recommendation["incident_id"]
    if package.load(incident_id):
        return None
    _create(run, incident_id, recommendation)
    return incident_id


def _create(run: str, incident_id: str, recommendation: dict) -> None:
    folder = package.ROOT / "eval" / "samples" / run / incident_id
    diagnosis, usage = (json.loads((folder / f"{part}.json").read_text(encoding="utf-8"))
                        for part in ("diagnosis", "usage"))
    package.create(incident_id, diagnosis, recommendation, folder, usage)


def load_all() -> int:
    """Create the missing samples, with one of each kind of decision. Returns how many."""
    added = 0
    for name in ("false_alarm", "hub", "ingestion", "schema", "etl"):
        incident_id = make(name)
        if not incident_id:
            continue
        added += 1
        if name == "false_alarm":
            decide(incident_id, "approve", REVIEWER, "Agreed. The inventory count was planned.")
        elif name == "hub":
            decide(incident_id, "reject", REVIEWER, "The site team has already restored the power.")
        elif name == "ingestion":
            decide(incident_id, "send_back", REVIEWER, "Please add how we would undo this change.")
            run, recommendation = SAMPLES[name]
            _create(run, incident_id, recommendation)       # version 2
            decide(incident_id, "approve", REVIEWER, "The rollback is clear now.")
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description="Load sample packages for the dashboard.")
    parser.add_argument("--save", action="store_true", help="also write approval/samples/packages/")
    args = parser.parse_args()
    added = load_all()
    print(f"Added {added} sample packages. {len(SAMPLES) - added} were already there.")
    if args.save:
        package.APPROVALS = COPIES
        load_all()
        (COPIES / ".gitignore").unlink(missing_ok=True)     # these copies belong in Git
        print(f"Copies are in {package.short_path(COPIES)}")


if __name__ == "__main__":
    main()
