"""Load explicitly configured local targets and normalize observable output."""

from __future__ import annotations

import importlib.util
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sentinel.models import Execution
from sentinel.tracing import build_trace


class TargetLoadError(RuntimeError):
    pass


def load_target(project_root: Path, reference: str) -> Callable[[str], dict[str, Any]]:
    """Load `<relative_file>:<callable>`; this is intentional local-code execution."""
    try:
        filename, callable_name = reference.rsplit(":", 1)
    except ValueError as error:
        raise TargetLoadError("target must use the form 'relative_file.py:callable_name'.") from error
    file_path = (project_root / filename).resolve()
    if not file_path.is_relative_to(project_root.resolve()) or not file_path.is_file():
        raise TargetLoadError(f"Configured target '{filename}' is not a file inside the project.")
    spec = importlib.util.spec_from_file_location("sentinel_target", file_path)
    if spec is None or spec.loader is None:
        raise TargetLoadError(f"Could not load target module: {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    target = getattr(module, callable_name, None)
    if not callable(target):
        raise TargetLoadError(f"Configured target '{callable_name}' is not callable.")
    return target


def execute(target: Callable[[str], dict[str, Any]], test_input: str, test_id: str) -> Execution:
    started = time.perf_counter()
    try:
        raw = target(test_input)
        elapsed = (time.perf_counter() - started) * 1000
        if not isinstance(raw, dict):
            raise TypeError("Target must return a mapping.")
        tool_calls = raw.get("tool_calls", [])
        if not isinstance(tool_calls, list):
            raise TypeError("'tool_calls' must be a list.")
        output = str(raw.get("output", ""))
        citations = [str(item) for item in raw.get("citations", [])]
        trace, trace_warnings = build_trace(test_id=test_id, input_text=test_input, output=output, tool_calls=tool_calls, target_events=raw.get("trace"))
        return Execution(
            output=output,
            citations=citations,
            tool_calls=tool_calls,
            latency_ms=round(elapsed, 2),
            cost_usd=float(raw["cost_usd"]) if raw.get("cost_usd") is not None else None,
            trace=trace,
            trace_warnings=trace_warnings,
        )
    except Exception as error:  # captured as auditable evidence, not swallowed
        elapsed = (time.perf_counter() - started) * 1000
        trace, trace_warnings = build_trace(test_id=test_id, input_text=test_input, output="", tool_calls=[], target_events=None)
        return Execution("", [], [], round(elapsed, 2), None, f"{type(error).__name__}: {error}", trace, trace_warnings)
