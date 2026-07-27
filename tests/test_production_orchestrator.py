from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent_runtime.production_orchestrator import (
    events_path,
    initialize_run,
    load_run,
    pause_run,
    public_status,
    record_ai_review,
    record_human_review,
    record_stage_output,
    record_visual_candidate,
    record_visual_human_decision,
    record_visual_review,
    register_visual_asset,
    resume_run,
    state_path,
)


class ProductionOrchestratorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.work_root = self.root / "work"
        self.project = self.work_root / "sample_project"
        (self.project / "05_runtime").mkdir(parents=True)
        (self.project / "05_runtime" / "project_manifest.json").write_text(
            json.dumps({"project_id": "project_001", "project_name": "Synthetic Sample"}),
            encoding="utf-8",
        )
        self.counter = 0

    def tearDown(self) -> None:
        self.temp.cleanup()

    def init(self, **overrides):
        request = {
            "input_type": "no_idea",
            "content_mode": "narrative",
            "execution_mode": "simulation",
            **overrides,
        }
        return initialize_run(self.project, self.work_root, request, actor="codex")

    def artifact(self, label: str, suffix: str = ".md") -> str:
        self.counter += 1
        path = self.project / "05_runtime" / f"{self.counter:02d}_{label}{suffix}"
        path.write_text(f"SIMULATION_ONLY: {label}\n", encoding="utf-8")
        return path.relative_to(self.project).as_posix()

    def produce_and_ai_review(self, stage_id: str, verdict: str = "approved"):
        output = self.artifact(f"{stage_id}_packet")
        review = self.artifact(f"{stage_id}_review", ".json")
        record_stage_output(
            self.project,
            self.work_root,
            stage_id=stage_id,
            artifact_paths=[output],
            producer=f"producer_{stage_id}",
        )
        return record_ai_review(
            self.project,
            self.work_root,
            stage_id=stage_id,
            verdict=verdict,
            reviewer=f"reviewer_{stage_id}",
            review_record_path=review,
            reason="synthetic review",
        )

    def approve_stage(self, stage_id: str):
        return record_human_review(
            self.project,
            self.work_root,
            stage_id=stage_id,
            decision="approved",
            actor="fixture_human",
            note="SIMULATION_ONLY",
        )

    def test_no_idea_route_starts_with_development_and_zero_cost_flags(self) -> None:
        state = self.init()
        self.assertEqual(state["current_stage"], "development_packet")
        self.assertEqual(state["next_action"]["action"], "produce_stage_packet")
        self.assertFalse(state["external_calls_allowed"])
        self.assertFalse(state["paid_generation_allowed"])
        self.assertEqual([stage["stage_id"] for stage in state["stages"]], [
            "development_packet",
            "literary_script_packet",
            "directing_packet",
            "asset_generation_packet",
            "video_prompt_packet",
        ])
        self.assertTrue(state_path(self.project).is_file())
        self.assertTrue(events_path(self.project).is_file())

    def test_stage_requires_real_project_local_artifact(self) -> None:
        self.init()
        with self.assertRaisesRegex(ValueError, "does not exist"):
            record_stage_output(
                self.project,
                self.work_root,
                stage_id="development_packet",
                artifact_paths=["00_script/missing.md"],
                producer="producer",
            )
        outside = self.root / "outside.md"
        outside.write_text("outside", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "escapes"):
            record_stage_output(
                self.project,
                self.work_root,
                stage_id="development_packet",
                artifact_paths=[outside],
                producer="producer",
            )

    def test_existing_run_rejects_silent_route_reconfiguration(self) -> None:
        original = self.init()
        same = self.init()
        self.assertEqual(same["run_id"], original["run_id"])
        with self.assertRaisesRegex(ValueError, "configuration does not match"):
            self.init(content_mode="animation")

    def test_packet_producer_cannot_self_review(self) -> None:
        self.init()
        output = self.artifact("packet")
        review = self.artifact("review", ".json")
        record_stage_output(
            self.project,
            self.work_root,
            stage_id="development_packet",
            artifact_paths=[output],
            producer="same_agent",
        )
        with self.assertRaisesRegex(ValueError, "may not self"):
            record_ai_review(
                self.project,
                self.work_root,
                stage_id="development_packet",
                verdict="approved",
                reviewer="same_agent",
                review_record_path=review,
            )

    def test_fifth_ai_rejection_stops_for_human_with_exact_stage(self) -> None:
        self.init()
        for round_number in range(1, 6):
            state = self.produce_and_ai_review("development_packet", "rejected")
            if round_number < 5:
                self.assertEqual(state["next_action"]["action"], "repair_stage_packet")
        self.assertEqual(state["status"], "human_attention")
        self.assertEqual(state["human_attention"]["stage_id"], "development_packet")
        self.assertIn("5", state["human_attention"]["reason"])
        self.assertEqual(state["next_action"]["action"], "human_intervention_required")

    def test_human_revision_starts_a_new_five_review_cycle(self) -> None:
        self.init()
        state = self.produce_and_ai_review("development_packet", "approved")
        self.assertEqual(state["next_action"]["action"], "human_packet_review")
        state = record_human_review(
            self.project,
            self.work_root,
            stage_id="development_packet",
            decision="revise",
            actor="user",
            note="adjust premise",
        )
        stage = state["stages"][0]
        self.assertEqual(stage["review_cycle"], 2)
        self.assertEqual(stage["ai_review_round"], 0)
        self.assertEqual(state["next_action"]["action"], "repair_stage_packet")

    def test_pause_and_reload_preserve_exact_next_action(self) -> None:
        self.init()
        output = self.artifact("paused_packet")
        paused = pause_run(self.project, self.work_root, reason="user left", actor="user")
        self.assertEqual(paused["next_action"]["action"], "resume_required")
        with self.assertRaisesRegex(ValueError, "is paused"):
            record_stage_output(
                self.project,
                self.work_root,
                stage_id="development_packet",
                artifact_paths=[output],
                producer="producer",
            )
        loaded = load_run(self.project, self.work_root)
        self.assertEqual(loaded["status"], "paused")
        resumed = resume_run(self.project, self.work_root, actor="user")
        self.assertEqual(resumed["next_action"]["action"], "produce_stage_packet")

    def test_visual_candidate_producer_cannot_self_review(self) -> None:
        self.init(approved_script=True)
        self.produce_and_ai_review("development_packet")
        self.approve_stage("development_packet")
        self.produce_and_ai_review("directing_packet")
        self.approve_stage("directing_packet")
        self.produce_and_ai_review("asset_generation_packet")
        register_visual_asset(self.project, self.work_root, asset_id="CHAR-001", name="主角身份板", actor="codex")
        candidate = self.artifact("candidate", ".json")
        record_visual_candidate(
            self.project,
            self.work_root,
            asset_id="CHAR-001",
            candidate_path=candidate,
            producer="image_producer",
            candidate_mode="synthetic_placeholder",
        )
        with self.assertRaisesRegex(ValueError, "may not review"):
            record_visual_review(
                self.project,
                self.work_root,
                asset_id="CHAR-001",
                verdict="approved",
                reviewer="image_producer",
            )

    def test_third_visual_rejection_names_asset_and_stops_for_human(self) -> None:
        self.init(approved_script=True)
        for stage_id in ("development_packet", "directing_packet"):
            self.produce_and_ai_review(stage_id)
            self.approve_stage(stage_id)
        self.produce_and_ai_review("asset_generation_packet")
        register_visual_asset(self.project, self.work_root, asset_id="SCENE-001", name="剧情服务全景母图", actor="codex")
        for attempt in range(1, 4):
            candidate = self.artifact(f"candidate_{attempt}", ".json")
            record_visual_candidate(
                self.project,
                self.work_root,
                asset_id="SCENE-001",
                candidate_path=candidate,
                producer=f"image_producer_{attempt}",
                candidate_mode="synthetic_placeholder",
            )
            state = record_visual_review(
                self.project,
                self.work_root,
                asset_id="SCENE-001",
                verdict="rejected",
                reviewer=f"vlm_reviewer_{attempt}",
                reason=f"synthetic failure {attempt}",
            )
        self.assertEqual(state["status"], "human_attention")
        self.assertEqual(state["human_attention"]["asset_id"], "SCENE-001")
        self.assertEqual(state["human_attention"]["asset_name"], "剧情服务全景母图")
        self.assertTrue(state["human_attention"]["candidate_path"].endswith("candidate_3.json"))
        with self.assertRaisesRegex(ValueError, "named visual asset"):
            record_human_review(
                self.project,
                self.work_root,
                stage_id="asset_generation_packet",
                decision="approved",
                actor="user",
                note="must not bypass asset-specific intervention",
            )

    def test_visual_human_correction_opens_new_three_attempt_cycle(self) -> None:
        self.init(approved_script=True)
        for stage_id in ("development_packet", "directing_packet"):
            self.produce_and_ai_review(stage_id)
            self.approve_stage(stage_id)
        self.produce_and_ai_review("asset_generation_packet")
        register_visual_asset(self.project, self.work_root, asset_id="CHAR-001", name="主角身份板", actor="codex")
        for attempt in range(1, 4):
            candidate = self.artifact(f"candidate_{attempt}", ".json")
            record_visual_candidate(
                self.project,
                self.work_root,
                asset_id="CHAR-001",
                candidate_path=candidate,
                producer=f"producer_{attempt}",
                candidate_mode="synthetic_placeholder",
            )
            record_visual_review(
                self.project,
                self.work_root,
                asset_id="CHAR-001",
                verdict="rejected",
                reviewer=f"reviewer_{attempt}",
            )
        state = record_visual_human_decision(
            self.project,
            self.work_root,
            asset_id="CHAR-001",
            decision="revise",
            actor="user",
            correction="脸部更近，右下角只露后脑勺",
        )
        asset = state["stages"][2]["visual_assets"]["CHAR-001"]
        self.assertEqual(asset["cycle"], 2)
        self.assertEqual(asset["attempts_in_cycle"], 0)
        self.assertEqual(asset["attempt_limit"], 3)
        self.assertIn("后脑勺", asset["user_correction"])
        self.assertEqual(state["next_action"]["action"], "create_or_import_visual_candidate")

    def test_full_no_idea_simulation_stops_after_seedance_prompt_human_gate(self) -> None:
        self.init()
        for stage_id in ("development_packet", "literary_script_packet", "directing_packet"):
            self.produce_and_ai_review(stage_id)
            self.approve_stage(stage_id)
        self.produce_and_ai_review("asset_generation_packet")
        register_visual_asset(self.project, self.work_root, asset_id="SCENE-001", name="场景母图", actor="codex")
        candidate = self.artifact("synthetic_visual_candidate", ".json")
        record_visual_candidate(
            self.project,
            self.work_root,
            asset_id="SCENE-001",
            candidate_path=candidate,
            producer="image_fixture",
            candidate_mode="synthetic_placeholder",
        )
        record_visual_review(
            self.project,
            self.work_root,
            asset_id="SCENE-001",
            verdict="approved",
            reviewer="vlm_fixture",
            reason="structure-only simulation",
        )
        self.approve_stage("asset_generation_packet")
        self.produce_and_ai_review("video_prompt_packet")
        state = self.approve_stage("video_prompt_packet")
        self.assertEqual(state["status"], "completed")
        self.assertEqual(state["next_action"]["action"], "stop_at_video_prompt_human_gate")
        self.assertFalse(state["next_action"]["external_execution"])
        event_lines = events_path(self.project).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(event_lines), state["event_sequence"])

    def test_public_status_exposes_human_attention_without_creative_payloads(self) -> None:
        state = self.init()
        status = public_status(state)
        self.assertTrue(status["available"])
        self.assertEqual(status["active_project_key"], state["active_project_key"])
        self.assertFalse(status["paid_generation_allowed"])
        self.assertNotIn("route_request", status)
        self.assertNotIn("stages", status)


if __name__ == "__main__":
    unittest.main()
