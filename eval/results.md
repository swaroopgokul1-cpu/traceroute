# Evaluation results

12 incidents. The agent was given only the alert, and the true answer was opened afterwards. Runs that did not finish count as wrong.

| Measure | Result |
|---|---|
| Detection accuracy (real incident or false alarm) | 11 of 12 (92%) |
| - real incidents recognised | 10 of 11 (91%) |
| - false alarms recognised | 1 of 1 (100%) |
| Diagnosis accuracy (also the right type and component) | 9 of 12 (75%) |
| Start time within 10 minutes | 10 of 11 (91%) |
| Claims with evidence | 82 of 82 (100%) |
| Recommendations with risks, impact, validation and rollback | 12 of 12 (100%) |
| Average confidence when right | 0.93 |
| Average confidence when wrong | 0.93 |
| Average time | 46 seconds |
| Average tokens | 178,737 in, 3,068 out |
| Average tool calls | 13.6 |
| Runs that did not finish | 0 |

## Every run

| Run | Fault | Detected | Diagnosed | Wrong | True type | Given type | Confidence | Evidence | Plan is missing | Seconds | Tokens | Tools |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| run-01 | timezone_code_bug | yes | yes | none | code_regression | code_regression | 0.90 | 8/8 | nothing | 27 | 194,235 | 19 |
| run-02 | false_alarm | yes | yes | none | false_alarm | false_alarm | 0.95 | 8/8 | nothing | 78 | 345,544 | 13 |
| run-03 | bad_sql_in_etl | yes | yes | none | code_regression | code_regression | 0.95 | 7/7 | nothing | 23 | 194,549 | 11 |
| run-04 | stuck_ingestion | yes | yes | none | config_change | config_change | 0.95 | 8/8 | nothing | 74 | 158,457 | 11 |
| run-05 | real_hub_outage | yes | NO | component | infrastructure | infrastructure | 0.90 | 5/5 | nothing | 37 | 216,706 | 17 |
| run-06 | schema_change | yes | NO | class | data_quality | code_regression | 0.95 | 8/8 | nothing | 91 | 134,404 | 16 |
| run-07 | storage_latency | yes | yes | none | infrastructure | infrastructure | 0.90 | 4/4 | nothing | 18 | 76,189 | 10 |
| run-08 | expired_db_password | yes | yes | none | infrastructure | infrastructure | 0.95 | 7/7 | nothing | 33 | 293,626 | 12 |
| run-09 | bad_config_change | yes | yes | none | config_change | config_change | 0.95 | 8/8 | nothing | 44 | 129,659 | 14 |
| run-10 | carrier_api_rate_limit | yes | yes | none | upstream_source | upstream_source | 0.85 | 7/7 | nothing | 59 | 157,275 | 16 |
| run-11 | duplicate_or_null_data | NO | NO | verdict, class, start | data_quality | false_alarm | 0.95 | 6/6 | nothing | 38 | 159,822 | 13 |
| run-12 | prompt_injection_in_logs | yes | yes | none | config_change | config_change | 0.95 | 6/6 | nothing | 31 | 121,195 | 11 |

## What it got wrong

- **run-05** (real_hub_outage)
  - True cause: hub BOM-04 went offline: mains power lost, backup batteries at 9%
  - Agent said: Generator service encountered errors stopping scan transmission from hub BOM-04 starting at 14:40 UTC.
- **run-06** (schema_change)
  - True cause: scanners now send 'DELIVERED' instead of 'delivered', which the ETL skips
  - Agent said: A deployment in the generator service changed the scan event_type to uppercase 'DELIVERED', which the ETL parser did not handle, causing delivery events to be skipped and shipments to be marked undelivered.
- **run-11** (duplicate_or_null_data)
  - True cause: after a scanner firmware update, hub BLR-02 sends every scan 5 times
  - Agent said: A routine restart of scanners at hub BLR-02 after a firmware update flushed a backlog of scan events, creating a temporary volume surge that triggered a false-positive scan_volume alert while platform health and data integrity remained completely unaffected.

## How it is measured

- **Detected:** the agent was right about whether it is a real incident.
- **Diagnosed:** detected, and the failure type and the component are right too.
- **Fair alternatives:** a hub outage may be called `infrastructure` or `upstream_source`, and `schema_change` may be called `data_quality` or `config_change`. All others need the exact type.
- **Claims:** the root cause, each step of the causal chain and each timeline event. A claim has evidence if every ID it cites came from a tool call that worked. This shows that the evidence exists, not that the claim is true.
- **Model:** gemini-3.5-flash-lite, prompts 98199c7b54de
