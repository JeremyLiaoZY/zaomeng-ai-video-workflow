from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ReferenceReconstructionContractTests(unittest.TestCase):
    def test_skill_separates_analysis_reference_from_generation_reference(self) -> None:
        skill = (
            ROOT / ".agents" / "skills" / "reference-reconstruction" / "SKILL.md"
        ).read_text(encoding="utf-8")
        reference = (
            ROOT
            / ".agents"
            / "skills"
            / "reference-reconstruction"
            / "references"
            / "reconstruction-contract.md"
        ).read_text(encoding="utf-8")
        combined = skill + "\n" + reference
        for route in (
            "DIRECT_REFERENCE",
            "ANALYSIS_ONLY_TEXT_GENERATION",
            "TEXT_ONLY_NO_SOURCE",
            "VIDEO_TRANSFER",
        ):
            self.assertIn(route, combined)
        self.assertIn("does not mean “ignore the image while", reference)
        self.assertIn("contains no `参考图`", reference)
        self.assertIn("NOT_OBSERVABLE", combined)

    def test_prompt_only_and_failure_loop_are_bounded(self) -> None:
        skill = (
            ROOT / ".agents" / "skills" / "reference-reconstruction" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("`PROMPT_ONLY`: lead with one complete", skill)
        self.assertIn("If the skeleton fails", skill)
        self.assertIn("one to three variables per round", skill)
        self.assertIn("at most five bounded rounds", skill)
        self.assertIn("No similarity score", skill)
        self.assertIn("invoke `character-design`", skill)

    def test_runtime_template_carries_weighted_skeleton_and_iteration_state(self) -> None:
        template = json.loads(
            (ROOT / "templates" / "runtime" / "reference_analysis_record.template.json")
            .read_text(encoding="utf-8")
        )
        self.assertEqual(template["reference_route"], "ANALYSIS_ONLY_TEXT_GENERATION")
        self.assertEqual(template["dimension_priorities"]["composition"], "P0")
        self.assertIn("visual_hierarchy", template["dominant_skeleton"])
        self.assertEqual(template["iteration_state"]["max_rounds"], 5)
        self.assertEqual(template["generation_contract"]["frozen_anchors"], [])

if __name__ == "__main__":
    unittest.main()
