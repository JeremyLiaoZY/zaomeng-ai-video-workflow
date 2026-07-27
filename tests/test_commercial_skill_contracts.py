#!/usr/bin/env python3
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = ROOT / ".agents" / "skills" / "campaign-creative" / "SKILL.md"
COMMERCE = ROOT / ".agents" / "skills" / "commerce-ugc" / "SKILL.md"


def validate_campaign(packet: dict) -> list[str]:
    errors: list[str] = []
    if not packet.get("primary_objective"):
        errors.append("primary_objective_missing")
    if not packet.get("measurement_limitation"):
        errors.append("measurement_limitation_missing")
    if packet.get("unsupported_claim_in_copy"):
        errors.append("unsupported_claim")
    if packet.get("requires_strategy_choice") and set(packet.get("decision_card", {})) != {"A", "B", "C", "D"}:
        errors.append("decision_card_incomplete")
    return errors


def validate_commerce(packet: dict) -> list[str]:
    errors: list[str] = []
    if not packet.get("shared_product_truth"):
        errors.append("product_truth_missing")
    if packet.get("disclosure_required") and not packet.get("disclosure_present"):
        errors.append("disclosure_missing")
    if packet.get("platform_fit_as_guarantee"):
        errors.append("platform_guarantee")
    if packet.get("automatic_learning_promotion"):
        errors.append("automatic_learning_promotion")
    return errors


class CommercialSkillContractTests(unittest.TestCase):
    def test_skill_boundaries_are_explicit(self) -> None:
        self.assertIn("performance guarantee", CAMPAIGN.read_text(encoding="utf-8"))
        commerce = COMMERCE.read_text(encoding="utf-8")
        self.assertIn("shared product truth", commerce)
        self.assertIn("automatic", commerce)

    def test_campaign_fixture_rejects_unsupported_claim_and_missing_choice(self) -> None:
        valid = {"primary_objective": "Build product consideration", "measurement_limitation": "No causal inference from one placement", "unsupported_claim_in_copy": False, "requires_strategy_choice": True, "decision_card": {"A": "Brand story", "B": "Product proof", "C": "Creator demo", "D": "Other / user-defined / combine"}}
        self.assertEqual(validate_campaign(valid), [])
        invalid = {"unsupported_claim_in_copy": True, "requires_strategy_choice": True, "decision_card": {"A": "Only route"}}
        self.assertEqual(validate_campaign(invalid), ["primary_objective_missing", "measurement_limitation_missing", "unsupported_claim", "decision_card_incomplete"])

    def test_commerce_fixture_preserves_truth_disclosure_and_provisional_learning(self) -> None:
        valid = {"shared_product_truth": ["Contains 500ml"], "disclosure_required": True, "disclosure_present": True, "platform_fit_as_guarantee": False, "automatic_learning_promotion": False}
        self.assertEqual(validate_commerce(valid), [])
        invalid = {"shared_product_truth": [], "disclosure_required": True, "disclosure_present": False, "platform_fit_as_guarantee": True, "automatic_learning_promotion": True}
        self.assertEqual(validate_commerce(invalid), ["product_truth_missing", "disclosure_missing", "platform_guarantee", "automatic_learning_promotion"])


if __name__ == "__main__":
    unittest.main()
