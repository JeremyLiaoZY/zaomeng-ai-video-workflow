#!/usr/bin/env python3
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ANIMATION = ROOT / ".agents" / "skills" / "animation-direction" / "SKILL.md"
EDITORIAL = ROOT / ".agents" / "skills" / "editorial-doctor" / "SKILL.md"


def validate_temporal_contract(packet: dict) -> list[str]:
    errors: list[str] = []
    if packet.get("declared_break") and packet.get("auto_smooth"):
        errors.append("declared_break_smoothed")
    if not packet.get("narrative_beat"):
        errors.append("narrative_beat_missing")
    if not packet.get("permitted_repair_classes"):
        errors.append("repair_scope_missing")
    return errors


def validate_repair_packet(packet: dict) -> list[str]:
    errors: list[str] = []
    if packet.get("auto_take_selection"):
        errors.append("automatic_take_selection")
    if packet.get("transition_requested") and not packet.get("available_handles") and packet.get("claims_transition_available"):
        errors.append("infeasible_transition_claimed")
    if not packet.get("requires_rereview"):
        errors.append("rereview_missing")
    return errors


class TemporalSkillContractTests(unittest.TestCase):
    def test_skill_boundaries_protect_intent_and_review(self) -> None:
        self.assertIn("not a continuity error", ANIMATION.read_text(encoding="utf-8"))
        editorial = EDITORIAL.read_text(encoding="utf-8")
        self.assertIn("Never auto-select a Take", editorial)
        self.assertIn("re-review", editorial)

    def test_declared_hold_and_graphic_break_are_not_auto_smoothed(self) -> None:
        valid = {"narrative_beat": "Character realizes the threat", "declared_break": True, "auto_smooth": False, "permitted_repair_classes": ["retain", "new material"]}
        self.assertEqual(validate_temporal_contract(valid), [])
        invalid = {"declared_break": True, "auto_smooth": True, "permitted_repair_classes": []}
        self.assertEqual(validate_temporal_contract(invalid), ["declared_break_smoothed", "narrative_beat_missing", "repair_scope_missing"])

    def test_insufficient_handles_require_option_and_rereview_not_false_transition(self) -> None:
        valid = {"auto_take_selection": False, "transition_requested": True, "available_handles": False, "claims_transition_available": False, "requires_rereview": True}
        self.assertEqual(validate_repair_packet(valid), [])
        invalid = {"auto_take_selection": True, "transition_requested": True, "available_handles": False, "claims_transition_available": True, "requires_rereview": False}
        self.assertEqual(validate_repair_packet(invalid), ["automatic_take_selection", "infeasible_transition_claimed", "rereview_missing"])


if __name__ == "__main__":
    unittest.main()
