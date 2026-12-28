# Evaluation results

1 incidents. The agent was given only the alert, and the true answer was opened afterwards. Runs that did not finish count as wrong.

| Measure | Result |
|---|---|
| Detection accuracy (real incident or false alarm) | 1 of 1 (100%) |
| - real incidents recognised | nothing to measure |
| - false alarms recognised | 1 of 1 (100%) |
| Diagnosis accuracy (also the right type and component) | 1 of 1 (100%) |
| Start time within 10 minutes | nothing to measure |
| Claims with evidence | 7 of 7 (100%) |
| Recommendations with risks, impact, validation and rollback | 1 of 1 (100%) |
| Average confidence when right | 0.95 |
| Average confidence when wrong | none |
| Average time | 111 seconds |
| Average tokens | 127,087 in, 2,946 out |
| Average tool calls | 12.0 |
| Runs that did not finish | 0 |

## Every run

| Run | Fault | Detected | Diagnosed | Wrong | True type | Given type | Confidence | Evidence | Plan is missing | Seconds | Tokens | Tools |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| run-01 | false_alarm | yes | yes | none | false_alarm | false_alarm | 0.95 | 7/7 | nothing | 111 | 130,033 | 12 |

## How it is measured

- **Detected:** the agent was right about whether it is a real incident.
- **Diagnosed:** detected, and the failure type and the component are right too.
- **Fair alternatives:** a hub outage may be called `infrastructure` or `upstream_source`, and `schema_change` may be called `data_quality` or `config_change`. All others need the exact type.
- **Claims:** the root cause, each step of the causal chain and each timeline event. A claim has evidence if every ID it cites came from a tool call that worked. This shows that the evidence exists, not that the claim is true.
- **Model:** gemini-3.5-flash-lite, prompts 0cae1435a22e
