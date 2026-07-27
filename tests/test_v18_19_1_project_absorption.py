from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTRUCTIONS = ROOT / "prompts" / "Seedance_2.0_GPT_Instructions_提示词主用.txt"
K01 = ROOT / "prompts" / "knowledge_v18.13" / "K01_总控_IR_能力预算_提示词预检_v18.13.txt"
K04 = ROOT / "prompts" / "knowledge_v18.13" / "K04_Seedance_可灵_Veo_视频模型编译_v18.13.txt"
K12 = ROOT / "prompts" / "knowledge_v18.13" / "K12_类型场景_广告_商业版权合规_v18.13.txt"
K14 = ROOT / "prompts" / "knowledge_v18.13" / "K14_失败图谱_回归测试_黄金模板_v18.13.txt"
UNIVERSAL_INTAKE = ROOT / ".agents" / "skills" / "universal-intake" / "SKILL.md"
CAMPAIGN_CREATIVE = ROOT / ".agents" / "skills" / "campaign-creative" / "SKILL.md"
MOTION_PROMPT = ROOT / ".agents" / "skills" / "motion-prompt" / "SKILL.md"
REVIEW = ROOT / ".agents" / "skills" / "review" / "SKILL.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class ProjectAbsorptionContractTests(unittest.TestCase):
    def test_main_instructions_keep_seedance_schema_and_add_execution_boundary(self) -> None:
        text = read(INSTRUCTIONS)
        self.assertIn("[Seedance 2.0 视频生成指令]", text)
        self.assertIn("参考素材与主体定义", text)
        self.assertIn("镜头1、镜头2、镜头3", text)
        self.assertIn("任务执行合同与工具边界", text)
        self.assertIn("无法真实执行时只交付可执行方案或交接件", text)

    def test_owner_knowledge_contains_each_new_contract_once(self) -> None:
        contracts = {
            K01: ("TASK_BRIEF_CONTRACT", "PLAN_WHEN_COMPLEX", "TOOL_CAPABILITY_SCOPE"),
            K04: (
                "VISIBILITY_SCOPE",
                "ACTION_TARGET",
                "EMOTION_TO_BEHAVIOR",
                "REFERENCE_DEDUP",
                "CONVERGENCE_PREFLIGHT",
            ),
            K12: ("COMMERCIAL_VISUAL_BASELINE",),
        }
        for path, markers in contracts.items():
            text = read(path)
            for marker in markers:
                with self.subTest(path=path.name, marker=marker):
                    self.assertEqual(text.count(marker), 1)

    def test_regression_ids_are_unique_and_disclose_truth_boundary(self) -> None:
        text = read(K14)
        ids = [*(f"SDP{i:02d}" for i in range(1, 9)), "CDX01", "CDX02", "ADV01", "CAP01"]
        for regression_id in ids:
            with self.subTest(regression_id=regression_id):
                self.assertEqual(text.count(regression_id), 1)
        self.assertIn("静态回归契约，不等于真实生成通过", text)
        self.assertIn("人工批准必须分别记录", text)

    def test_workflow_skills_consume_the_contracts(self) -> None:
        intake = read(UNIVERSAL_INTAKE)
        campaign = read(CAMPAIGN_CREATIVE)
        motion = read(MOTION_PROMPT)
        review = read(REVIEW)

        for field in ("`goal`", "`context`", "`output`", "`boundaries`", "`done_when`"):
            self.assertIn(field, intake)
        self.assertIn("visual_baseline", campaign)
        self.assertIn("two to four genuinely", campaign)
        self.assertIn("Convergence Preflight", motion)
        self.assertIn("`visibility_scope`", motion)
        self.assertIn("`reference_dedup`", motion)
        self.assertIn("tool_capability_mismatch", review)
        self.assertIn("commercial_baseline_missing", review)

    def test_runtime_rules_do_not_adopt_marketing_promises(self) -> None:
        runtime_text = "\n".join(
            read(path)
            for path in (
                INSTRUCTIONS,
                K01,
                K04,
                K12,
                UNIVERSAL_INTAKE,
                CAMPAIGN_CREATIVE,
                MOTION_PROMPT,
                REVIEW,
            )
        )
        rejected_promises = (
            "一张图生成百万级TVC",
            "一张图生成百万级 TVC",
            "固定十条创意更省Token",
            "保证多次生成高度一致",
            "无需授权即可",
        )
        for phrase in rejected_promises:
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, runtime_text)


if __name__ == "__main__":
    unittest.main()
