# SentinelAI

> Evidence-first local reliability audits and deterministic evaluations for AI projects and agents.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)

## Overview

SentinelAI is a local CLI that helps developers answer a concrete question: *does this AI project behave as intended under the tests we can actually run, and what evidence supports that conclusion?*

It does **not** perform deep static analysis, execute arbitrary repositories without an explicit target, or provide a model-based judge yet.

## Key Features

- Scans local projects for observable AI-system signals
- Loads an explicit `sentinel.toml` contract and JSONL test cases
- Executes configured local Python targets
- Evaluates correctness, grounding, tool use, security, cost, and latency deterministically
- Generates terminal summaries plus JSON and Markdown evidence reports (`DETECTED`, `INFERRED`, `UNVERIFIED`)
- Includes regression baselines (`baseline`, `compare`) and execution trace inspection (`trace`)
- Ships with `examples/sentinel_demo_agent` (intentionally flawed) and `examples/reliable_demo_agent` (passing baseline)

## Tech Stack

- **Language:** Python 3.11+
- **Packaging:** `setuptools`, `pyproject.toml` (`sentinel-ai` v0.3.0)
- **Testing & CI:** `pytest`, GitHub Actions (`.github/workflows/ci.yml`)

## Architecture / Workflow

```text
SentinelAI/
├── src/sentinel/
│   ├── cli.py          # CLI commands (init, audit, test, baseline, report, trace, compare)
│   ├── engine.py       # Audit & test execution engine
│   ├── evaluators.py   # Deterministic evaluators
│   ├── policy.py       # Policy gates & baseline comparison
│   ├── tracing.py      # Observable trace collection & redaction
│   ├── scanner.py      # Local project signal scanner
│   ├── diagnosis.py    # Finding diagnosis
│   ├── target.py       # Local callable loader
│   └── models.py       # Data models
├── examples/           # Demo agents (sentinel_demo_agent, reliable_demo_agent)
├── tests/              # Pytest unit tests
└── docs/               # MVP decisions
```

## Installation & Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

Or run without installing the console script:

```powershell
$env:PYTHONPATH = "src"
python -m sentinel audit examples/sentinel_demo_agent
```

## Usage Examples

```powershell
# Run an audit on the demo agent
sentinel audit examples/sentinel_demo_agent

# Passing baseline workflow
python -m sentinel audit examples/reliable_demo_agent
python -m sentinel baseline examples/reliable_demo_agent --name main
python -m sentinel test examples/reliable_demo_agent --baseline main
```

Available commands:
- `sentinel init [path]` — Create a minimal Sentinel configuration and test fixture.
- `sentinel audit <path>` — Scan, execute configured tests, and write a report.
- `sentinel test [path]` — Run configured evaluations without a project scan.
- `sentinel baseline [path]` — Save a trusted report as a named regression baseline.
- `sentinel report <run.json>` — Render a Markdown report from a saved JSON report.
- `sentinel trace <run.json>` — Show an observable execution timeline for one test.
- `sentinel compare <a> <b>` — Compare category scores using optional policy gates.

### Target Contract

Sentinel executes only the local callable explicitly declared in `sentinel.toml`. The callable receives a test input and returns a JSON-like mapping:

```python
{
    "output": "The answer",
    "citations": ["knowledge-base/answer.md"],
    "tool_calls": [{"name": "search", "arguments": {"query": "..."}}],
    "cost_usd": 0.001,
    "trace": [
        {"type": "MODEL_CALL", "name": "router", "duration_ms": 12.4},
        {"type": "RETRIEVAL", "name": "knowledge_base", "attributes": {"document_count": 3}},
    ],
}
```

Supported trace types: `MODEL_CALL`, `RETRIEVAL`, `TOOL_CALL`, `TOOL_RESULT`, and `FINAL_OUTPUT`.

## Roadmap

- [ ] Additional deterministic evaluators and policy presets
- [ ] Expanded project signal detection

## License & Contributing

Licensed under the **MIT License**. Contributions and issues are welcome via pull requests.
