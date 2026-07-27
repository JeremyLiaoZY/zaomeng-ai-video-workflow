from __future__ import annotations

import unittest
from pathlib import Path

from agent_runtime.skill_router import build_skill_route, flatten_skill_order


ROOT = Path(__file__).resolve().parents[1]


class SkillRouterMVPTests(unittest.TestCase):
    def route(self, input_type: str, content_mode: str = "narrative", **extra):
        return build_skill_route(
            {
                "input_type": input_type,
                "content_mode": content_mode,
                "execution_mode": "simulation",
                **extra,
            }
        )

    def assert_zero_cost(self, route: dict) -> None:
        self.assertFalse(route["external_calls_allowed"])
        self.assertFalse(route["paid_generation_allowed"])
        self.assertFalse(route["publication_allowed"])
        self.assertTrue(all(stage["external_execution"] == "none" for stage in route["stages"]))

    def assert_canonical_full_route(self, route: dict) -> None:
        stages = [stage["stage_id"] for stage in route["stages"]]
        self.assertLess(stages.index("directing_packet"), stages.index("asset_generation_packet"))
        self.assertLess(stages.index("asset_generation_packet"), stages.index("video_prompt_packet"))
        self.assertTrue(route["route_invariants"]["formal_shot_plan_required"])
        self.assertEqual(route["route_invariants"]["visual_storyboard_assets"], "risk_based_optional")
        self.assertTrue(route["route_invariants"]["script_is_story_spine"])
        self.assertTrue(route["route_invariants"]["narrative_and_audiovisual_language_before_asset_prompting"])
        self.assertTrue(route["route_invariants"]["target_platform_official_format_required"])
        self.assertEqual(route["route_invariants"]["visual_candidate_attempt_limit_per_asset_cycle"], 3)
        self.assertTrue(route["route_invariants"]["visual_failure_requires_named_human_attention"])
        self.assertTrue(route["route_invariants"]["human_visual_correction_starts_new_attempt_cycle"])
        self.assertEqual(route["route_invariants"]["default_image_platform"], "gpt-image-2")
        self.assertEqual(route["route_invariants"]["default_video_platform"], "seedance_2_0")
        self.assertTrue(route["route_invariants"]["alternate_platform_requires_explicit_selection"])
        directing = next(stage for stage in route["stages"] if stage["stage_id"] == "directing_packet")
        self.assertIn("storyboard", directing["producer_skills"])
        self.assertTrue(all(stage["review_skill"] == "review" for stage in route["stages"]))
        self.assertTrue(all(not stage["producer_may_self_approve"] for stage in route["stages"]))

    def test_no_idea_routes_through_intake_and_story_development(self) -> None:
        route = self.route("no_idea")
        order = flatten_skill_order(route)
        self.assertLess(order.index("universal-intake"), order.index("story-development"))
        self.assert_canonical_full_route(route)
        self.assert_zero_cost(route)

    def test_novel_preserves_longform_development_before_directing(self) -> None:
        route = self.route("novel")
        self.assertIn("story-development", route["stages"][0]["producer_skills"])
        self.assert_canonical_full_route(route)

    def test_product_campaign_and_ecommerce_call_both_specialists(self) -> None:
        route = self.route("product_brand", "ecommerce_ugc")
        skills = route["stages"][0]["producer_skills"]
        self.assertIn("campaign-creative", skills)
        self.assertIn("commerce-ugc", skills)
        self.assert_canonical_full_route(route)

    def test_platform_short_video_uses_director_without_copying_a_second_pipeline(self) -> None:
        route = self.route("platform_short_video", "platform_short_video")
        self.assertIn("short-video-director", route["stages"][0]["producer_skills"])
        self.assert_canonical_full_route(route)

    def test_animation_direction_precedes_storyboard(self) -> None:
        route = self.route("animation_concept", "animation")
        directing = next(stage for stage in route["stages"] if stage["stage_id"] == "directing_packet")
        self.assertLess(directing["producer_skills"].index("animation-direction"), directing["producer_skills"].index("storyboard"))
        self.assert_canonical_full_route(route)

    def test_failed_take_stops_at_reviewed_repair_diagnosis(self) -> None:
        route = self.route("failed_take")
        self.assertEqual([stage["stage_id"] for stage in route["stages"]], ["repair_diagnosis_packet"])
        self.assertEqual(route["stages"][0]["producer_skills"], ["editorial-doctor"])
        self.assertEqual(route["stages"][0]["review_skill"], "review")
        self.assert_zero_cost(route)

    def test_continuation_recovers_state_before_new_facts(self) -> None:
        route = self.route("continuation")
        self.assertEqual(route["recovery_requirement"], "read_current_project_state_before_proposing_new_story_facts")
        self.assert_canonical_full_route(route)

    def test_approved_script_skips_literary_rewrite_but_keeps_directing_and_assets(self) -> None:
        route = self.route("accepted_script", approved_script=True)
        stages = [stage["stage_id"] for stage in route["stages"]]
        self.assertNotIn("literary_script_packet", stages)
        self.assertNotIn("script-breakdown", route["stages"][0]["producer_skills"])
        directing = next(stage for stage in route["stages"] if stage["stage_id"] == "directing_packet")
        self.assertEqual(directing["producer_skills"].count("script-breakdown"), 1)
        self.assert_canonical_full_route(route)

    def test_router_rejects_paid_or_external_execution_mode(self) -> None:
        with self.assertRaisesRegex(ValueError, "only permits simulation or manual_render"):
            build_skill_route({"input_type": "no_idea", "content_mode": "narrative", "execution_mode": "full_auto_render"})

    def test_platform_compiler_defaults_to_seedance_official_contract(self) -> None:
        route = self.route("no_idea")
        self.assertEqual(route["target_image_platform"], "gpt-image-2")
        self.assertEqual(route["target_video_platform"], "seedance_2_0")
        self.assertTrue(route["image_prompt_compiler"]["default"])
        self.assertEqual(route["target_platform"], "seedance_2_0")
        self.assertTrue(route["platform_compiler"]["default"])
        self.assertEqual(route["platform_compiler"]["skill"], "motion-prompt")

    def test_alternate_platforms_are_explicit_and_require_reverification(self) -> None:
        for platform in ("kling", "veo"):
            route = self.route("accepted_script", approved_script=True, target_platform=platform)
            self.assertEqual(route["target_platform"], platform)
            self.assertFalse(route["platform_compiler"]["default"])
            self.assertIn("recheck_official_surface", route["platform_compiler"]["verification"])

    def test_explicit_alternate_image_platform_changes_only_image_compiler(self) -> None:
        route = self.route("accepted_script", approved_script=True, target_image_platform="nano-banana")
        self.assertEqual(route["target_image_platform"], "nano-banana")
        self.assertFalse(route["image_prompt_compiler"]["default"])
        self.assertIn("recheck_platform_guidance", route["image_prompt_compiler"]["verification"])
        self.assertEqual(route["target_video_platform"], "seedance_2_0")

    def test_invalid_image_platform_identifier_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported target_image_platform"):
            self.route("no_idea", target_image_platform="unknown platform")

    def test_unsupported_platform_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported target_platform"):
            self.route("no_idea", target_platform="generic_video_model")

    def test_every_routed_skill_exists_and_scriptwriting_is_gone(self) -> None:
        routes = [
            self.route("no_idea"),
            self.route("novel"),
            self.route("product_brand", "ecommerce_ugc"),
            self.route("platform_short_video", "platform_short_video"),
            self.route("animation_concept", "animation"),
            self.route("failed_take"),
            self.route("continuation"),
        ]
        skill_root = ROOT / ".agents" / "skills"
        for route in routes:
            for skill in flatten_skill_order(route):
                self.assertTrue((skill_root / skill / "SKILL.md").exists(), skill)
                self.assertNotEqual(skill, "scriptwriting")

    def test_repository_truth_sources_share_the_same_stage_order(self) -> None:
        for relative in ("AGENTS.md", "docs/智能体运行协议_v0.1.md", "agent_runtime/README.md"):
            text = (ROOT / relative).read_text(encoding="utf-8")
            positions = [
                text.index("development_packet"),
                text.index("literary_script_packet"),
                text.index("directing_packet"),
                text.index("asset_generation_packet"),
                text.index("video_prompt_packet"),
            ]
            self.assertEqual(positions, sorted(positions), relative)

    def test_active_startup_rules_do_not_route_to_nonexistent_scriptwriting_skill(self) -> None:
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        init = (ROOT / "init.md").read_text(encoding="utf-8")
        self.assertNotIn("optional `scriptwriting`", agents)
        self.assertNotIn("从 `scriptwriting` 起步", init)
        self.assertIn("universal-intake", agents)
        self.assertIn("story-development", init)

    def test_motion_prompt_and_source_registry_cover_target_platform_boundaries(self) -> None:
        skill = (ROOT / ".agents/skills/motion-prompt/SKILL.md").read_text(encoding="utf-8")
        registry = (ROOT / "docs/platform_source_registry.md").read_text(encoding="utf-8")
        for platform in ("Seedance", "Kling", "Veo"):
            self.assertIn(platform, skill)
        self.assertIn("Veo 提示词构成", registry)
        self.assertIn("真实提交前必须复查", registry)


if __name__ == "__main__":
    unittest.main()
