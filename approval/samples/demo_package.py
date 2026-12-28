"""Makes one demo package, so you can test approval/ before Jai's Level 2 agent is merged.

    python -m approval.samples.demo_package

The diagnosis, trace and usage come from a real Level 1 run in eval/samples/. The
recommendation below is a hand-written SAMPLE. Run it again to create the next version.
"""
import json

from approval.package import ROOT, create, folder_for

INCIDENT = "INC-ALT-20261224-081823"
RUN = ROOT / "eval" / "samples" / "bad_sql_in_etl-2" / INCIDENT

# STUB – replace after merge: Jai's agent will write the real recommendation.
RECOMMENDATION = {
    "incident_id": INCIDENT,
    "summary": "SAMPLE: roll back ETL commit f4ca9e2, which reads a column that does not exist, "
               "then let the next ETL run update the waiting shipments.",
    "proposed_actions": [
        {"step": 1, "description": "Roll back the ETL service to the version before f4ca9e2",
         "target_component": "etl", "change_type": "code",
         "proposed_change_text": "In the shipment update query, use the existing column again:\n"
                                 "- e.scan_ts\n+ e.event_ts"},
        {"step": 2, "description": "Watch the next three ETL runs",
         "target_component": "etl", "change_type": "ops",
         "proposed_change_text": "Check that new rows in etl_runs have status = success."}],
    "risks": [
        {"risk": "The rollback also removes other changes in the same release",
         "likelihood": "low", "mitigation": "Read the full commit before rolling back"},
        {"risk": "The first run after the fix has more rows than usual",
         "likelihood": "medium", "mitigation": "Watch how long that run takes"}],
    "impact": {
        "affected_components": ["etl", "shipments table"],
        "affected_hubs_or_packages": "All hubs: every shipment waiting for a delivery update",
        "expected_downtime": "None expected. ETL is already failing",
        "business_impact": "Delivery status and ETAs stay out of date until ETL works again"},
    "validation_approach": ["The next three ETL runs finish with status success",
                            "etl_error_count returns to 0",
                            "on_time_rate returns to its usual level"],
    "rollback_plan": ["Deploy the current version again if the rollback makes things worse",
                      "Compare etl_runs before and after to confirm the state"],
    "alternatives_considered": [
        {"option": "Add a scan_ts column to scan_events",
         "why_not_chosen": "Changes a shared table to suit one faulty query"},
        {"option": "Wait for the next planned release",
         "why_not_chosen": "Shipments would stay out of date until then"}],
    "confidence": 0.9,
    "evidence_ids": ["E5", "E7", "E9", "E13"],
}


def main() -> None:
    diagnosis = json.loads((RUN / "diagnosis.json").read_text(encoding="utf-8"))
    usage = json.loads((RUN / "usage.json").read_text(encoding="utf-8"))
    package = create(INCIDENT, diagnosis, RECOMMENDATION, RUN, usage)
    print(f"Created {package['package_id']} with status: {package['status']}")
    print(f"Evidence items: {len(package['evidence'])}")
    print(f"Open this file: {folder_for(INCIDENT) / 'package.md'}")


if __name__ == "__main__":
    main()
