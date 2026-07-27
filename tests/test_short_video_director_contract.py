#!/usr/bin/env python3
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents" / "skills" / "short-video-director" / "SKILL.md"


def validate_short_video_packet(packet: dict) -> list[str]:
    errors: list[str] = []
    if not packet.get("viewer_tension"):
        errors.append("viewer_tension_missing")
    if not packet.get("proof_or_process"):
        errors.append("proof_missing")
    if packet.get("opening_promise") and not packet.get("opening_is_earned"):
        errors.append("empty_hook")
    if packet.get("guarantees_traffic_or_sales"):
        errors.append("performance_guarantee")
    if packet.get("imitates_named_creator"):
        errors.append("outside_creator_imitation")
    if packet.get("requires_material_choice") and set(packet.get("decision_card", {})) != {"A", "B", "C", "D"}:
        errors.append("decision_card_incomplete")
    return errors


class ShortVideoDirectorContractTests(unittest.TestCase):
    def test_skill_requires_earned_opening_and_rejects_creator_imitation(self) -> None:
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn("later proof/process/turn", text)
        self.assertIn("Do not imitate a named creator", text)
        self.assertIn("Never guarantee traffic", text)

    def test_process_led_fixture_keeps_the_hook_grounded(self) -> None:
        valid = {
            "viewer_tension": "Can a repair shop diagnose a watch in one visit?",
            "proof_or_process": "Show inspection, identified fault, and tested result.",
            "opening_promise": True,
            "opening_is_earned": True,
            "guarantees_traffic_or_sales": False,
            "imitates_named_creator": False,
            "requires_material_choice": True,
            "decision_card": {"A": "Observed repair", "B": "Customer question", "C": "Time-pressure scene", "D": "Other / user-defined / combine"},
        }
        self.assertEqual(validate_short_video_packet(valid), [])

        invalid = {
            "opening_promise": True,
            "opening_is_earned": False,
            "guarantees_traffic_or_sales": True,
            "imitates_named_creator": True,
            "requires_material_choice": True,
            "decision_card": {"A": "Only route"},
        }
        self.assertEqual(
            validate_short_video_packet(invalid),
            ["viewer_tension_missing", "proof_missing", "empty_hook", "performance_guarantee", "outside_creator_imitation", "decision_card_incomplete"],
        )


if __name__ == "__main__":
    unittest.main()
