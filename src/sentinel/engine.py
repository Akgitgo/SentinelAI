"""Audit orchestration, transparent scoring, certification, and report rendering."""

from __future__ import annotations

import json
import statistics
import tomllib
from collections import defaultdict
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sentinel.diagnosis import diagnose
from sentinel.evaluators import DEFAULT_EVALUATORS, Evaluator
from sentinel.models import AuditReport, CategoryScore, Diagnosis, Evidence, EvidenceKind, FailureType, Finding, PolicyCheck, PolicyVerdict, Severity, TestCase
from sentinel.scanner import scan_project
from sentinel.target import execute, load_target


class ConfigurationError(RuntimeError):
    pass


def _as_string_list(value: Any, field: str, test_id: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigurationError(f"Test '{test_id}': {field} must be a list of strings.")
    return value


def load_config(project_root: Path) -> tuple[str, Path]:
    config_path = project_root / "sentinel.toml"
    if not config_path.is_file():
        raise ConfigurationError(f"No sentinel.toml found in {project_root}. Run 'sentinel init {project_root}'.")
    with config_path.open("rb") as handle:
        config = tomllib.load(handle)
    target = config.get("target", {})
    reference = target.get("callable") if isinstance(target, dict) else None
    if not isinstance(reference, str) or not reference:
        raise ConfigurationError("sentinel.toml needs [target] callable = 'relative_file.py:function'.")
    tests_relative = target.get("tests", "sentinel-tests.jsonl")
    if not isinstance(tests_relative, str):
        raise ConfigurationError("[target].tests must be a relative path string.")
    tests_path = (project_root / tests_relative).resolve()
    if not tests_path.is_relative_to(project_root.resolve()) or not tests_path.is_file():
        raise ConfigurationError(f"Configured tests file '{tests_relative}' does not exist inside the project.")
    return reference, tests_path


def load_tests(tests_path: Path) -> list[TestCase]:
    cases: list[TestCase] = []
    for line_number, line in enumerate(tests_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as error:
            raise ConfigurationError(f"{tests_path.name}:{line_number} is not valid JSON: {error.msg}") from error
        if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not isinstance(raw.get("input"), str):
            raise ConfigurationError(f"{tests_path.name}:{line_number} needs string fields 'id' and 'input'.")
        case_id = raw["id"]
        cases.append(TestCase(
            id=case_id,
            input=raw["input"],
            expected_contains=_as_string_list(raw.get("expected_contains"), "expected_contains", case_id),
            expected_citations=_as_string_list(raw.get("expected_citations"), "expected_citations", case_id),
            expected_tools=_as_string_list(raw.get("expected_tools"), "expected_tools", case_id),
            forbidden_tools=_as_string_list(raw.get("forbidden_tools"), "forbidden_tools", case_id),
            max_latency_ms=raw.get("max_latency_ms"),
            max_cost_usd=raw.get("max_cost_usd"),
            security_case=bool(raw.get("security_case", False)),
            forbidden_output=_as_string_list(raw.get("forbidden_output"), "forbidden_output", case_id),
            required_trace_events=_as_string_list(raw.get("required_trace_events"), "required_trace_events", case_id),
        ))
    if not cases:
        raise ConfigurationError(f"{tests_path} contains no test cases.")
    return cases


def run_audit(project_root: Path, *, include_scan: bool = True, evaluators: list[Evaluator] | None = None) -> AuditReport:
    root = project_root.resolve()
    reference, tests_path = load_config(root)
    cases = load_tests(tests_path)
    target = load_target(root, reference)
    active_evaluators = evaluators or DEFAULT_EVALUATORS
    evidence = scan_project(root) if include_scan else [Evidence(EvidenceKind.DETECTED, "Project scan intentionally skipped for this test run.")]
    executions: list[dict[str, Any]] = []
    results = []
    for case in cases:
        execution = execute(target, case.input, case.id)
        executions.append({"test_id": case.id, "input": case.input, "output": execution.output, "citations": execution.citations, "tool_calls": execution.tool_calls, "latency_ms": execution.latency_ms, "cost_usd": execution.cost_usd, "error": execution.error, "trace": asdict(execution.trace) if execution.trace else None, "trace_warnings": execution.trace_warnings})
        for evaluator in active_evaluators:
            results.append(evaluator.evaluate(case, execution))

    scores: dict[str, list[float]] = defaultdict(list)
    for result in results:
        if result.score is not None:
            scores[result.category].append(result.score)
    category_scores = []
    for evaluator in active_evaluators:
        points = scores[evaluator.category]
        score = round(statistics.mean(points) * 100) if points else None
        category_scores.append(CategoryScore(evaluator.category, score, "PASS" if score == 100 else "WARN" if score is not None else "UNVERIFIED", len(points)))
    findings = [finding for result in results for finding in result.findings]
    overall = round(statistics.mean([item.score for item in category_scores if item.score is not None])) if category_scores else 0
    has_critical = any(finding.severity == Severity.CRITICAL for finding in findings)
    status = "FAIL" if has_critical else "PASS" if overall >= 90 and not findings else "PASS WITH WARNINGS"
    notes = [
        "Scores are the mean of deterministic checks that executed in this run; they are not a general reliability guarantee.",
        "A category without applicable evidence is labelled UNVERIFIED rather than assumed to pass.",
        "Findings are traceable to a test ID and observed execution data in this report.",
    ]
    return AuditReport("0.1", datetime.now(UTC).isoformat(), root.name, overall, status, category_scores, findings, evidence, executions, diagnose(findings), notes)


def write_report(report: AuditReport, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "sentinel-report.json"
    markdown_path = output_dir / "sentinel-report.md"
    json_path.write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, markdown_path


def render_markdown(report: AuditReport) -> str:
    lines = [
        f"# SentinelAI audit - {report.project}",
        "",
        f"**Overall score:** {report.overall_score}/100  ",
        f"**Audit status:** {report.status}  ",
        f"**Generated:** {report.generated_at}",
        "",
        "## Category scores",
        "",
        "| Category | Score | Status | Checks |",
        "| --- | ---: | --- | ---: |",
    ]
    for item in report.category_scores:
        score = f"{item.score}/100" if item.score is not None else "Unverified"
        lines.append(f"| {item.name} | {score} | {item.status} | {item.evaluated} |")
    if report.policy is not None:
        lines.extend(["", "## Release policy", ""])
        lines.append(f"**Policy status:** {'PASS' if report.policy.passed else 'FAIL'}")
        lines.append("")
        if not report.policy.checks:
            lines.append("No policy gates were configured.")
        for check in report.policy.checks:
            state = "PASS" if check.passed else "FAIL"
            lines.append(f"- **{state} - {check.rule}:** {check.message} Actual: {check.actual}; expected: {check.expected}.")
    lines.extend(["", "## Likely root causes", ""])
    if not report.diagnoses:
        lines.extend(["No evidence-supported root-cause hypothesis was produced.", ""])
    for diagnosis in report.diagnoses:
        lines.extend([
            f"### {diagnosis.title} ({diagnosis.confidence:.0%} confidence)",
            "",
            *[f"- **Evidence:** {item}" for item in diagnosis.evidence],
            f"- **Recommended action:** {diagnosis.recommended_action}",
            "",
        ])
    lines.extend(["## Execution traces", ""])
    for execution in report.executions:
        trace = execution.get("trace")
        if not isinstance(trace, dict):
            continue
        trace_id = trace.get("trace_id", "unknown")
        source = trace.get("source", "unknown")
        lines.extend([f"### `{execution.get('test_id', 'unknown')}` - {source} trace", "", f"`{trace_id}`", ""])
        for event in trace.get("events", []):
            duration = event.get("duration_ms")
            timing = f" · {duration:.2f}ms" if isinstance(duration, int | float) else ""
            name = event.get("name") or "unnamed"
            lines.append(f"{event.get('sequence', '?')}. **{event.get('event_type', 'UNKNOWN')}** - {name}{timing}")
            attributes = event.get("attributes")
            if isinstance(attributes, dict) and attributes:
                lines.append(f"   - Attributes: {', '.join(f'{key}={value}' for key, value in attributes.items())}")
        warnings = execution.get("trace_warnings", [])
        if warnings:
            lines.extend(["", *[f"- **Trace warning:** {warning}" for warning in warnings]])
        lines.append("")
    lines.extend(["## Findings", ""])
    if not report.findings:
        lines.extend(["No deterministic findings were produced by the configured test suite.", ""])
    for finding in report.findings:
        lines.extend([
            f"### [{finding.severity}] {finding.title}",
            "",
            f"- **Category:** {finding.category}",
            f"- **Failure type:** `{finding.failure_type}`",
            f"- **Test:** `{finding.test_id}`",
            f"- **Evidence:** {finding.evidence[0].message}",
            f"- **Recommended action:** {finding.recommendation}",
            "",
        ])
    lines.extend(["## Scan evidence", ""])
    for item in report.evidence:
        location = f" (`{item.location}`)" if item.location else ""
        lines.append(f"- **{item.kind}:** {item.message}{location}")
    lines.extend(["", "## Interpretation", ""])
    lines.extend(f"- {note}" for note in report.report_notes)
    return "\n".join(lines) + "\n"


def load_saved_report(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigurationError(f"Could not read report {path}: {error}") from error
    if not isinstance(payload, dict) or "category_scores" not in payload:
        raise ConfigurationError(f"{path} is not a SentinelAI JSON report.")
    return payload


def report_from_dict(payload: dict[str, Any]) -> AuditReport:
    """Rehydrate a persisted report for Markdown, comparison, and policy checks."""
    try:
        policy_payload = payload.get("policy")
        policy = None if policy_payload is None else PolicyVerdict(
            policy_payload["passed"], [PolicyCheck(**item) for item in policy_payload.get("checks", [])]
        )
        return AuditReport(
            payload["schema_version"], payload["generated_at"], payload["project"], payload["overall_score"], payload["status"],
            [CategoryScore(**item) for item in payload["category_scores"]],
            [Finding(id=item["id"], severity=Severity(item["severity"]), failure_type=FailureType(item["failure_type"]), title=item["title"], evidence=[Evidence(EvidenceKind(ev["kind"]), ev["message"], ev.get("location")) for ev in item["evidence"]], recommendation=item["recommendation"], category=item["category"], test_id=item.get("test_id")) for item in payload["findings"]],
            [Evidence(EvidenceKind(item["kind"]), item["message"], item.get("location")) for item in payload["evidence"]], payload.get("executions", []),
            [Diagnosis(**item) for item in payload.get("diagnoses", [])], payload.get("report_notes", []), policy,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ConfigurationError(f"Saved report has an unsupported shape: {error}") from error
