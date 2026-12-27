# True answers

When a fault is injected, the platform saves the real answer here as `current.json`.
`make reset` removes it.

The agent and its tools must never read this folder. It is only for scoring the
agent afterwards and for showing a person what was really broken.

| Field | Meaning |
|---|---|
| `fault` | Name of the injected fault |
| `is_real_incident` | `false` for a false alarm |
| `failure_class` | One of the classes in `CONTRACT.md` |
| `affected_component` | The service or hub that broke |
| `cause` | What really happened |
| `start_ts` | When it started, in UTC |
