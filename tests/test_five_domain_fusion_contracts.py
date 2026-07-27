#!/usr/bin/env python3
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read_skill(name: str) -> str:
    return (ROOT / ".agents" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


class FiveDomainFusionContractTests(unittest.TestCase):
    def test_film_handoff_and_intentional_deviation_are_explicit(self) -> None:
        storyboard = read_skill("storyboard")
        review = read_skill("review")
        for marker in ("cross_craft_intent_handoff", "narrative priority", "revision trigger"):
            self.assertIn(marker, storyboard)
        for marker in ("unintended_break", "declared_reveal_or_subjective_shift", "deliberate_style_deviation", "unknown"):
            self.assertIn(marker, review)

    def test_story_questions_and_seriality_do_not_close_themselves(self) -> None:
        story = read_skill("story-development")
        for marker in ("development_question_ledger", "cannot close", "transformative_arc", "episodic_reset", "resisted_change"):
            self.assertIn(marker, story)

    def test_campaign_preserves_method_and_metric_tension(self) -> None:
        campaign = read_skill("campaign-creative")
        for marker in ("unavailable counterfactual", "bias/confounds", "immediate response", "longer-term brand effect", "automatic winner"):
            self.assertIn(marker, campaign)

    def test_commerce_dependencies_and_portability_are_bounded(self) -> None:
        commerce = read_skill("commerce-ugc")
        for marker in ("creator/presenter permission scope", "landing destination", "independently versioned", "seasonality", "scoped hypothesis"):
            self.assertIn(marker, commerce)

    def test_animation_separates_mechanical_and_expressive_continuity(self) -> None:
        animation = read_skill("animation-direction")
        for marker in ("motion segment range", "blend or hard-cut intention", "sound-sync boundary", "mechanical continuity", "expressive discontinuity"):
            self.assertIn(marker, animation)

    def test_v18141_deferred_craft_contracts_are_now_bounded(self) -> None:
        camera = read_skill("camera")
        lighting = read_skill("lighting")
        storyboard = read_skill("storyboard")
        campaign = read_skill("campaign-creative")
        for marker in ("BODY_SIDE", "SCREEN_SIDE", "WORLD_SIDE", "OBJECT_SIDE"):
            self.assertIn(marker, camera)
        for marker in ("Unreal", "V-Ray", "visible light direction", "never claim"):
            self.assertIn(marker, lighting)
        for marker in ("transition_contract", "available handles", "never silently freeze"):
            self.assertIn(marker, storyboard)
        for marker in ("product_narrative_role", "exposure curve", "first second", "global rule"):
            self.assertIn(marker, campaign)


if __name__ == "__main__":
    unittest.main()
