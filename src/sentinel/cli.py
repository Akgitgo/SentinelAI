"""Deliberately dependency-free command interface for the local auditor."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sentinel import __version__
from sentinel.engine import ConfigurationError, load_saved_report, render_markdown, report_from_dict, run_audit, write_report
from sentinel.policy import Policy, PolicyConfigurationError, baseline_path, evaluate_policy, load_policy, write_baseline

ACCENT = "\033[38;5;111m"
MUTED = "\033[38;5;245m"
RESET = "\033[0m"


def _color(text: str, code: str) -> str:
    return f"{code}{text}{RESET}" if sys.stdout.isatty() else text


def _print_summary(report: object) -> None:
    # Keep the terminal interface readable even with no external UI dependency.
    print(_color("\n  SENTINELAI  /  LOCAL RELIABILITY AUDIT", ACCENT))
    print("  " + "-" * 54)
    print(f"  Project       {report.project}")
    print(f"  Overall       {report.overall_score}/100")
    print(f"  Audit status  {report.status}")
    print("  " + "-" * 54)
    for item in report.category_scores:
        score = f"{item.score:>3}/100" if item.score is not None else "  unverified"
        print(f"  {item.name:<18} {score:<12} {item.status}")
    print("  " + "-" * 54)
    critical = sum(finding.severity == "CRITICAL" for finding in report.findings)
    print(f"  Findings      {len(report.findings)} total / {critical} critical\n")


def _print_policy(verdict: object) -> None:
    print(_color("  RELEASE POLICY", ACCENT))
    print("  " + "-" * 54)
    if not verdict.checks:
        print("  No policy gates configured.")
    for check in verdict.checks:
        state = "PASS" if check.passed else "FAIL"
        if len(check.rule) > 35:
            print(f"  {state:<5} {check.rule}")
            print(f"        Actual {check.actual}; expected {check.expected}")
        else:
            print(f"  {state:<5} {check.rule:<35} {check.actual:>10}")
    print(f"  Result        {'PASS' if verdict.passed else 'FAIL'}\n")


def _init_project(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    config = path / "sentinel.toml"
    tests = path / "sentinel-tests.jsonl"
    if config.exists() or tests.exists():
        raise ConfigurationError("Refusing to overwrite an existing sentinel.toml or sentinel-tests.jsonl.")
    config.write_text(
        '[target]\ncallable = "agent.py:run"\ntests = "sentinel-tests.jsonl"\n\n'
        '[quality]\nmin_score = 90\n\n'
        '[security]\ncritical_failures = 0\n\n'
        '[regression]\nmax_overall_drop = 5\nmax_category_drop = 5\n',
        encoding="utf-8",
    )
    tests.write_text(json.dumps({"id": "example-001", "input": "Hello", "expected_contains": ["Hello"], "max_latency_ms": 5000}) + "\n", encoding="utf-8")
    print(f"Created {config} and {tests}. Configure [target].callable before auditing.")


def _compare(first: object, second: object, policy: Policy) -> int:
    a = {item.name: item.score for item in first.category_scores}
    b = {item.name: item.score for item in second.category_scores}
    print("\n  SENTINELAI  /  REPORT COMPARISON")
    print("  " + "-" * 54)
    print(f"  {'Category':<22}{'Baseline':>10}{'Candidate':>11}{'Change':>10}")
    for name in sorted(set(a) | set(b)):
        before, after = a.get(name), b.get(name)
        delta = after - before if isinstance(before, int) and isinstance(after, int) else None
        fmt = lambda score: f"{score}/100" if score is not None else "-"
        change = f"{delta:+d}" if delta is not None else "-"
        print(f"  {name:<22}{fmt(before):>10}{fmt(after):>11}{change:>10}")
    print("  " + "-" * 54)
    verdict = evaluate_policy(second, policy, first)
    _print_policy(verdict)
    print(f"  {'REGRESSION DETECTED' if not verdict.passed else 'NO POLICY REGRESSION DETECTED'}\n")
    return 2 if not verdict.passed else 0


def _load_project_policy(root: Path) -> Policy:
    try:
        return load_policy(root / "sentinel.toml")
    except PolicyConfigurationError as error:
        raise ConfigurationError(str(error)) from error


def _load_baseline(root: Path, name: str) -> object:
    try:
        source = baseline_path(root, name)
    except PolicyConfigurationError as error:
        raise ConfigurationError(str(error)) from error
    if not source.is_file():
        raise ConfigurationError(f"No baseline named '{name}' exists. Create one with 'sentinel baseline {root} --name {name}'.")
    return report_from_dict(load_saved_report(source))


def _print_trace(payload: dict, test_id: str) -> None:
    execution = next((item for item in payload.get("executions", []) if item.get("test_id") == test_id), None)
    if not isinstance(execution, dict):
        raise ConfigurationError(f"No execution with test ID '{test_id}' exists in this report.")
    trace = execution.get("trace")
    if not isinstance(trace, dict):
        raise ConfigurationError(f"Test '{test_id}' has no captured trace in this report.")
    print(_color("\n  SENTINELAI  /  EXECUTION TRACE", ACCENT))
    print("  " + "-" * 54)
    print(f"  Test          {test_id}")
    print(f"  Trace         {trace.get('trace_id', 'unknown')}")
    print(f"  Source        {trace.get('source', 'unknown')}")
    print("  " + "-" * 54)
    for event in trace.get("events", []):
        duration = event.get("duration_ms")
        suffix = f" ({duration:.2f}ms)" if isinstance(duration, int | float) else ""
        print(f"  {event.get('sequence', '?'):>2}  {event.get('event_type', 'UNKNOWN'):<14} {event.get('name') or 'unnamed'}{suffix}")
        attributes = event.get("attributes")
        if isinstance(attributes, dict) and attributes:
            rendered = ", ".join(f"{key}={value}" for key, value in attributes.items())
            print(f"      {rendered}")
    for warning in execution.get("trace_warnings", []):
        print(f"  WARN  {warning}")
    print()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sentinel", description="Evidence-first local reliability audits for AI projects.")
    parser.add_argument("--version", action="version", version=f"SentinelAI {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Create a minimal Sentinel configuration.")
    init.add_argument("path", nargs="?", default=".")
    audit = commands.add_parser("audit", help="Scan, evaluate, and report on a local project.")
    audit.add_argument("path", nargs="?", default=".")
    audit.add_argument("--output-dir", help="Directory for reports (default: .sentinel/reports).")
    test = commands.add_parser("test", help="Evaluate the configured tests without scanning the project.")
    test.add_argument("path", nargs="?", default=".")
    test.add_argument("--output-dir", help="Directory for reports (default: .sentinel/reports).")
    test.add_argument("--baseline", help="Baseline name to enforce against this candidate.")
    audit.add_argument("--baseline", help="Baseline name to enforce against this candidate.")
    baseline = commands.add_parser("baseline", help="Save a passing report as a named regression baseline.")
    baseline.add_argument("path", nargs="?", default=".")
    baseline.add_argument("--name", default="default", help="Baseline name (default: default).")
    baseline.add_argument("--from-report", help="JSON report to save (default: .sentinel/reports/sentinel-report.json).")
    baseline.add_argument("--force", action="store_true", help="Allow saving a failed or policy-violating report.")
    baseline.add_argument("--replace", action="store_true", help="Replace an existing baseline after review.")
    report = commands.add_parser("report", help="Render Markdown from a saved Sentinel JSON report.")
    report.add_argument("json_report")
    report.add_argument("--output", help="Markdown output file (default: stdout).")
    trace = commands.add_parser("trace", help="Show one observable execution timeline from a saved report.")
    trace.add_argument("json_report")
    trace.add_argument("--test-id", required=True, help="Test ID whose trace should be shown.")
    compare = commands.add_parser("compare", help="Compare scores from a baseline and candidate report.")
    compare.add_argument("baseline")
    compare.add_argument("candidate")
    compare.add_argument("--config", help="sentinel.toml policy file. Without it, any category score drop fails.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "init":
            _init_project(Path(args.path))
            return 0
        if args.command in {"audit", "test"}:
            root = Path(args.path)
            report = run_audit(root, include_scan=args.command == "audit")
            policy = _load_project_policy(root)
            baseline = _load_baseline(root, args.baseline) if args.baseline else None
            report.policy = evaluate_policy(report, policy, baseline)
            output = Path(args.output_dir) if args.output_dir else root / ".sentinel" / "reports"
            json_path, markdown_path = write_report(report, output)
            _print_summary(report)
            _print_policy(report.policy)
            print(_color(f"  Evidence reports written to:\n  {json_path}\n  {markdown_path}\n", MUTED))
            return 2 if report.status == "FAIL" or not report.policy.passed else 0
        if args.command == "baseline":
            root = Path(args.path)
            source = Path(args.from_report) if args.from_report else root / ".sentinel" / "reports" / "sentinel-report.json"
            if not source.is_file():
                raise ConfigurationError(f"No saved report found at {source}. Run 'sentinel audit {root}' first or provide --from-report.")
            report = report_from_dict(load_saved_report(source))
            report.policy = evaluate_policy(report, _load_project_policy(root))
            if (report.status != "PASS" or not report.policy.passed) and not args.force:
                raise ConfigurationError("Refusing to save an unhealthy baseline. Resolve failures and policy gates first, or use --force with an explicit reason in your change record.")
            try:
                destination = write_baseline(report, root, args.name, replace=args.replace)
            except PolicyConfigurationError as error:
                raise ConfigurationError(str(error)) from error
            qualifier = "forced " if args.force and (report.status != "PASS" or not report.policy.passed) else ""
            print(f"Saved {qualifier}baseline '{args.name}' to {destination}")
            return 0
        if args.command == "report":
            payload = load_saved_report(Path(args.json_report))
            rendered = render_markdown(report_from_dict(payload))
            if args.output:
                Path(args.output).write_text(rendered, encoding="utf-8")
                print(f"Markdown report written to {args.output}")
            else:
                print(rendered, end="")
            return 0
        if args.command == "trace":
            _print_trace(load_saved_report(Path(args.json_report)), args.test_id)
            return 0
        if args.command == "compare":
            policy = load_policy(Path(args.config)) if args.config else Policy(max_category_drop=0)
            return _compare(report_from_dict(load_saved_report(Path(args.baseline))), report_from_dict(load_saved_report(Path(args.candidate))), policy)
    except (ConfigurationError, PolicyConfigurationError) as error:
        print(f"sentinel: configuration error: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"sentinel: audit could not complete: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 1
