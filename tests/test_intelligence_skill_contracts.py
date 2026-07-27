#!/usr/bin/env python3
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INTAKE_SKILL = ROOT / ".agents" / "skills" / "universal-intake" / "SKILL.md"
DEVELOPMENT_SKILL = ROOT / ".agents" / "skills" / "story-development" / "SKILL.md"


def validate_longform_packet(packet: dict) -> list[str]:
    errors: list[str] = []
    for fact in packet.get("source_facts", []):
        if not fact.get("source_location"):
            errors.append("source_fact_missing_location")
    if packet.get("rights_and_sensitivity_status") not in {
        "declared",
        "unknown",
        "restricted",
        "needs_human_review",
    }:
        errors.append("invalid_rights_status")
    labels = {item.get("label") for item in packet.get("claims", [])}
    required = {"source_fact", "structural_observation", "creative_interpretation", "generated_proposal"}
    if not required.issubset(labels):
        errors.append("evidence_layers_missing")
    return errors


def validate_development_packet(packet: dict) -> list[str]:
    errors: list[str] = []
    protected = packet.get("protected_dialogue", [])
    output_dialogue = packet.get("output_dialogue", [])
    if any(line not in output_dialogue for line in protected):
        errors.append("dialogue_changed")
    if packet.get("requires_material_choice"):
        card = packet.get("decision_card", {})
        if set(card) != {"A", "B", "C", "D"}:
            errors.append("decision_card_incomplete")
        if card.get("D") != "Other / user-defined / combine":
            errors.append("decision_card_missing_custom_path")
    if packet.get("next_route") not in {
        "script-breakdown",
        "character-design",
        "scene-design",
        "storyboard",
        "review",
    }:
        errors.append("invalid_handoff")
    return errors


class IntelligenceSkillContractTests(unittest.TestCase):
    def test_skills_declare_required_boundaries_and_existing_handoffs(self) -> None:
        intake = INTAKE_SKILL.read_text(encoding="utf-8")
        development = DEVELOPMENT_SKILL.read_text(encoding="utf-8")
        for marker in ("source_facts", "user_decisions", "assumptions", "generated_proposals", "A/B/C/D"):
            self.assertIn(marker, intake)
        for marker in ("Preserve user-provided dialogue", "A/B/C/D", "script-breakdown", "review"):
            self.assertIn(marker, development)

    def test_longform_fixture_requires_locations_labels_and_unknown_rights(self) -> None:
        valid_packet = {
            "source_facts": [
                {"text": "Lin promises a Friday meeting.", "source_location": "chapter_1:12"},
                {"text": "Three winters later the platform sign is gone.", "source_location": "chapter_2:04"},
            ],
            "rights_and_sensitivity_status": "unknown",
            "claims": [
                {"label": "source_fact"},
                {"label": "structural_observation"},
                {"label": "creative_interpretation"},
                {"label": "generated_proposal"},
            ],
        }
        self.assertEqual(validate_longform_packet(valid_packet), [])

        invalid_packet = {
            "source_facts": [{"text": "A flashback proves the meeting happened."}],
            "rights_and_sensitivity_status": "cleared",
            "claims": [{"label": "source_fact"}],
        }
        self.assertEqual(
            validate_longform_packet(invalid_packet),
            ["source_fact_missing_location", "invalid_rights_status", "evidence_layers_missing"],
        )

    def test_story_fixture_preserves_dialogue_and_requires_complete_choice_card(self) -> None:
        valid_packet = {
            "protected_dialogue": ["你别再替我决定。"],
            "output_dialogue": ["你别再替我决定。"],
            "requires_material_choice": True,
            "decision_card": {
                "A": "Make the watch the visible decision object.",
                "B": "Keep the watch ambiguous.",
                "C": "Use a quiet pre-breakup exit.",
                "D": "Other / user-defined / combine",
            },
            "next_route": "script-breakdown",
        }
        self.assertEqual(validate_development_packet(valid_packet), [])

        invalid_packet = {
            "protected_dialogue": ["你别再替我决定。"],
            "output_dialogue": ["别替我决定。"],
            "requires_material_choice": True,
            "decision_card": {"A": "One route", "B": "Another route"},
            "next_route": "video-render",
        }
        self.assertEqual(
            validate_development_packet(invalid_packet),
            ["dialogue_changed", "decision_card_incomplete", "decision_card_missing_custom_path", "invalid_handoff"],
        )


if __name__ == "__main__":
    unittest.main()
