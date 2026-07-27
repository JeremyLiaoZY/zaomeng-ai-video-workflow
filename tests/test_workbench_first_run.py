#!/usr/bin/env python3
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WorkbenchFirstRunContractTests(unittest.TestCase):
    def test_workbench_defaults_to_overview_and_has_truthful_empty_state(self) -> None:
        page = (ROOT / "workflow_mvp" / "static" / "index.html").read_text(encoding="utf-8")
        server = (ROOT / "workflow_mvp" / "server.py").read_text(encoding="utf-8")
        self.assertIn(': "overview";', page)
        self.assertIn("从一个想法，开始第一个可审核项目", page)
        self.assertIn("不会连接外部模型，不会产生生成费用", page)
        self.assertIn('entry_stage: "universal_intake"', page)
        self.assertIn('pageParams.get("welcome") === "1"', page)
        self.assertIn("if not projects_root.is_dir():", server)

    def test_projectless_create_center_does_not_claim_a_bound_project(self) -> None:
        create = (ROOT / "workflow_mvp" / "static" / "create.js").read_text(encoding="utf-8")
        self.assertIn("未绑定项目（本地草案）", create)
        self.assertIn("草案不会写入任何项目文件", create)
        self.assertIn("未调用模型", create)


if __name__ == "__main__":
    unittest.main()
