# SentinelAI

**Evidence-first reliability audits for AI projects.**

SentinelAI is starting as a local CLI that helps developers answer a concrete
question: *does this AI project behave as intended under the tests we can
actually run, and what evidence supports that conclusion?*

## What works today

The first vertical slice is intentionally narrow and executable:

- scans a local project for observable AI-system signals;
- loads an explicit `sentinel.toml` contract and JSONL test cases;
- runs a configured local Python target;
- evaluates correctness, grounding, tool use, security, cost, and latency
  deterministically;
- produces a terminal summary plus JSON and Markdown evidence reports;
- ships with an intentionally flawed demo agent so the product can dogfood
  its own failure detection.

It does **not** claim to perform deep static analysis, execute arbitrary
repositories without an explicit target, or provide a model-based judge yet.
Those are deliberate later milestones.

## Quick start

Requires Python 3.11+.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
sentinel audit examples/sentinel_demo_agent
```

The demo intentionally produces reliability failures. Its audit should finish
with warnings and include evidence for every finding.

You can also run it without installing the console command:

```powershell
$env:PYTHONPATH = "src"
python -m sentinel audit examples/sentinel_demo_agent
```

For the passing baseline workflow, use `examples/reliable_demo_agent`:

```powershell
python -m sentinel audit examples/reliable_demo_agent
python -m sentinel baseline examples/reliable_demo_agent --name main
python -m sentinel test examples/reliable_demo_agent --baseline main
```

## Commands

```text
sentinel init [path]       Create a minimal Sentinel configuration and test fixture.
sentinel audit <path>      Scan, execute configured tests, and write a report.
sentinel test [path]       Run configured evaluations without a project scan.
sentinel baseline [path]   Save a trusted report as a named regression baseline.
sentinel report <run.json> Render a Markdown report from a saved JSON report.
sentinel trace <run.json>  Show an observable execution timeline for one test.
sentinel compare <a> <b>   Compare category scores using optional policy gates.
```

`audit` writes `sentinel-report.json` and `sentinel-report.md` under the
target's `.sentinel/reports/` directory by default. Reports identify facts as
`DETECTED`, `INFERRED`, or `UNVERIFIED` so observed evidence is never confused
with a guarantee.

## Target contract

Sentinel executes only the local callable explicitly declared in
`sentinel.toml`. The callable receives a test input and returns a JSON-like
mapping. A minimal return value looks like:

```python
{
    "output": "The answer",
    "citations": ["knowledge-base/answer.md"],
    "tool_calls": [{"name": "search", "arguments": {"query": "..."}}],
    "cost_usd": 0.001,
}
```

Targets may also return an optional `trace` list containing observable events:

```python
"trace": [
    {"type": "MODEL_CALL", "name": "router", "duration_ms": 12.4},
    {"type": "RETRIEVAL", "name": "knowledge_base", "attributes": {"document_count": 3}},
]
```

Supported types are `MODEL_CALL`, `RETRIEVAL`, `TOOL_CALL`, `TOOL_RESULT`, and
`FINAL_OUTPUT`. Sentinel adds input/output boundaries and independently
observable tool calls when needed. It redacts sensitive trace attributes and
does not collect chain-of-thought or hidden reasoning. Test cases can require
specific events with `required_trace_events`.

See [`examples/sentinel_demo_agent/sentinel.toml`](examples/sentinel_demo_agent/sentinel.toml)
for the complete test contract.

## Regression policy

Set the quality and regression gates Sentinel should enforce in `sentinel.toml`:

```toml
[quality]
min_score = 90

[security]
critical_failures = 0

[regression]
max_overall_drop = 5
max_category_drop = 5
```

After a healthy audit, save it as a reference point and enforce it on later
runs:

```powershell
sentinel audit .
sentinel baseline . --name main
sentinel test . --baseline main
```

The baseline command refuses failed or policy-violating reports by default.
It also refuses to overwrite an existing baseline unless `--replace` is given.
`sentinel test` exits `2` for an audit or policy failure, which is designed for
CI. `sentinel compare baseline.json candidate.json --config sentinel.toml`
compares already-saved reports using the same policy.

Inspect a saved execution timeline with:

```powershell
sentinel trace .sentinel/reports/sentinel-report.json --test-id hours-grounding-001
```

## Architecture of this slice

```text
Project scanner ──┐
                 ├── Audit orchestrator ── Evaluator registry ── Evidence report
Configured target ┘                              │
                                             diagnosis rules
```

The package boundaries are deliberately small:

- `models`: stable evidence, result, finding, and report schemas
- `scanner`: safe filesystem inspection and observed project facts
- `target`: explicit, local callable loading and normalized execution records
- `evaluators`: independently testable deterministic evaluators
- `tracing`: privacy-aware observable execution timelines and redaction
- `engine`: orchestration, scoring, certification, and report generation
- `cli`: professional developer-facing command surface

## Safety and scope

Running an audit invokes code in the target project. Only audit code you own
or are authorized to execute, ideally in an isolated environment. Security
checks in this release are safe input tests defined by the target's own test
file; they are not a penetration-test claim.

## Near-term roadmap

1. More static checks and project-onboarding guidance.
2. A trace adapter for a real AI application framework.
3. Opt-in model-judge and RAG evaluators with calibration datasets.
4. Authorized adversarial suites and generated regression cases.
5. CI integration, history, and a dashboard once local evidence quality is proven.
