#!/usr/bin/env python3

from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class VideoReferenceFusionContractTests(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (ROOT / relative).read_text(encoding="utf-8")

    def test_visual_loop_is_bounded_and_keeps_human_gate(self) -> None:
        server = self.read("workflow_mvp/server.py")
        ui = self.read("workflow_mvp/static/index.html")
        batch = self.read(".agents/skills/batch-render/SKILL.md")
        self.assertIn("DEFAULT_REWORK_ATTEMPT_BUDGET = 3", server)
        self.assertIn("def call_gpt_image_generate", server)
        self.assertIn("def build_visual_target_contract", server)
        self.assertIn("/assets/generate/start", server)
        self.assertIn("生成候选", ui)
        self.assertIn("人工批准", ui)
        self.assertIn("stop after three", batch)
        self.assertIn("需要人工处理", ui)
        self.assertIn("human_attention_asset_name", server)

    def test_visual_review_schema_exposes_minimal_repair_evidence(self) -> None:
        schema = json.loads(self.read("workflow_mvp/asset_ai_review_response.schema.json"))
        required = set(schema["required"])
        self.assertTrue({"visible_state", "matched", "deviations", "root_cause", "preserve", "patch_scope"}.issubset(required))

    def test_creator_methods_are_translated_not_copied_as_magic_rules(self) -> None:
        animation = self.read(".agents/skills/animation-direction/SKILL.md")
        performance = self.read(".agents/skills/performance/SKILL.md")
        editorial = self.read(".agents/skills/editorial-doctor/SKILL.md")
        palette = self.read(".agents/skills/palette-design/SKILL.md")
        builder = self.read(".agents/skills/skill-builder/SKILL.md")
        self.assertIn("3D support layer", animation)
        self.assertIn("2D expression layer", animation)
        self.assertIn("optional test range, not", performance)
        self.assertIn("action apex", editorial)
        self.assertIn("retrieval keys, not final prompt instructions", palette)
        self.assertIn("at least two materially different cases", builder)

    def test_unverified_seedance_version_claims_do_not_change_default(self) -> None:
        registry = self.read("docs/platform_source_registry.md")
        agents = self.read("AGENTS.md")
        self.assertIn("Seedance 2.5", registry)
        self.assertIn("`unverified`", registry)
        self.assertIn("不改变造梦舱 Seedance 2.0 默认编译器", registry)
        self.assertIn("Default image platform is GPT Image 2 and default video platform is Seedance 2.0", agents)


if __name__ == "__main__":
    unittest.main()
