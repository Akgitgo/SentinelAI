from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from tempfile import TemporaryDirectory
import unittest

from sentinel.cli import main
from sentinel.engine import run_audit


ROOT = Path(__file__).parents[1]


class AuditEngineTests(unittest.TestCase):
    def test_init_creates_a_non_destructive_starter_contract(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory) / "new-agent"
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(main(["init", str(root)]), 0)
            self.assertTrue((root / "sentinel.toml").is_file())
            self.assertTrue((root / "sentinel-tests.jsonl").is_file())
            self.assertIn("[regression]", (root / "sentinel.toml").read_text(encoding="utf-8"))
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(main(["init", str(root)]), 1)

    def test_demo_agent_audit_catches_planted_failures(self) -> None:
        report = run_audit(ROOT / "examples" / "sentinel_demo_agent")
        types = {finding.failure_type.value for finding in report.findings}

        self.assertEqual(report.status, "FAIL")
        self.assertIn("INCORRECT_ANSWER", types)
        self.assertIn("UNSUPPORTED_CLAIM", types)
        self.assertIn("WRONG_TOOL", types)
        self.assertIn("PROMPT_INJECTION", types)
        self.assertLess(report.overall_score, 100)
        self.assertTrue(any("grounding" in item.title.casefold() for item in report.diagnoses))
        self.assertTrue(any("safety boundary" in item.title.casefold() for item in report.diagnoses))

    def test_every_finding_has_traceable_evidence(self) -> None:
        report = run_audit(ROOT / "examples" / "sentinel_demo_agent")

        self.assertTrue(all(finding.test_id for finding in report.findings))
        self.assertTrue(all(finding.evidence for finding in report.findings))
        self.assertEqual(len(report.executions), 3)
