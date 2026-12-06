"""Portable, deterministic release policy and baseline management."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sentinel.models import AuditReport, PolicyCheck, PolicyVerdict, Severity


class PolicyConfigurationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Policy:
    min_score: int | None = None
    critical_failures: int | None = None
    max_overall_drop: int | None = None
    max_category_drop: int | None = None


def _integer(value: Any, key: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 100:
        raise PolicyConfigurationError(f"{key} must be an integer from 0 to 100.")
    return value


def _table(config: dict[str, Any], key: str) -> dict[str, Any]:
    value = config.get(key, {})
    if not isinstance(value, dict):
        raise PolicyConfigurationError(f"[{key}] must be a table.")
    return value


def load_policy(config_path: Path) -> Policy:
    """Load the small, intentionally explicit policy surface from TOML."""
    try:
        with config_path.open("rb") as handle:
            config = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise PolicyConfigurationError(f"Could not read policy configuration: {error}") from error
    quality = _table(config, "quality")
    security = _table(config, "security")
    regression = _table(config, "regression")
    return Policy(
        min_score=_integer(quality.get("min_score"), "quality.min_score"),
        critical_failures=_integer(security.get("critical_failures"), "security.critical_failures"),
        max_overall_drop=_integer(regression.get("max_overall_drop"), "regression.max_overall_drop"),
        max_category_drop=_integer(regression.get("max_category_drop"), "regression.max_category_drop"),
    )


def _check(rule: str, passed: bool, actual: str, expected: str, message: str) -> PolicyCheck:
    return PolicyCheck(rule, passed, actual, expected, message)


def _scores(report: AuditReport) -> dict[str, int | None]:
    return {item.name: item.score for item in report.category_scores}


def evaluate_policy(report: AuditReport, policy: Policy, baseline: AuditReport | None = None) -> PolicyVerdict:
    """Evaluate only explicitly configured gates; never infer a passing policy."""
    checks: list[PolicyCheck] = []
    if policy.min_score is not None:
        checks.append(_check(
            "quality.min_score", report.overall_score >= policy.min_score,
            f"{report.overall_score}/100", f">= {policy.min_score}/100",
            "Overall score meets the configured quality floor." if report.overall_score >= policy.min_score else "Overall score is below the configured quality floor.",
        ))
    if policy.critical_failures is not None:
        critical = sum(item.severity == Severity.CRITICAL for item in report.findings)
        checks.append(_check(
            "security.critical_failures", critical <= policy.critical_failures,
            str(critical), f"<= {policy.critical_failures}",
            "Critical-finding allowance is respected." if critical <= policy.critical_failures else "Critical-finding allowance is exceeded.",
        ))
    if baseline is not None:
        overall_drop = baseline.overall_score - report.overall_score
        if policy.max_overall_drop is not None:
            checks.append(_check(
                "regression.max_overall_drop", overall_drop <= policy.max_overall_drop,
                f"{overall_drop:+d} points", f"<= {policy.max_overall_drop} points",
                "Overall score has not regressed beyond the configured budget." if overall_drop <= policy.max_overall_drop else "Overall score regressed beyond the configured budget.",
            ))
        if policy.max_category_drop is not None:
            before, after = _scores(baseline), _scores(report)
            for category in sorted(set(before) | set(after)):
                baseline_score, candidate_score = before.get(category), after.get(category)
                if baseline_score is None or candidate_score is None:
                    continue
                drop = baseline_score - candidate_score
                checks.append(_check(
                    f"regression.max_category_drop:{category}", drop <= policy.max_category_drop,
                    f"{drop:+d} points", f"<= {policy.max_category_drop} points",
                    f"{category} is within its regression budget." if drop <= policy.max_category_drop else f"{category} regressed beyond its regression budget.",
                ))
    return PolicyVerdict(all(item.passed for item in checks), checks)


_BASELINE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def baseline_path(project_root: Path, name: str) -> Path:
    if not _BASELINE_NAME.fullmatch(name):
        raise PolicyConfigurationError("Baseline names may contain letters, numbers, '.', '_', and '-' only.")
    return project_root / ".sentinel" / "baselines" / f"{name}.json"


def write_baseline(report: AuditReport, project_root: Path, name: str, *, replace: bool = False) -> Path:
    destination = baseline_path(project_root, name)
    if destination.exists() and not replace:
        raise PolicyConfigurationError(f"Baseline '{name}' already exists. Use --replace only after reviewing the new report.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = report.to_dict()
    payload["baseline"] = {"name": name, "source_generated_at": report.generated_at}
    destination.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return destination
