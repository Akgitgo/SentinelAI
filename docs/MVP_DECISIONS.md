# SentinelAI MVP decisions

## What this release proves

The first release proves one narrow promise: a developer can configure a local
AI target, run deterministic evidence checks against it, and receive a report
whose findings can be traced back to a test and an observed execution.

It deliberately does not claim provider-independent tracing, exhaustive static
analysis, adversarial security assurance, or model-judge quality evaluation.
Those claims require more evidence and calibration than a first slice can
honestly provide.

## Architecture choices

`sentinel.toml` is the boundary between a target project and Sentinel. It
explicitly names the local callable and JSONL test corpus; Sentinel does not
guess which program is safe to execute. The target returns observable events
only—output, citations, tool calls, latency, and cost. Hidden model reasoning
is neither requested nor stored.

Evaluators are small protocol implementations. A result can be `None` scored
when a test has no assertion for its category. That distinction avoids the
common but misleading practice of counting untested behavior as passing.

## Scoring and certification

Each category score is the mean of applicable deterministic checks. The overall
score is the unweighted mean of category scores with evidence. A critical
finding produces `FAIL`; otherwise an audit with findings is `PASS WITH
WARNINGS`; a clean audit at 90+ is `PASS`.

These numbers summarize only the configured tests. The report repeats that
boundary and labels filesystem observations as `DETECTED` or `UNVERIFIED`.

## Regression policy and baseline milestone

Sentinel stores trusted baseline reports as portable JSON under
`.sentinel/baselines/`. A candidate can be checked against a named baseline
without a database or cloud account. The configured policy can enforce an
overall score floor, critical-finding allowance, overall score-drop budget, and
category score-drop budget. Policy outcomes are saved inside the candidate
report, so a CI decision is visible in the human and machine-readable outputs.

## Flight recorder milestone

Targets can now provide a compact, version-ready timeline of observable model,
retrieval, tool, and output events. Sentinel synthesizes safe input/output and
tool boundaries where a target has partial instrumentation, and validates the
events required by a test. Sensitive attributes—including hidden-reasoning
keys—are redacted rather than stored. Traces are available in JSON/Markdown
reports and through `sentinel trace`.

The next useful slice is an adapter for a real AI application framework,
followed by richer static checks and project-onboarding guidance. A web
dashboard should wait until the data and report semantics are stable.
