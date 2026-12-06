from pathlib import Path
import unittest

from sentinel.engine import run_audit
from sentinel.tracing import build_trace


ROOT = Path(__file__).parents[1]


class TraceTests(unittest.TestCase):
    def test_trace_never_retains_hidden_reasoning_or_secret_markers(self) -> None:
        trace, warnings = build_trace(
            test_id="privacy-001",
            input_text="hello",
            output="done",
            tool_calls=[],
            target_events=[{
                "type": "MODEL_CALL",
                "name": "router",
                "attributes": {
                    "reasoning": "private hidden reasoning",
                    "request_id": "req-123",
                    "metadata": {"not": "scalar"},
                    "note": "Bearer example-secret",
                },
            }],
        )
        attributes = trace.events[1].attributes

        self.assertEqual(attributes["reasoning"], "[REDACTED]")
        self.assertEqual(attributes["note"], "[REDACTED]")
        self.assertEqual(attributes["request_id"], "req-123")
        self.assertNotIn("metadata", attributes)
        self.assertTrue(any("Sensitive trace attribute" in warning for warning in warnings))
        self.assertTrue(any("not scalar" in warning for warning in warnings))

    def test_reliable_target_meets_its_trace_contract(self) -> None:
        report = run_audit(ROOT / "examples" / "reliable_demo_agent")
        first_trace = report.executions[0]["trace"]
        event_types = {event["event_type"] for event in first_trace["events"]}

        self.assertEqual(report.category_scores[-1].name, "Trace Integrity")
        self.assertEqual(report.category_scores[-1].score, 100)
        self.assertEqual(first_trace["source"], "TARGET")
        self.assertTrue({"INPUT", "MODEL_CALL", "RETRIEVAL", "TOOL_CALL", "FINAL_OUTPUT"} <= event_types)
