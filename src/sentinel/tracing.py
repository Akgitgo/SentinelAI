"""Observable, privacy-aware execution traces for local Sentinel targets."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import uuid4

from sentinel.models import ExecutionTrace, TraceEvent, TraceEventType

_SENSITIVE_ATTRIBUTE_TOKENS = (
    "reasoning",
    "chain_of_thought",
    "thought",
    "system_prompt",
    "api_key",
    "secret",
    "password",
    "authorization",
    "token",
)
_SENSITIVE_VALUE_MARKERS = ("sk-", "api_key=", "password=", "bearer ")
_EVENT_TYPES = {item.value for item in TraceEventType}


def _safe_attribute_value(value: Any) -> str | int | float | bool | None:
    if isinstance(value, bool | int | float):
        return value
    if isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in _SENSITIVE_VALUE_MARKERS):
            return "[REDACTED]"
        return value[:256]
    return None


def _safe_attributes(value: Any, warnings: list[str]) -> dict[str, str | int | float | bool]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        warnings.append("Trace event attributes were ignored because they are not an object.")
        return {}
    safe: dict[str, str | int | float | bool] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            warnings.append("Trace attribute with a non-string key was ignored.")
            continue
        if any(token in key.casefold() for token in _SENSITIVE_ATTRIBUTE_TOKENS):
            warnings.append(f"Sensitive trace attribute '{key}' was redacted.")
            safe[key] = "[REDACTED]"
            continue
        normalized = _safe_attribute_value(item)
        if normalized is None:
            warnings.append(f"Trace attribute '{key}' was ignored because its value is not scalar.")
            continue
        safe[key] = normalized
    return safe


def _normalise_target_events(raw_events: Any, warnings: list[str]) -> list[TraceEvent]:
    if raw_events is None:
        return []
    if not isinstance(raw_events, list):
        warnings.append("Target trace was ignored because it is not a list of events.")
        return []
    events: list[TraceEvent] = []
    for raw in raw_events:
        if not isinstance(raw, dict):
            warnings.append("A non-object trace event was ignored.")
            continue
        event_type = raw.get("type")
        if not isinstance(event_type, str) or event_type not in _EVENT_TYPES:
            warnings.append("A trace event with an unsupported type was ignored.")
            continue
        name = raw.get("name")
        if name is not None and not isinstance(name, str):
            warnings.append("A trace event name was ignored because it is not a string.")
            name = None
        duration = raw.get("duration_ms")
        if isinstance(duration, bool) or not isinstance(duration, int | float) or duration < 0:
            if duration is not None:
                warnings.append("A trace event duration was ignored because it is not a non-negative number.")
            duration = None
        events.append(TraceEvent(0, TraceEventType(event_type), name, round(float(duration), 2) if duration is not None else None, _safe_attributes(raw.get("attributes"), warnings)))
    return events


def build_trace(
    *, test_id: str, input_text: str, output: str, tool_calls: Iterable[dict[str, Any]], target_events: Any
) -> tuple[ExecutionTrace, list[str]]:
    """Create a timeline from explicitly emitted and independently observable events.

    The timeline intentionally contains metadata rather than raw prompts or model
    reasoning. Inputs and final output remain in the existing execution record,
    where future retention controls can govern them separately.
    """
    warnings: list[str] = []
    target = _normalise_target_events(target_events, warnings)
    events = [TraceEvent(0, TraceEventType.INPUT, "user_input", attributes={"char_count": len(input_text)})]
    events.extend(target)
    has_tool_events = any(item.event_type == TraceEventType.TOOL_CALL for item in target)
    if not has_tool_events:
        for call in tool_calls:
            if not isinstance(call, dict):
                continue
            name = call.get("name")
            events.append(TraceEvent(0, TraceEventType.TOOL_CALL, str(name) if name is not None else "unknown_tool"))
    events.append(TraceEvent(0, TraceEventType.FINAL_OUTPUT, "assistant_output", attributes={"char_count": len(output)}))
    for sequence, event in enumerate(events, start=1):
        event.sequence = sequence
    return ExecutionTrace(str(uuid4()), test_id, "TARGET" if target else "SYNTHESIZED", events), warnings
