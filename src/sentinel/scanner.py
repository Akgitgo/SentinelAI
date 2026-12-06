"""Conservative filesystem inspection. Facts are labelled by certainty."""

from __future__ import annotations

from pathlib import Path

from sentinel.models import Evidence, EvidenceKind

IGNORE_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".sentinel", "dist", "build"}
AI_SIGNALS = {
    "openai": "OpenAI provider reference",
    "anthropic": "Anthropic provider reference",
    "google.generativeai": "Gemini provider reference",
    "langchain": "LangChain framework reference",
    "langgraph": "LangGraph framework reference",
    "llama_index": "LlamaIndex framework reference",
    "mcp": "Model Context Protocol reference",
}


def _is_included(path: Path) -> bool:
    return not any(part in IGNORE_DIRS for part in path.parts)


def scan_project(root: Path) -> list[Evidence]:
    """Return only observable signals; do not infer behavior from filenames."""
    evidence: list[Evidence] = []
    files = [path for path in root.rglob("*") if path.is_file() and _is_included(path.relative_to(root))]
    relative = {path.relative_to(root).as_posix() for path in files}

    evidence.append(Evidence(EvidenceKind.DETECTED, f"Scanned {len(files)} files.", "."))
    if any(name.lower().startswith("readme") for name in relative):
        evidence.append(Evidence(EvidenceKind.DETECTED, "Project documentation file found."))
    else:
        evidence.append(Evidence(EvidenceKind.DETECTED, "No README-style project documentation file found."))
    if any(path.startswith("tests/") or path.startswith("test_") for path in relative):
        evidence.append(Evidence(EvidenceKind.DETECTED, "Test files or a tests directory found."))
    else:
        evidence.append(Evidence(EvidenceKind.DETECTED, "No conventional test directory or test file found."))
    if "pyproject.toml" in relative or "requirements.txt" in relative:
        evidence.append(Evidence(EvidenceKind.DETECTED, "Python dependency metadata found."))
    if "package.json" in relative:
        evidence.append(Evidence(EvidenceKind.DETECTED, "JavaScript dependency metadata found."))
    if ".env.example" in relative:
        evidence.append(Evidence(EvidenceKind.DETECTED, "Environment variable template found."))

    for path in files:
        if path.suffix not in {".py", ".ts", ".tsx", ".js", ".mjs", ".md", ".toml", ".yaml", ".yml"} or path.stat().st_size > 1_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
        except OSError:
            continue
        for token, label in AI_SIGNALS.items():
            if token in text:
                evidence.append(Evidence(EvidenceKind.DETECTED, label, path.relative_to(root).as_posix()))

    if not any(item.message.endswith("reference") for item in evidence):
        evidence.append(Evidence(EvidenceKind.UNVERIFIED, "No known AI framework or provider was detected by this lightweight scanner."))
    evidence.append(Evidence(EvidenceKind.UNVERIFIED, "Static scanning cannot prove security, correctness, or production readiness."))
    return evidence

