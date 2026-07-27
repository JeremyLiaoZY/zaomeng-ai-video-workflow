from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "auto_edit_bridge_mvp.py"
SPEC = importlib.util.spec_from_file_location("auto_edit_bridge_mvp", SCRIPT_PATH)
assert SPEC and SPEC.loader
bridge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bridge)


def sample_job() -> dict:
    return {
        "version": "zaomeng.auto_edit_job.v1",
        "job_id": "job_test",
        "project_id": "project_test",
        "project_name": "contract test",
        "script_text": "先建立空间，再给出结果。",
        "target": {"width": 360, "height": 640, "fps": 30, "duration_ms": 2000},
        "primary_audio": {
            "asset_id": "audio_001",
            "role": "voiceover",
            "path": "voice.wav",
            "duration_ms": 2000,
            "segments": [
                {"segment_id": "nar_001", "start_ms": 0, "end_ms": 1000, "text": "先建立空间"},
                {"segment_id": "nar_002", "start_ms": 1000, "end_ms": 2000, "text": "再给出结果"},
            ],
        },
        "visual_beats": [
            {
                "visual_beat_id": "beat_001",
                "narration_segment_id": "nar_001",
                "start_ms": 0,
                "end_ms": 1000,
                "narration_text": "先建立空间",
                "label": "建立",
                "selling_point": "",
                "visual_goal": "明确人物与空间",
                "source_type": "visual_only",
                "candidates": [
                    {
                        "candidate_id": "candidate_001",
                        "asset_id": "asset_001",
                        "take_id": "take_001",
                        "review_status": "structural_simulation",
                        "review_evidence_path": "simulation_only",
                        "path": "first.mp4",
                        "source_in_ms": 100,
                        "source_out_ms": 1600,
                        "semantic_summary": "人物走入空间",
                        "semantic_score": 0.9,
                        "has_audio": False,
                        "default_use_original_audio": False,
                        "default_audio_gain_db": -24,
                    }
                ],
            },
            {
                "visual_beat_id": "beat_002",
                "narration_segment_id": "nar_002",
                "start_ms": 1000,
                "end_ms": 2000,
                "narration_text": "再给出结果",
                "label": "结果",
                "selling_point": "",
                "visual_goal": "稳定显示动作结果",
                "source_type": "visual_only",
                "candidates": [
                    {
                        "candidate_id": "candidate_002",
                        "asset_id": "asset_002",
                        "take_id": "take_002",
                        "review_status": "structural_simulation",
                        "review_evidence_path": "simulation_only",
                        "path": "second.mp4",
                        "source_in_ms": 200,
                        "source_out_ms": 1700,
                        "semantic_summary": "动作结束并停稳",
                        "semantic_score": 0.88,
                        "has_audio": True,
                        "default_use_original_audio": True,
                        "default_audio_gain_db": -30,
                    }
                ],
            },
        ],
        "subtitle_cues": [
            {"start_ms": 0, "end_ms": 1000, "text": "先建立空间"},
            {"start_ms": 1000, "end_ms": 2000, "text": "再给出结果"},
        ],
        "render_policy": {
            "renderer": "ffmpeg",
            "allowed_transitions": ["cut"],
            "allow_original_audio": True,
            "require_continuous_timeline": True,
            "require_probe_pass": True,
        },
    }


def sample_result() -> dict:
    return {
        "clips": [
            {
                "visual_beat_id": "beat_001",
                "candidate_id": "candidate_001",
                "source_in_ms": 100,
                "source_out_ms": 1100,
                "label": "建立",
                "visual_goal": "明确人物与空间",
            },
            {
                "visual_beat_id": "beat_002",
                "candidate_id": "candidate_002",
                "source_in_ms": 200,
                "source_out_ms": 1200,
                "label": "结果",
                "visual_goal": "稳定显示动作结果",
            },
        ]
    }


def sample_audio_track() -> dict:
    return {
        "track_id": "track_music_001",
        "cue_id": "cue_music_001",
        "asset_id": "audio_music_001",
        "layer": "music",
        "path": "bgm.wav",
        "source_in_ms": 0,
        "source_out_ms": 2000,
        "timeline_in_ms": 0,
        "timeline_out_ms": 2000,
        "gain_db": -18.0,
        "fade_in_ms": 100,
        "fade_out_ms": 200,
        "duck_under_dialogue": True,
        "status": "structural_simulation",
        "review_evidence_path": "simulation_only",
        "rights_status": "simulation_only",
    }


class AutoEditBridgeContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path("/tmp/zaomeng-auto-edit-contract-test")

    def test_compiles_fast_aicut_closed_set_contract(self) -> None:
        job = sample_job()
        checks = bridge.validate_job(job, self.base)
        payload = bridge.compile_fast_aicut_input(job)

        self.assertIn("closed_candidate_set", checks)
        self.assertEqual(payload["contract"], "workbench.edit_plan.v1")
        self.assertEqual(
            [item["visual_beat_id"] for item in payload["requirements"]],
            ["beat_001", "beat_002"],
        )
        self.assertEqual(payload["requirements"][0]["candidates"][0]["id"], "candidate_001")

    def test_accepts_valid_choices_and_normalizes_plan(self) -> None:
        job = sample_job()
        plan = bridge.accept_fast_aicut_result(job, sample_result(), self.base)
        checks = bridge.validate_plan(plan, self.base)

        self.assertEqual(plan["version"], "zaomeng.edit_plan.v1")
        self.assertTrue(plan["clips"][1]["use_original_audio"])
        self.assertEqual(plan["clips"][1]["timeline_in_ms"], 1000)
        self.assertEqual(plan["clips"][1]["timeline_out_ms"], 2000)
        self.assertEqual(plan["clips"][0]["path"], "first.mp4")
        self.assertEqual(plan["primary_audio"]["path"], "voice.wav")
        self.assertIn("continuous_timeline", checks)

    def test_rejects_choice_outside_closed_candidate_set(self) -> None:
        result = sample_result()
        result["clips"][1]["candidate_id"] = "invented_candidate"

        with self.assertRaisesRegex(bridge.ContractError, "outside the closed set"):
            bridge.accept_fast_aicut_result(sample_job(), result, self.base)

    def test_rejects_non_continuous_visual_timeline(self) -> None:
        job = sample_job()
        job["visual_beats"][1]["start_ms"] = 1100

        with self.assertRaisesRegex(bridge.ContractError, "does not continue"):
            bridge.validate_job(job, self.base)

    def test_preserves_resolved_music_track_and_mix_policy_in_edit_plan(self) -> None:
        job = sample_job()
        job["audio_cue_sheet_path"] = "03_audio/audio_cue_sheet.json"
        job["mix_policy"] = bridge.default_mix_policy()
        job["audio_tracks"] = [sample_audio_track()]
        job["render_policy"]["export_stems"] = True
        job["render_policy"]["stem_format"] = "mp3"

        checks = bridge.validate_job(job, self.base)
        plan = bridge.accept_fast_aicut_result(job, sample_result(), self.base)
        plan_checks = bridge.validate_plan(plan, self.base)

        self.assertIn("typed_audio_tracks", checks)
        self.assertIn("audio_rights_gate", plan_checks)
        self.assertEqual(plan["audio_tracks"][0]["layer"], "music")
        self.assertTrue(plan["render_policy"]["export_stems"])

    def test_rejects_accepted_audio_without_cleared_rights(self) -> None:
        job = sample_job()
        track = sample_audio_track()
        track["status"] = "accepted"
        track["rights_status"] = "simulation_only"
        job["audio_cue_sheet_path"] = "03_audio/audio_cue_sheet.json"
        job["mix_policy"] = bridge.default_mix_policy()
        job["audio_tracks"] = [track]

        with self.assertRaisesRegex(bridge.ContractError, "rights are not cleared"):
            bridge.validate_job(job, self.base)

    def test_audio_cue_sheet_template_is_valid_as_a_planned_non_renderable_sheet(self) -> None:
        template = json.loads(
            (REPO_ROOT / "templates" / "runtime" / "audio_cue_sheet.template.json").read_text(encoding="utf-8")
        )
        checks = bridge.validate_audio_cue_sheet(template, REPO_ROOT)
        self.assertIn("music_need_decision_recorded", checks)
        self.assertEqual(bridge.resolved_tracks_from_cue_sheet(template), [])

    def test_zero_cost_simulation_renders_bgm_sfx_and_final_mix_stems(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            report = bridge.simulate_case("commercial", Path(temp))
            stems = report["output"]["stems"]

            self.assertEqual(report["classification"], "zero-cost structural simulation")
            self.assertEqual(stems["final_mix"]["status"], "created")
            self.assertEqual(stems["bgm"]["status"], "created")
            self.assertEqual(stems["sound_effects"]["status"], "created")
            self.assertTrue(Path(stems["final_mix"]["path"]).is_file())


if __name__ == "__main__":
    unittest.main()
