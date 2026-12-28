"""Shared contract: enums, tool schemas and small helpers.

The failure classes are NOT listed in code. They are read from the checklist in
prompts/system.md, so the prompt, the tool schema and the verifier always agree.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = REPO_ROOT / "prompts"

UNKNOWN = "unknown"
SEVERITIES = ["none", "low", "medium", "high", "critical"]
SERVICES = ["generator", "ingestion", "etl"]
LOG_SERVICES = [*SERVICES, "carrier_api"]   # services that have a log
HINT_TOOLS = {"search_past_incidents"}      # give ideas, never proof
METRICS = ["on_time_rate", "scan_volume", "ingestion_lag_seconds", "etl_error_count"]
DATA_TOOLS = ["run_sql", "read_logs", "get_metric", "get_deploy_history",
              # added in Level 2
              "search_past_incidents", "read_config", "get_dependency_map", "get_service_health"]

# Exact key order of diagnosis.json.
DIAGNOSIS_FIELDS = [
    "incident_id", "is_real_incident", "failure_class", "severity",
    "affected_component", "incident_start_ts", "root_cause", "causal_chain",
    "confidence", "evidence_ids", "missing_evidence", "timeline",
]


# Exact key order of recommendation.json.
RECOMMENDATION_FIELDS = [
    "incident_id", "summary", "proposed_actions", "risks", "impact",
    "validation_approach", "rollback_plan", "alternatives_considered",
    "confidence", "evidence_ids",
]
CHANGE_TYPES = ["code", "config", "data", "infra", "ops"]
LIKELIHOODS = ["low", "medium", "high"]


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def parse_failure_classes(system_prompt: str) -> tuple[list[str], set[str]]:
    """Return (all class ids, ids marked '(not an incident)') from the prompt."""
    match = re.search(
        r"<!-- failure-classes:start -->(.*?)<!-- failure-classes:end -->",
        system_prompt, re.S)
    classes: list[str] = []
    benign: set[str] = set()
    for line in (match.group(1) if match else "").splitlines():
        found = re.match(r"\s*-\s*`([a-z_]+)`", line)
        if found:
            classes.append(found.group(1))
            if "(not an incident)" in line:
                benign.add(found.group(1))
    if UNKNOWN not in classes or len(classes) < 2:
        raise ValueError(
            "prompts/system.md must keep the failure-classes markers, one "
            "'- `class_id`: ...' line per class, and an `unknown` class.")
    return classes, benign


def json_default(value: Any) -> Any:
    if isinstance(value, datetime):
        return to_iso(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def dumps(value: Any, indent: int | None = None) -> str:
    return json.dumps(value, ensure_ascii=False, indent=indent, default=json_default)


def plain_text(value: Any) -> str:
    """Tidy one piece of prose from the model. Some models write \\" where they mean "."""
    return re.sub(r'\\+(["\'])', r"\1", value).strip() if isinstance(value, str) else ""


def as_number(value: Any) -> Any:
    """Some models write a number as text, such as "0.9". Anything else is returned unchanged."""
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return value
    return value


def to_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(value: Any) -> datetime | None:
    """Parse an ISO 8601 string to aware UTC, or return None."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


