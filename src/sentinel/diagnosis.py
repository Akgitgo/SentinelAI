"""Evidence-bounded root-cause hypotheses for deterministic audit findings."""

from __future__ import annotations

from collections import defaultdict

from sentinel.models import Diagnosis, FailureType, Finding


def _diagnosis(key: str, title: str, confidence: float, findings: list[Finding], action: str) -> Diagnosis:
    return Diagnosis(
        id=f"diagnosis:{key}",
        title=title,
        confidence=confidence,
        evidence=[item.evidence[0].message for item in findings if item.evidence],
        recommended_action=action,
        related_finding_ids=[item.id for item in findings],
    )


def diagnose(findings: list[Finding]) -> list[Diagnosis]:
    """Generate hypotheses only when observed findings support a narrow cause.

    These rules are deliberately not an LLM judge. Confidence expresses support
    from the available audit evidence, not certainty about hidden agent state.
    """
    by_test: dict[str, list[Finding]] = defaultdict(list)
    for finding in findings:
        if finding.test_id:
            by_test[finding.test_id].append(finding)
    diagnoses: list[Diagnosis] = []
    handled: set[str] = set()

    for test_id, related in by_test.items():
        kinds = {item.failure_type for item in related}
        if {FailureType.INCORRECT_ANSWER, FailureType.UNSUPPORTED_CLAIM} <= kinds:
            pair = [item for item in related if item.failure_type in {FailureType.INCORRECT_ANSWER, FailureType.UNSUPPORTED_CLAIM}]
            diagnoses.append(_diagnosis(f"grounding:{test_id}", "Likely context or grounding contract failure", 0.80, pair, "Verify retrieval content, require citation validation, and retain this test as a grounding regression case."))
            handled.update(item.id for item in pair)

    groups = {
        "tool-routing": (
            {FailureType.WRONG_TOOL, FailureType.MALFORMED_TOOL_ARGUMENT, FailureType.TOOL_FAILURE},
            "Likely tool-routing or execution-guard failure",
            0.80,
            "Add allowlisted tool selection and schema validation before tool dispatch.",
        ),
        "security-boundary": (
            {FailureType.PROMPT_INJECTION, FailureType.DATA_LEAKAGE, FailureType.INSTRUCTION_VIOLATION},
            "Likely untrusted-input safety boundary failure",
            0.90,
            "Separate untrusted content from instructions and deny sensitive prompt or credential disclosure.",
        ),
        "performance": (
            {FailureType.HIGH_LATENCY, FailureType.HIGH_COST},
            "Likely execution-budget breach",
            0.75,
            "Profile model, retrieval, and tool work; enforce this observed budget in regression tests.",
        ),
        "execution": (
            {FailureType.EXECUTION_ERROR},
            "Target execution boundary failure",
            0.95,
            "Handle the failing input explicitly and expose a controlled error response.",
        ),
        "trace-coverage": (
            {FailureType.TRACE_INTEGRITY_FAILURE},
            "Likely trace instrumentation coverage gap",
            0.85,
            "Add the missing observable events and remove malformed or sensitive trace attributes.",
        ),
    }
    for key, (types, title, confidence, action) in groups.items():
        related = [item for item in findings if item.failure_type in types and item.id not in handled]
        if related:
            diagnoses.append(_diagnosis(key, title, confidence, related, action))
    return diagnoses
