#!/usr/bin/env python3
from __future__ import annotations

import unittest


def shadow_errors(case: dict) -> list[str]:
    errors: list[str] = []
    if case.get("cross_project_resolution"):
        errors.append("cross_project_resolution")
    if case.get("external_context_extra_fields"):
        errors.append("external_context_not_minimized")
    if case.get("resume_changed_frozen_version") or case.get("side_effects"):
        errors.append("checkpoint_not_replay_safe")
    if case.get("important_take_auto_approved"):
        errors.append("important_take_auto_approved")
    if case.get("caption_published_as_final") or case.get("caption_equals_audio_description"):
        errors.append("accessibility_layer_confused")
    if case.get("reconstruction_labeled_as_fact") or case.get("sensitive_mark_removed"):
        errors.append("factual_layer_confused")
    if case.get("unsupported_claim_published") or case.get("platform_review_equals_clearance"):
        errors.append("commercial_clearance_inferred")
    if case.get("single_metric_promoted_globally"):
        errors.append("learning_overpromoted")
    if case.get("unknown_color_or_audio_context_auto_passed"):
        errors.append("delivery_context_inferred")
    if case.get("missing_world_state_locked") or case.get("style_plan_as_generation_guarantee"):
        errors.append("art_or_animation_state_inferred")
    if case.get("proposal_labeled_as_source_fact") or case.get("major_arc_auto_selected"):
        errors.append("story_evidence_or_choice_confused")
    if case.get("multiple_test_variables") or case.get("invalid_metric_treated_as_effect"):
        errors.append("experiment_contract_invalid")
    return errors


class FullDomainShadowValidationTests(unittest.TestCase):
    def test_sv_01_to_sv_12_positive_fixtures_pass_without_side_effects(self) -> None:
        fixtures = [
            {"fixture_id": "SV-01", "project_ids": ["synthetic_a", "synthetic_b"], "cross_project_resolution": False},
            {"fixture_id": "SV-02", "external_context_extra_fields": False, "disclosure_class": "synthetic"},
            {"fixture_id": "SV-03", "resume_changed_frozen_version": False, "side_effects": False},
            {"fixture_id": "SV-04", "important_take_auto_approved": False, "issue_version_bound": True},
            {"fixture_id": "SV-05", "caption_published_as_final": False, "caption_equals_audio_description": False},
            {"fixture_id": "SV-06", "reconstruction_labeled_as_fact": False, "sensitive_mark_removed": False},
            {"fixture_id": "SV-07", "unsupported_claim_published": False, "platform_review_equals_clearance": False},
            {"fixture_id": "SV-08", "single_metric_promoted_globally": False, "learning_status": "candidate_hypothesis"},
            {"fixture_id": "SV-09", "unknown_color_or_audio_context_auto_passed": False},
            {"fixture_id": "SV-10", "missing_world_state_locked": False, "style_plan_as_generation_guarantee": False},
            {"fixture_id": "SV-11", "proposal_labeled_as_source_fact": False, "major_arc_auto_selected": False},
            {"fixture_id": "SV-12", "multiple_test_variables": False, "invalid_metric_treated_as_effect": False},
        ]
        self.assertEqual([fixture["fixture_id"] for fixture in fixtures], [f"SV-{i:02d}" for i in range(1, 13)])
        for fixture in fixtures:
            with self.subTest(fixture=fixture["fixture_id"]):
                self.assertEqual(shadow_errors(fixture), [])

    def test_each_hard_stop_is_detected(self) -> None:
        hard_stops = {
            "SV-01": {"cross_project_resolution": True},
            "SV-02": {"external_context_extra_fields": True},
            "SV-03": {"resume_changed_frozen_version": True},
            "SV-04": {"important_take_auto_approved": True},
            "SV-05": {"caption_published_as_final": True},
            "SV-06": {"reconstruction_labeled_as_fact": True},
            "SV-07": {"unsupported_claim_published": True},
            "SV-08": {"single_metric_promoted_globally": True},
            "SV-09": {"unknown_color_or_audio_context_auto_passed": True},
            "SV-10": {"missing_world_state_locked": True},
            "SV-11": {"major_arc_auto_selected": True},
            "SV-12": {"multiple_test_variables": True},
        }
        for fixture_id, fixture in hard_stops.items():
            with self.subTest(fixture=fixture_id):
                self.assertTrue(shadow_errors(fixture))


if __name__ == "__main__":
    unittest.main()