# --------------------------------------------------------------------------
# Tool schemas sent to the model. Strict mode needs additionalProperties=false,
# every property required, and no min/max keywords; the verifier checks ranges.
# --------------------------------------------------------------------------
def _obj(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def _nullable(schema: dict[str, Any], description: str) -> dict[str, Any]:
    return {"anyOf": [schema, {"type": "null"}], "description": description}


def _list(items: dict[str, Any], description: str) -> dict[str, Any]:
    return {"type": "array", "items": items, "description": description}


_STR = {"type": "string"}


def _text(description: str) -> dict[str, Any]:
    return {"type": "string", "description": description}


def _tool(name: str, description: str, properties: dict[str, Any]) -> dict[str, Any]:
    return {"name": name, "description": description, "strict": True,
            "input_schema": _obj(properties)}


def build_tool_schemas(failure_classes: list[str],
                       available: list[str] | None = None,
                       log_services: list[str] | None = None,
                       is_rerun: bool = False) -> list[dict[str, Any]]:
    """All tool schemas, leaving out data tools that the tools module does not have yet."""
    start = _text("Range start, inclusive, UTC ISO 8601, e.g. 2026-01-31T08:00:00Z")
    end = _text("Range end, exclusive, UTC ISO 8601")
    ids = _list(_STR, "Evidence IDs that support this, e.g. [\"E1\", \"E4\"]")
    fclass = {"type": "string", "enum": failure_classes}
    severity = {"type": "string", "enum": SEVERITIES}
    start_ts = _nullable(
        _STR, "When the underlying problem began (UTC ISO 8601), or null if not established")

    schemas = [
        # ---- data tools (count towards the budget) ----
        _tool("run_sql", "Run one read-only PostgreSQL SELECT and return its rows.",
              {"query": _text("A single SELECT or WITH ... SELECT statement")}),
        _tool("read_logs", "Read log lines of one service in a time range.",
              {"service": {"type": "string", "enum": log_services or LOG_SERVICES},
               "start_ts": start, "end_ts": end,
               "level": _nullable({"type": "string", "enum": ["INFO", "WARN", "ERROR"]},
                                  "Only this level, or null for all levels")}),
        _tool("get_metric", "Read a platform metric as a time series.",
              {"name": {"type": "string", "enum": METRICS}, "start_ts": start, "end_ts": end}),
        _tool("get_deploy_history", "List deployments and config changes in a time range.",
              {"start_ts": start, "end_ts": end}),
        _tool("search_past_incidents",
              "Search records of earlier incidents by symptom. Returns hints about what to check. "
              "A past incident never proves the cause of this one.",
              {"query": _text("Symptoms in a few plain words"),
               "limit": _nullable({"type": "integer"}, "Most results to return, or null for 5")}),
        _tool("read_config", "Read the current settings of one service. Secrets are masked.",
              {"service": _text("Service name, as in the dependency map")}),
        _tool("get_dependency_map",
              "List which services each service depends on. Use it to look upstream of a symptom.",
              {"service": _nullable(_STR, "One service, or null for the whole map")}),
        _tool("get_service_health",
              "Get one service's error_rate, last_success_ts and latency_ms for a time range.",
              {"service": _text("Service name, as in the dependency map"),
               "start_ts": start, "end_ts": end}),
        # ---- recording tools (do not count) ----
        _tool("record_detection", "Finish the Detect step. Call after observing.",
              {"is_real_incident": {"type": "boolean"}, "failure_class": fclass,
               "severity": severity, "incident_start_ts": start_ts,
               "summary": _text("What is abnormal compared with normal, in one or two sentences"),
               "evidence_ids": ids}),
        _tool("record_hypotheses",
              "Record all current hypotheses. Call again with the full list when their status changes.",
              {"hypotheses": _list(_obj({
                  "id": _text("H1, H2, ..."),
                  "statement": _text("A specific, testable explanation"),
                  "failure_class": fclass,
                  "expected_evidence": _text("What we should see if this is true"),
                  "status": {"type": "string", "enum": ["open", "supported", "refuted"]},
                  "evidence_ids": _list(_STR, "Evidence behind the status; empty while open"),
              }), "At least two competing hypotheses")}),
        _tool("submit_diagnosis", "Submit the final diagnosis for verification.",
              {"is_real_incident": {"type": "boolean"}, "failure_class": fclass,
               "severity": severity,
               "affected_component": _text("Where the root cause lies: the service, table or job, "
                                           "or the hub ID if one hub failed"),
               "incident_start_ts": start_ts,
               "root_cause": _text("What went wrong, where and why. If not established, the leading explanation."),
               "causal_chain": _list(_obj({"claim": _text("One step from cause to symptom"),
                                           "evidence_ids": ids}),
                                     "Ordered from root cause to alerting symptom"),
               "confidence": {"type": "number", "description": "0 to 1, using the confidence scale"},
               "evidence_ids": _list(_STR, "Evidence IDs that directly support root_cause"),
               "missing_evidence": _list(_STR, "Specific data that would raise confidence; empty if none"),
               "timeline": _list(_obj({"ts": _text("UTC ISO 8601"), "event": _STR,
                                       "evidence_id": _text("The one evidence ID that best supports this")}),
                                 "Key events in time order")}),
        _tool("submit_recommendation",
              "Submit the recommendation for a human to review. Only after the diagnosis is accepted. "
              "Everything in it is text for a person to read; nothing is ever run.",
              {"summary": _text("The plan in one or two plain sentences"),
               "proposed_actions": _list(_obj({
                   "step": {"type": "integer", "description": "1, 2, 3, ..."},
                   "description": _text("What the human should do, and why"),
                   "target_component": _text("The service, table, hub or setting to act on"),
                   "change_type": {"type": "string", "enum": CHANGE_TYPES},
                   "proposed_change_text": _text("The exact change, written as text"),
               }), "Steps in the order a human should do them"),
               "risks": _list(_obj({
                   "risk": _text("What could go wrong because of this change"),
                   "likelihood": {"type": "string", "enum": LIKELIHOODS},
                   "mitigation": _text("How to reduce it"),
               }), "At least one"),
               "impact": _obj({
                   "affected_components": _list(_STR, "Everything the change touches or affects"),
                   "affected_hubs_or_packages": _text("How many parcels or which hubs, counted with run_sql, "
                                                      "or 'not measured' and why"),
                   "expected_downtime": _text("How long, or 'none', with the reason"),
                   "business_impact": _text("What it means for deliveries and customers"),
               }),
               "validation_approach": _list(_STR, "How to check that the service works again, and that the affected "
                                                  "data is correct and complete: what to look at, "
                                                  "the result that shows success, how long to wait"),
               "rollback_plan": _list(_STR, "When to undo the change, and the exact steps. "
                                             "Never bring the known cause back"),
               "alternatives_considered": _list(_obj({
                   "option": _STR, "why_not_chosen": _STR}), "At least one"),
               "confidence": {"type": "number", "description": "0 to 1: how sure you are that this plan works"},
               "evidence_ids": _list(_STR, "Evidence IDs that support this plan")}),
    ]
    if is_rerun:        # only after a human sent the first answer back
        plan = schemas[-1]["input_schema"]
        plan["properties"]["response_to_reviewer"] = _text(
            "Answer the reviewer: what you checked, what you found, what changed or did not")
        plan["required"].append("response_to_reviewer")
    return [s for s in schemas if available is None or s["name"] not in DATA_TOOLS
            or s["name"] in available]
