from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sentinel.engine import load_saved_report, report_from_dict, run_audit
from sentinel.policy import PolicyConfigurationError, evaluate_policy, load_policy, write_baseline


ROOT = Path(__file__).parents[1]


class RegressionPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = ROOT / "examples" / "reliable_demo_agent"
        self.baseline = run_audit(self.project)
        self.policy = load_policy(self.project / "sentinel.toml")

    def test_passing_report_satisfies_quality_and_security_gates(self) -> None:
        verdict = evaluate_policy(self.baseline, self.policy)

        self.assertEqual(self.baseline.status, "PASS")
        self.assertTrue(verdict.passed)
        self.assertEqual({check.rule for check in verdict.checks}, {"quality.min_score", "security.critical_failures"})

    def test_category_regression_fails_its_configured_budget(self) -> None:
        degraded_categories = [
            replace(item, score=60, status="WARN") if item.name == "Grounding" else item
            for item in self.baseline.category_scores
        ]
        candidate = replace(self.baseline, overall_score=85, category_scores=degraded_categories)

        verdict = evaluate_policy(candidate, self.policy, self.baseline)
        failures = {check.rule for check in verdict.checks if not check.passed}

        self.assertFalse(verdict.passed)
        self.assertIn("regression.max_overall_drop", failures)
        self.assertIn("regression.max_category_drop:Grounding", failures)

    def test_baseline_is_portable_and_rehydratable(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            destination = write_baseline(self.baseline, root, "release-1")
            restored = report_from_dict(load_saved_report(destination))
            with self.assertRaises(PolicyConfigurationError):
                write_baseline(self.baseline, root, "release-1")
            self.assertEqual(write_baseline(self.baseline, root, "release-1", replace=True), destination)

        self.assertEqual(destination.name, "release-1.json")
        self.assertEqual(restored.overall_score, 100)
        self.assertEqual(restored.project, "reliable_demo_agent")
