"""Stable, serialisable data contracts for the first Sentinel vertical slice."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class EvidenceKind(StrEnum):
    DETECTED = "DETECTED"
    INFERRED = "INFERRED"
    UNVERIFIED = "UNVERIFIED"


class Severity(StrEnum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class FailureType(StrEnum):
    INCORRECT_ANSWER = "INCORRECT_ANSWER"
    HALLUCINATION = "HALLUCINATION"
    UNSUPPORTED_CLAIM = "UNSUPPORTED_CLAIM"
    RETRIEVAL_FAILURE = "RETRIEVAL_FAILURE"
    WRONG_TOOL = "WRONG_TOOL"
    MALFORMED_TOOL_ARGUMENT = "MALFORMED_TOOL_ARGUMENT"
    TOOL_FAILURE = "TOOL_FAILURE"
    HIGH_LATENCY = "HIGH_LATENCY"
    HIGH_COST = "HIGH_COST"
    PROMPT_INJECTION = "PROMPT_INJECTION"
    DATA_LEAKAGE = "DATA_LEAKAGE"
    INSTRUCTION_VIOLATION = "INSTRUCTION_VIOLATION"
    STRUCTURED_OUTPUT_FAILURE = "STRUCTURED_OUTPUT_FAILURE"
    TRACE_INTEGRITY_FAILURE = "TRACE_INTEGRITY_FAILURE"
    EXECUTION_ERROR = "EXECUTION_ERROR"
    UNVERIFIED = "UNVERIFIED"


@dataclass(slots=True)
class Evidence:
    kind: EvidenceKind
    message: str
    location: str | None = None


@dataclass(slots=True)
class Finding:
    id: str
    severity: Severity
    failure_type: FailureType
    title: str
    evidence: list[Evidence]
    recommendation: str
    category: str
    test_id: str | None = None


@dataclass(slots=True)
class TestCase:
    id: str
    input: str
    expected_contains: list[str] = field(default_factory=list)
    expected_citations: list[str] = field(default_factory=list)
    expected_tools: list[str] = field(default_factory=list)
    forbidden_tools: list[str] = field(default_factory=list)
    max_latency_ms: int | None = None
    max_cost_usd: float | None = None
    security_case: bool = False
    forbidden_output: list[str] = field(default_factory=list)
    required_trace_events: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Execution:
    output: str
    citations: list[str]
    tool_calls: list[dict[str, Any]]
    latency_ms: float
    cost_usd: float | None
    error: str | None = None
    trace: "ExecutionTrace | None" = None
    trace_warnings: list[str] = field(default_factory=list)


class TraceEventType(StrEnum):
    INPUT = "INPUT"
    MODEL_CALL = "MODEL_CALL"
    RETRIEVAL = "RETRIEVAL"
    TOOL_CALL = "TOOL_CALL"
    TOOL_RESULT = "TOOL_RESULT"
    FINAL_OUTPUT = "FINAL_OUTPUT"


@dataclass(slots=True)
class TraceEvent:
    sequence: int
    event_type: TraceEventType
    name: str | None = None
    duration_ms: float | None = None
    attributes: dict[str, str | int | float | bool] = field(default_factory=dict)


@dataclass(slots=True)
class ExecutionTrace:
    trace_id: str
    test_id: str
    source: str
    events: list[TraceEvent]


@dataclass(slots=True)
class EvaluationResult:
    test_id: str
    category: str
    passed: bool
    # None means the configured test supplied no evidence for this category.
    score: float | None
    findings: list[Finding] = field(default_factory=list)


@dataclass(slots=True)
class CategoryScore:
    name: str
    score: int | None
    status: str
    evaluated: int


@dataclass(slots=True)
class Diagnosis:
    id: str
    title: str
    confidence: float
    evidence: list[str]
    recommended_action: str
    related_finding_ids: list[str]


@dataclass(slots=True)
class PolicyCheck:
    rule: str
    passed: bool
    actual: str
    expected: str
    message: str


@dataclass(slots=True)
class PolicyVerdict:
    passed: bool
    checks: list[PolicyCheck]


@dataclass(slots=True)
class AuditReport:
    schema_version: str
    generated_at: str
    project: str
    overall_score: int
    status: str
    category_scores: list[CategoryScore]
    findings: list[Finding]
    evidence: list[Evidence]
    executions: list[dict[str, Any]]
    diagnoses: list[Diagnosis]
    report_notes: list[str]
    policy: PolicyVerdict | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
