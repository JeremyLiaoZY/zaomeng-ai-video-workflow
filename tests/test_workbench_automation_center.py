from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WorkbenchAutomationCenterContractTests(unittest.TestCase):
    def test_workbench_exposes_truthful_final_video_boundary(self) -> None:
        page = (ROOT / "workflow_mvp" / "static" / "index.html").read_text(encoding="utf-8")
        server = (ROOT / "workflow_mvp" / "server.py").read_text(encoding="utf-8")

        self.assertIn('data-view="automation"', page)
        self.assertIn("自动到成片，不自动发布", page)
        self.assertIn("零成本全链演练", page)
        self.assertIn('fetch("/api/system/zero-cost-executor-check"', page)
        self.assertIn("真实=' + Number(activeRun.provider_calls", page)
        self.assertIn("模拟=' + Number(activeRun.simulation_adapter_calls", page)
        self.assertIn('path.endswith("/automation/prepare")', server)
        self.assertIn('path == "/api/system/zero-cost-executor-check"', server)
        self.assertIn("run_zero_cost_pipeline_acceptance", server)
        self.assertIn('"paid_operations_executed": False', server)
        self.assertIn('"provider_execution": public_execution_snapshot(project_dir)', server)

    def test_public_automation_keeps_cost_and_publication_boundaries(self) -> None:
        provider = (ROOT / "agent_runtime" / "provider_execution.py").read_text(
            encoding="utf-8"
        )
        server = (ROOT / "workflow_mvp" / "server.py").read_text(encoding="utf-8")
        self.assertIn('"paid_operations_executed": False', server)
        self.assertIn("cost_authorization", provider)
        self.assertIn("project_authorization", provider)
        self.assertNotIn("automatic_publication", provider)


if __name__ == "__main__":
    unittest.main()
