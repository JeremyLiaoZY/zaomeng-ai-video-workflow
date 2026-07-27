#!/usr/bin/env python3
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.reference_analysis_chain_check import validate_project


ROOT = Path(__file__).resolve().parents[1]


class ReferenceAndProductVisualMechanismContractTests(unittest.TestCase):
    def write_registry(self, project: Path, records: list[dict]) -> None:
        registry_dir = project / "01_assets" / "references"
        registry_dir.mkdir(parents=True)
        (registry_dir / "reference_analysis_registry.json").write_text(
            json.dumps(
                {
                    "schema_version": "1.1",
                    "analysis_contract_version": "1.1",
                    "analyses": records,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def test_reviewable_reference_requires_grounded_transfer_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            self.write_registry(
                project,
                [
                    {
                        "reference_analysis_id": "ref-001",
                        "status": "approved",
                        "analysis_kind": "image_reference",
                        "source": {
                            "source_type": "image",
                            "source_file": "references/source.png",
                            "rights_status": "user_owned",
                        },
                        "user_intent": {
                            "preserve": ["构图层次与尺度对比"],
                            "change": ["主体与场景"],
                            "prohibit": ["复制来源角色或品牌"],
                        },
                        "observable_analysis": {
                            "composition": "主体被画框裁切，小人物提供尺度锚",
                            "scale_cues": "前景巨物与远处人物形成强比例差",
                            "spatial_layers": "近景遮挡、中景主体、远景人物与地平线分层",
                            "lighting": "冷色侧逆光分离轮廓",
                        },
                        "transferable_dimensions": ["composition", "scale_cues", "lighting"],
                        "transferable_rules": ["用人物和环境共同证明尺度，不只把主体写大"],
                        "non_transferable_dimensions": ["source_identity", "named_style"],
                        "target_application": {
                            "owner_skill": "camera",
                            "target_artifact": "02_shots/shot_001/shot_ir.json",
                        },
                        "failure_risks": ["只放大主体却失去空间尺度证据"],
                        "approval": {"ai_review": "approved", "human_review": "approved"},
                    }
                ],
            )
            errors, warnings = validate_project(project)
            self.assertEqual(errors, [])
            self.assertEqual(warnings, [])

    def test_reference_contract_blocks_ungrounded_or_source_specific_transfer(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            self.write_registry(
                project,
                [
                    {
                        "reference_analysis_id": "ref-bad",
                        "status": "ready_for_review",
                        "source": {"source_type": "video", "source_file": "", "rights_status": "unknown"},
                        "user_intent": {"preserve": [], "change": [], "prohibit": []},
                        "observable_analysis": {"composition": "只有一个泛化描述"},
                        "transferable_dimensions": ["named_style"],
                        "transferable_rules": [],
                        "non_transferable_dimensions": ["named_style"],
                        "target_application": {},
                        "failure_risks": [],
                    }
                ],
            )
            errors, _ = validate_project(project)
            joined = "\n".join(errors)
            for marker in (
                "source.source_file is required",
                "at least one preserve/change/prohibit",
                "at least three grounded visual dimensions",
                "video reference analysis requires observable_analysis.temporal_path",
                "transferable_rules must not be empty",
                "dimensions overlap",
                "prohibited reference dimensions",
                "target_application.owner_skill is required",
                "failure_risks must contain",
            ):
                self.assertIn(marker, joined)

    def test_incomplete_draft_reference_does_not_block_other_work(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            self.write_registry(project, [{"reference_analysis_id": "ref-draft", "status": "draft"}])
            errors, warnings = validate_project(project)
            self.assertEqual(errors, [])
            self.assertTrue(any("no human-approved analysis" in warning for warning in warnings))

    def test_campaign_templates_carry_the_visual_mechanism_chain(self) -> None:
        campaign = (ROOT / ".agents" / "skills" / "campaign-creative" / "SKILL.md").read_text(encoding="utf-8")
        product_context = (ROOT / "templates" / "marketing" / "product_marketing_context.template.md").read_text(encoding="utf-8")
        creative_brief = (ROOT / "templates" / "marketing" / "ad_creative_brief.template.md").read_text(encoding="utf-8")
        angle_matrix = (ROOT / "templates" / "marketing" / "ad_angle_matrix.template.md").read_text(encoding="utf-8")

        for marker in (
            "product_visual_mechanism",
            "observable behavior inventory",
            "origin, movement, contact and visible change",
            "one dominant transformation per shot",
            "final brand recovery",
        ):
            self.assertIn(marker, campaign)
        for marker in ("可观察行为或状态变化", "可拍摄的证明", "禁止夸大的边界", "产品外形与身份锁"):
            self.assertIn(marker, product_context)
        for marker in ("产品视觉机制", "创意隐喻与真实功能的边界", "母题路线", "结尾品牌回收"):
            self.assertIn(marker, creative_brief)
        for marker in ("主视觉机制/母题", "单镜变化链", "从哪里来", "继承给下一镜的结果"):
            self.assertIn(marker, angle_matrix)


if __name__ == "__main__":
    unittest.main()
