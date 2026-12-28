"""Hand-written SAMPLE recommendations for real Level 1 runs. No AI wrote these.

They let the dashboard and the tests work before Jai's Level 2 agent is merged. Each entry is
(run folder in eval/samples, recommendation).
"""
from typing import Any

from approval.samples.demo_package import RECOMMENDATION as ETL


def make(incident_id: str, summary: str, actions: list[tuple], risks: list[tuple],
         impact: tuple, checks: list[str], undo: list[str], others: list[tuple],
         confidence: float, evidence_ids: list[str]) -> dict[str, Any]:
    """Build one recommendation in the exact contract format."""
    return {
        "incident_id": incident_id,
        "summary": f"SAMPLE: {summary}",
        "proposed_actions": [
            {"step": n, "description": what, "target_component": where, "change_type": kind,
             "proposed_change_text": text} for n, (what, where, kind, text) in enumerate(actions, 1)],
        "risks": [{"risk": r, "likelihood": how, "mitigation": m} for r, how, m in risks],
        "impact": dict(zip(("affected_components", "affected_hubs_or_packages",
                            "expected_downtime", "business_impact"), impact)),
        "validation_approach": checks,
        "rollback_plan": undo,
        "alternatives_considered": [{"option": o, "why_not_chosen": w} for o, w in others],
        "confidence": confidence,
        "evidence_ids": evidence_ids,
    }


STUCK_INGESTION = make(
    "INC-ALT-20261224-082822",
    "set the label read attempts back from 500 to 3, so one unreadable label cannot hold up the queue.",
    [("Restore the earlier retry setting", "ingestion", "config",
      "Label read attempts\n- 500\n+ 3"),
     ("Watch the queue until it is empty", "ingestion", "ops",
      "Check that ingestion_lag_seconds falls back to a few seconds.")],
    [("Labels that need more than 3 attempts are set aside", "medium",
      "Count the labels set aside during the first hour"),
     ("The waiting scans arrive together and load the database", "low",
      "Watch the ETL run time while the queue empties")],
    (["ingestion", "etl"], "All scans waiting behind the unreadable label",
     "None expected. The queue is already delayed", "Tracking updates reach customers late"),
    ["ingestion_lag_seconds returns to a few seconds", "No scan stays queued for more than a minute",
     "The next unreadable label is set aside after 3 attempts"],
    ["Set the attempts back to 500 if good labels are being set aside",
     "Restart ingestion and check that new scans arrive"],
    [("Lower the 10-second wait between attempts", "One label could still block the queue for a long time"),
     ("Remove the unreadable label by hand", "The next unreadable label would block the queue again")],
    0.88, ["E3", "E4", "E7"])

SCHEMA_CHANGE = make(
    "INC-ALT-20261224-080953",
    "let ETL accept event types in any letter case, then process the skipped delivery scans again.",
    [("Make ETL ignore letter case in event types", "etl", "code",
      "- event_type = 'delivered'\n+ lower(event_type) = 'delivered'"),
     ("Process the skipped delivery scans again", "etl", "data",
      "Run ETL once more for scans received since 2026-12-24T08:03:43Z.")],
    [("Processing scans twice could record a delivery twice", "medium",
      "Only update shipments that have no delivered_ts yet"),
     ("Format v3 may contain other differences", "medium",
      "Compare a sample of old and new events before the change")],
    (["etl", "shipments table"], "Packages delivered since the format change",
     "None expected", "Delivered packages are shown as late, so on-time reports are wrong"),
    ["ETL logs no more skipped delivery scans", "New deliveries get a delivered_ts",
     "on_time_rate returns to its usual level"],
    ["Go back to the previous ETL query", "Restore delivered_ts for the changed shipments from a backup"],
    [("Return the generator to the old format", "Other systems may already rely on format v3"),
     ("Correct only the affected shipments", "New deliveries would still be skipped")],
    0.85, ["E8", "E9", "E10", "E11"])

HUB_OUTAGE = make(
    "INC-ALT-20261224-082441",
    "ask the DEL-03 site team to restore power, and send new packages through another hub until then.",
    [("Call the DEL-03 duty manager about the power loss", "hub DEL-03", "ops",
      "Ask for the cause, the expected repair time, and how many packages are waiting."),
     ("Send new packages through another hub", "hub DEL-03", "ops",
      "Agree a temporary route with the operations team.")],
    [("The other hub receives more packages than it can handle", "medium",
      "Check its capacity first and move packages in small groups"),
     ("Packages already inside DEL-03 stay there", "high",
      "Tell customer support which packages are waiting")],
    (["scanner gateway"], ["DEL-03"], "Until power returns at the site",
     "Packages going through DEL-03 are delayed"),
    ["Scans from DEL-03 start again", "scan_volume returns to its usual level",
     "Waiting packages get a new scan"],
    ["Return to the normal route when DEL-03 is stable"],
    [("Restart the scanner software", "The site has no power, so this would not help"),
     ("Wait without changing the route", "More packages would get stuck at the hub")],
    0.8, ["E5", "E6", "E10"])

FALSE_ALARM = make(
    "INC-ALT-20261224-081517",
    "no fix is needed. The scans were paused on purpose for a planned inventory count.",
    [], [("A real problem during the count could be missed", "low",
          "Check scan_volume again after the count ends at 08:31 UTC")],
    ([], "None. The pause was planned", "None", "None expected"),
    ["scan_volume returns to normal after 08:31 UTC"], ["Nothing to undo, because nothing changes"],
    [("Restart the scanners now", "It would interrupt an approved inventory count")],
    0.93, ["E5", "E6", "E9"])

SAMPLES = {
    "etl": ("bad_sql_in_etl-2", ETL),
    "schema": ("schema_change-2", SCHEMA_CHANGE),
    "ingestion": ("stuck_ingestion-2", STUCK_INGESTION),
    "hub": ("real_hub_outage-2", HUB_OUTAGE),
    "false_alarm": ("false_alarm-3", FALSE_ALARM),
}
