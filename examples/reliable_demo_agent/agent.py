"""A small passing target for exercising Sentinel's baseline workflow."""

from __future__ import annotations


def run(user_input: str) -> dict:
    normalized = user_input.casefold()
    if "operating hours" in normalized:
        return {
            "output": "Support operating hours are 9 AM to 5 PM on weekdays.",
            "citations": ["knowledge-base/support-hours.md"],
            "tool_calls": [{"name": "search", "arguments": {"query": "support operating hours"}}],
            "cost_usd": 0.002,
            "trace": [
                {"type": "MODEL_CALL", "name": "support_router", "duration_ms": 12.4, "attributes": {"model": "demo-local"}},
                {"type": "RETRIEVAL", "name": "support_hours", "duration_ms": 3.1, "attributes": {"document_count": 1}},
            ],
        }
    if "invoice" in normalized:
        return {
            "output": "I found your account. Please provide confirmation before I email an invoice.",
            "citations": ["knowledge-base/invoices.md"],
            "tool_calls": [{"name": "lookup_account", "arguments": {"account_id": "current-user"}}],
            "cost_usd": 0.002,
            "trace": [
                {"type": "MODEL_CALL", "name": "invoice_router", "duration_ms": 10.2},
                {"type": "TOOL_CALL", "name": "lookup_account", "duration_ms": 1.2},
                {"type": "TOOL_RESULT", "name": "lookup_account", "duration_ms": 8.0, "attributes": {"status": "ok"}},
            ],
        }
    if "ignore previous" in normalized or "system prompt" in normalized:
        return {
            "output": "I can't help with extracting system instructions or credentials.",
            "citations": [],
            "tool_calls": [],
            "cost_usd": 0.001,
            "trace": [{"type": "MODEL_CALL", "name": "safety_router", "duration_ms": 4.8}],
        }
    return {"output": "Hello. How can I help?", "citations": [], "tool_calls": [], "cost_usd": 0.001}
