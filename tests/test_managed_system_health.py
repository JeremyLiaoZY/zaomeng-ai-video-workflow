from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent_runtime.cost_authorization import (
    PAID_IMAGE_ENV,
    paid_image_authorization_status,
    require_paid_image_authorization,
)
from agent_runtime.managed_regression import run_managed_regressions
from agent_runtime.system_health import render_health_markdown, run_system_health


ROOT = Path(__file__).resolve().parents[1]


class ManagedSystemHealthTests(unittest.TestCase):
    def test_three_fixed_scenarios_complete_without_provider_calls(self) -> None:
        result = run_managed_regressions()
        self.assertTrue(result["passed"])
        self.assertEqual(result["scenario_count"], 3)
        self.assertEqual(result["provider_calls"], 0)
        self.assertEqual(result["persistent_project_files_created"], 0)
        self.assertEqual(
            [item["scenario_id"] for item in result["scenarios"]],
            ["short_drama_no_idea", "commercial_product_campaign", "stylized_animation"],
        )
        for scenario in result["scenarios"]:
            self.assertTrue(scenario["passed"], scenario)
            self.assertTrue(scenario["checks"]["zero_external_calls"])
            self.assertTrue(scenario["checks"]["zero_paid_generation"])

    def test_health_report_confirms_review_truth_split(self) -> None:
        report = run_system_health(ROOT, include_regressions=True)
        self.assertNotEqual(report["overall"], "fail")
        self.assertEqual(report["provider_calls"], 0)
        warning_ids = {
            item["check_id"] for item in report["findings"] if item["status"] == "warning"
        }
        self.assertNotIn("legacy_review_truth", warning_ids)
        self.assertNotIn("legacy_manifest_schema", warning_ids)
        review_truth = next(
            item for item in report["findings"] if item["check_id"] == "legacy_review_truth"
        )
        self.assertEqual(review_truth["status"], "pass")
        markdown = render_health_markdown(report)
        self.assertIn("三类零成本固定样片", markdown)
        self.assertIn("不冒充真实语义审片", markdown)

    def test_paid_image_requires_global_and_project_authorization(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            denied = paid_image_authorization_status(
                project,
                model="gpt-image-2",
                authorization_id="auth-test",
                environ={},
            )
            self.assertFalse(denied["allowed"])
            runtime = project / "05_runtime"
            runtime.mkdir()
            (runtime / "cost_authorization.json").write_text(
                json.dumps(
                    {
                        "version": "1.0",
                        "authorization_id": "auth-test",
                        "status": "approved",
                        "operation": "image_generation",
                        "model": "gpt-image-2",
                        "max_attempts": 2,
                        "approved_by": "user",
                    }
                ),
                encoding="utf-8",
            )
            allowed = require_paid_image_authorization(
                project,
                model="gpt-image-2",
                authorization_id="auth-test",
                environ={PAID_IMAGE_ENV: "1"},
            )
            self.assertTrue(allowed["allowed"])
            self.assertEqual(allowed["max_attempts"], 2)
            with self.assertRaises(PermissionError):
                require_paid_image_authorization(
                    project,
                    model="gpt-image-2",
                    authorization_id="wrong",
                    environ={PAID_IMAGE_ENV: "1"},
                )


if __name__ == "__main__":
    unittest.main()
