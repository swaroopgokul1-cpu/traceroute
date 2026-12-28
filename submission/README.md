# Real runs

Three incidents from the live platform on 28 December 2026. In each folder:

- `approval/package.md`: what a person reads before deciding. `package.json` has the same content
- `trace/report.md`: the readable report
- `trace/trace.json`: the full reasoning trace, with every prompt, AI call and lookup
- `trace/usage.json`: model, prompt versions, tokens and tool calls

| Incident | What was really broken | What it shows |
|---|---|---|
| [`INC-ALT-20261228-114914`](INC-ALT-20261228-114914/) | An etl release with a broken query | A person sent the first plan back. The agent compared two options, changed its plan, and version 2 was approved. Version 1 is in `approval/versions/` |
| [`INC-ALT-20261228-120533`](INC-ALT-20261228-120533/) | An etl release that saved times 5.5 hours late | A fault with no errors in any log |
| [`INC-ALT-20261228-122556`](INC-ALT-20261228-122556/) | A bad ingestion setting | A secret incident, chosen at random |

All three causes were right. The first two runs used an earlier version of the agent, and their undo steps are weak: they suggest re-applying the faulty release. We improved the agent because of this, and the third run used the improved version.

These runs used up to 12 AI calls each. See [`USAGE_DECLARATION.md`](USAGE_DECLARATION.md).
