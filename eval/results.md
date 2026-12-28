# Evaluation results

2 incidents. The agent was given only the alert, and the true answer was opened afterwards. Runs that did not finish count as wrong.

| Measure | Result |
|---|---|
| Detection accuracy (real incident or false alarm) | 2 of 2 (100%) |
| - real incidents recognised | 1 of 1 (100%) |
| - false alarms recognised | 1 of 1 (100%) |
| Diagnosis accuracy (also the right type and component) | 2 of 2 (100%) |
| Start time within 10 minutes | 1 of 1 (100%) |
| Claims with evidence | 16 of 16 (100%) |
| Recommendations with risks, impact, validation and rollback | 2 of 2 (100%) |
| Average confidence when right | 0.93 |
| Average confidence when wrong | none |
| Average time | 52 seconds |
| Average tokens | 266,641 in, 3,248 out |
| Average tool calls | 16.0 |
| Runs that did not finish | 0 |

## Every run

| Run | Fault | Detected | Diagnosed | Wrong | True type | Given type | Confidence | Evidence | Plan is missing | Seconds | Tokens | Tools |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| run-01 | timezone_code_bug | yes | yes | none | code_regression | code_regression | 0.90 | 8/8 | nothing | 27 | 194,235 | 19 |
| run-02 | false_alarm | yes | yes | none | false_alarm | false_alarm | 0.95 | 8/8 | nothing | 78 | 345,544 | 13 |

## How it is measured

- **Detected:** the agent was right about whether it is a real incident.
- **Diagnosed:** detected, and the failure type and the component are right too.
- **Fair alternatives:** a hub outage may be called `infrastructure` or `upstream_source`, and `schema_change` may be called `data_quality` or `config_change`. All others need the exact type.
- **Claims:** the root cause, each step of the causal chain and each timeline event. A claim has evidence if every ID it cites came from a tool call that worked. This shows that the evidence exists, not that the claim is true.
- **Model:** gemini-3.5-flash-lite, prompts 98199c7b54de
