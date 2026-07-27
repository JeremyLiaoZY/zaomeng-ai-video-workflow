#!/usr/bin/env python3
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTRUCTIONS = ROOT / "prompts" / "Seedance_2.0_GPT_Instructions_提示词主用.txt"
K02 = ROOT / "prompts" / "knowledge_v18.13" / "K02_PROJECT_BIBLE_状态依赖_实验日志_v18.13.txt"
K03 = ROOT / "prompts" / "knowledge_v18.13" / "K03_GPT-Image-2_图片资产_编辑_节点帧_v18.13.txt"
K04 = ROOT / "prompts" / "knowledge_v18.13" / "K04_Seedance_可灵_Veo_视频模型编译_v18.13.txt"
K13 = ROOT / "prompts" / "knowledge_v18.13" / "K13_参考片拆解_生产包_交付_v18.13.txt"
K14 = ROOT / "prompts" / "knowledge_v18.13" / "K14_失败图谱_回归测试_黄金模板_v18.13.txt"


class V18141SelectiveIntegrationTests(unittest.TestCase):
    def test_user_controlled_granularity_is_the_default(self) -> None:
        text = INSTRUCTIONS.read_text(encoding="utf-8") + K13.read_text(encoding="utf-8")
        self.assertIn("不要因为已有正式分镜就自动为整集每一镜补静帧", text)
        self.assertIn("用户明确要求逐镜/图生视频/少帧工作流", text)
        self.assertIn("COVERAGE_PLAN 按风险而非镜头数量决定", text)

    def test_memory_promotion_requires_explicit_human_approval_and_scope(self) -> None:
        text = K02.read_text(encoding="utf-8")
        self.assertIn("明确人工批准并标记 APPROVED/FINAL", text)
        self.assertIn("AI 初审、自动评分、模型自评、高置信度", text)
        self.assertIn("必须绑定当前 project_key 或明确项目名", text)

    def test_diagnostic_route_preserves_the_good_and_changes_one_variable(self) -> None:
        text = K14.read_text(encoding="utf-8")
        self.assertIn("先记录正确保留的时间段", text)
        self.assertIn("PROMPT_STRUCTURE_ERROR、SAMPLING_FAILURE、ASSET_ERROR、MODEL_OVERLOAD、POST_FIXABLE、SYSTEMIC_REBUILD", text)
        self.assertIn("修补只改变一个主要变量", text)

    def test_selective_merge_does_not_regress_the_tested_asset_board_contract(self) -> None:
        text = K03.read_text(encoding="utf-8")
        self.assertIn("CHAR_<ID>_BASE 基础身份板固定版式", text)
        self.assertIn("9:16竖版；上方约55%是一张最大、居中的正面头肩像", text)
        self.assertIn("2x2四格，9:16竖版", text)
        self.assertIn("后脑勺顶部和鞋底下方都必须保留少量背景边距", text)

    def test_field_verified_four_view_is_a_scoped_exception(self) -> None:
        text = INSTRUCTIONS.read_text(encoding="utf-8") + K03.read_text(encoding="utf-8") + K04.read_text(encoding="utf-8")
        self.assertIn("FIELD_VERIFIED_FOUR_VIEW", text)
        self.assertIn("只提取单一角色设计，不生成四视图、拼贴或重复人物", text)
        self.assertIn("不得把局部成功外推为“所有四视图都安全”", text)


if __name__ == "__main__":
    unittest.main()
