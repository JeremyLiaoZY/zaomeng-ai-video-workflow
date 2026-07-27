#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from generation_run_check import validate  # noqa: E402
from apply_take_review_mvp import resolve_successor_transition, update_generation_run  # noqa: E402
from generate_delivery_qc_report_mvp import determine_final_ready  # noqa: E402
from runtime_review_state import invalidate_review_gates  # noqa: E402
from media_evidence_check import validate_project as validate_media_evidence  # noqa: E402
from approve_human_review import record_human_approval  # noqa: E402


class RuntimeGovernanceTests(unittest.TestCase):
    def test_accepted_tail_is_evidence_for_default_intentional_next_shot(self) -> None:
        current = {"clip_id": "clip_001", "scene_id": "scene_a"}
        successor = {
            "clip_id": "clip_002", "scene_id": "scene_a", "generation_mode": "image_to_video",
            "first_frame_goal": "侧面近景中杯沿已经贴到嘴唇，吞咽刚开始",
            "planned_start_state": {"visible_opening_state": "杯沿已经贴到嘴唇"},
        }
        review = {"observed_end_state": {"hand": "杯子已经举到嘴边", "motion": "继续上抬"}}
        decision = resolve_successor_transition(current, successor, review)
        self.assertEqual(decision["sequence_relation"], "intentional_next_shot")
        self.assertEqual(decision["transition_strategy"], "elliptical_cut")
        self.assertEqual(decision["opening_state_source"], "director_inferred_start")
        self.assertEqual(decision["planned_start_state"], successor["planned_start_state"])
        self.assertNotEqual(decision["planned_start_state"], review["observed_end_state"])
        self.assertEqual(decision["continuity_source_state"], review["observed_end_state"])

    def test_true_extension_still_uses_observed_tail(self) -> None:
        decision = resolve_successor_transition(
            {"scene_id": "scene_a"},
            {"scene_id": "scene_a", "generation_mode": "extend_forward"},
            {"observed_end_state": {"hand": "杯子正在上抬"}},
        )
        self.assertEqual(decision["sequence_relation"], "seamless_continuation")
        self.assertEqual(decision["transition_strategy"], "continuous_action")
        self.assertEqual(decision["opening_state_source"], "observed_end_state")
        self.assertEqual(decision["planned_start_state"], {"hand": "杯子正在上抬"})

    def test_apply_review_persists_director_inferred_successor_opening(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            runtime = project / "05_runtime"
            runtime.mkdir(parents=True)
            clips = [
                {"clip_id": "clip_001", "scene_id": "scene_a", "sequence_index": 1, "status": "generated"},
                {
                    "clip_id": "clip_002", "parent_clip_id": "clip_001", "scene_id": "scene_a",
                    "sequence_index": 2, "prompt_version": "v1", "generation_mode": "image_to_video",
                    "status": "planned", "narrative_job": "开始吞咽并察觉异味", "felt_intent": "疑惑",
                    "already_happened": [], "this_clip_only": ["beat_002"], "reserved_for_later": [],
                    "planned_start_state": {"visible_opening_state": "杯沿已经贴到嘴唇"},
                    "planned_end_state": {}, "state_variant_dependencies": {"character_state_variants": [], "location_state_variants": [], "prop_state_variants": []},
                    "composition_keyframe_dependencies": [], "first_frame_goal": "侧面近景中杯沿已经贴到嘴唇",
                    "last_frame_goal": "吞咽后停住", "continuity_handoff_note": "", "continuity_locks": [],
                    "allowed_changes": [], "reference_refs": [], "shot_plan": [], "sound_layers": {},
                },
            ]
            (runtime / "sequence_project_state.json").write_text(json.dumps({"project_id": "p", "canon_revision": 1, "beats": [], "clips": clips, "take_history": []}, ensure_ascii=False), encoding="utf-8")
            (runtime / "take_review.json").write_text(json.dumps({
                "clip_id": "clip_001", "take_id": "take_001", "generation_run_id": None,
                "verdict": "accepted", "observed_start_state": {},
                "observed_end_state": {"hand": "杯子已经举到嘴边"}, "completed_beats": ["举起杯子"],
            }, ensure_ascii=False), encoding="utf-8")
            (runtime / "project_manifest.json").write_text(json.dumps({"status": "planning"}), encoding="utf-8")
            (runtime / "clip_contract.json").write_text("{}", encoding="utf-8")
            (runtime / "prompt_spec.json").write_text("{}", encoding="utf-8")
            (runtime / "run_log.md").write_text("", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/apply_take_review_mvp.py"), str(project)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            prompt_spec = json.loads((runtime / "prompt_spec.json").read_text(encoding="utf-8"))
            sequence = json.loads((runtime / "sequence_project_state.json").read_text(encoding="utf-8"))
            successor = sequence["clips"][1]
            self.assertEqual(prompt_spec["sequence_relation"], "intentional_next_shot")
            self.assertEqual(prompt_spec["opening_state_source"], "director_inferred_start")
            self.assertEqual(prompt_spec["transition_strategy"], "elliptical_cut")
            self.assertEqual(successor["planned_start_state"]["visible_opening_state"], "杯沿已经贴到嘴唇")
            self.assertEqual(successor["continuity_source_state"], {"hand": "杯子已经举到嘴边"})

    def test_seedance_under_15_seconds_defaults_to_one_multishot_generation_unit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_script = root / "script.md"
            target_project = root / "project"
            task_path = root / "task.json"
            source_script.write_text("# Script\n\n三镜短场景。\n", encoding="utf-8")
            task_path.write_text(
                json.dumps(
                    {
                        "project_name": "routing-test",
                        "workflow_mode": "manual_render",
                        "entry_stage": "script_breakdown",
                        "sequence_state_mode": "off",
                        "source_script_path": str(source_script),
                        "target_project_dir": str(target_project),
                        "shot_count_hint": 3,
                        "render_strategy": "auto",
                        "creative_context": {
                            "duration_seconds": 10,
                        },
                    }
                ),
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(ROOT / "scripts/run_agent_mvp.sh"), str(task_path)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            shot_dirs = sorted(path for path in (target_project / "02_shots").glob("shot_*") if path.is_dir())
            self.assertEqual([path.name for path in shot_dirs], ["shot_001"])
            manifest = json.loads((target_project / "05_runtime/project_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["pipeline"]["render_strategy"], "one_prompt_multishot")
            self.assertEqual(manifest["pipeline"]["generation_unit_count"], 1)
            self.assertEqual(manifest["pipeline"]["internal_shot_count"], 3)

    def test_no_script_and_legacy_scriptwriting_resolve_to_universal_intake(self) -> None:
        for entry_stage in ("auto", "scriptwriting"):
            with self.subTest(entry_stage=entry_stage), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                target_project = root / "project"
                task_path = root / "task.json"
                task_path.write_text(
                    json.dumps(
                        {
                            "project_name": "first-run",
                            "workflow_mode": "manual_render",
                            "entry_stage": entry_stage,
                            "sequence_state_mode": "off",
                            "source_script_path": "",
                            "target_project_dir": str(target_project),
                            "shot_count_hint": 1,
                            "render_strategy": "shot_per_clip",
                        }
                    ),
                    encoding="utf-8",
                )
                result = subprocess.run(
                    ["bash", str(ROOT / "scripts/run_agent_mvp.sh"), str(task_path)],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                manifest = json.loads((target_project / "05_runtime/project_manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["pipeline"]["resolved_entry_stage"], "universal_intake")
                self.assertEqual(manifest["pipeline"]["script_source_mode"], "development_required")
                self.assertEqual(manifest["current_stage"], "universal_intake_ready")

    def test_human_approval_is_append_only_history(self) -> None:
        manifest = {"review_history": [{"event": "older"}]}
        record_human_approval(manifest, "story_packet", "owner", "approved")
        self.assertEqual(len(manifest["review_history"]), 2)
        self.assertEqual(manifest["review_history"][1]["gate"], "story_packet")
        self.assertEqual(manifest["review_history"][1]["next_packet"], "asset_packet")

    def test_generation_run_fixture_passes(self) -> None:
        fixture = ROOT / "agent_runtime/examples/generation_runs.example.jsonl"
        records = [json.loads(line) for line in fixture.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(validate(records), [])

    def test_repeated_failure_cannot_stay_reroll(self) -> None:
        record = {
            "run_id": "r1", "project_id": "p", "clip_id": "c", "attempt_index": 1,
            "created_at": "2026-07-11T00:00:00Z", "surface": "seedance_2_0", "prompt_version": "v1",
            "input_mode": "text_to_video", "reference_tags": [], "change_kind": "seed_only",
            "changed_variable": "seed", "attempt_budget": 3, "good_enough_criteria": "x",
            "result_status": "not_run_fixture", "review_route": "REROLL", "is_synthetic_fixture": True,
            "failure_signature": "same_failure",
        }
        records = [{**record, "run_id": f"r{i}", "attempt_index": i} for i in range(1, 4)]
        self.assertTrue(any("must escalate" in error for error in validate(records)))

    def test_source_registry_passes(self) -> None:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/source_registry_check.py"), str(ROOT)],
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_fixture_cannot_be_reviewed_as_production(self) -> None:
        record = {
            "run_id": "fixture", "is_synthetic_fixture": True,
            "result_status": "not_run_fixture", "review_route": "pending",
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime = Path(temp_dir)
            (runtime / "generation_runs.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                update_generation_run(runtime, {"generation_run_id": "fixture", "take_id": "take", "verdict": "accepted", "repair_route": "KEEP"})

    def test_final_qc_requires_files_all_gates_and_non_fixture(self) -> None:
        manifest = {
            "is_synthetic_fixture": True,
            "delivery": {"status": "ready_to_render"},
            "review_gates": {
                name: {"ai_review": "approved", "human_review": "approved"}
                for name in ("story_packet", "asset_packet", "shot_keyframe_packet", "video_delivery_packet")
            },
        }
        ready, blockers = determine_final_ready(
            manifest,
            [{"path": "00_script/story_packet.md", "exists": False}],
            [],
            [],
            [],
        )
        self.assertFalse(ready)
        self.assertIn("synthetic fixture cannot be render_ready", blockers)
        self.assertIn("required file missing: 00_script/story_packet.md", blockers)

        manifest["is_synthetic_fixture"] = False
        manifest["review_gates"]["asset_packet"]["human_review"] = "backfilled"
        ready, blockers = determine_final_ready(manifest, [{"path": "x", "exists": True}], [], [], [])
        self.assertFalse(ready)
        self.assertIn("asset_packet.human_review not approved", blockers)

    def test_recompile_invalidates_current_and_downstream_approvals(self) -> None:
        manifest = {
            "status": "approved",
            "delivery": {"status": "ready_to_render"},
            "review_gates": {
                "story_packet": {"ai_review": "approved", "human_review": "approved"},
                "asset_packet": {"ai_review": "approved", "human_review": "approved"},
                "shot_keyframe_packet": {"ai_review": "approved", "human_review": "approved"},
                "video_delivery_packet": {"ai_review": "approved", "human_review": "approved"},
            },
        }
        changed = invalidate_review_gates(manifest, "shot_keyframe_packet", "test recompile")
        self.assertEqual(changed, ["shot_keyframe_packet", "video_delivery_packet"])
        self.assertEqual(manifest["review_gates"]["asset_packet"]["human_review"], "approved")
        self.assertEqual(manifest["review_gates"]["shot_keyframe_packet"]["human_review"], "stale")
        self.assertEqual(manifest["delivery"]["status"], "blocked")
        self.assertEqual(len(manifest["review_history"]), 2)

    def test_evolution_runner_previews_then_appends_without_draining(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo = Path(temp_dir)
            (repo / "evolution").mkdir()
            (repo / "prompts").mkdir()
            signal = {
                "signal_id": "SIG-test",
                "type": "correction",
                "created_at": "2026-07-12T00:00:00Z",
                "source": "test",
                "excerpt": "你又改我台词了",
                "fingerprint": "abc123",
                "raw_evidence_path": None,
            }
            signals = repo / "evolution" / "signals.jsonl"
            signals.write_text(json.dumps(signal, ensure_ascii=False) + "\n", encoding="utf-8")
            proposals = repo / "evolution" / "proposals.md"
            proposals.write_text("# Evolution Proposals\n\n## Pending\n\n**Proposal OLD**\n- status: pending\n", encoding="utf-8")

            preview = subprocess.run(
                [sys.executable, str(ROOT / "scripts/evolution_runner_mvp.py"), "--repo-root", str(repo)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
            self.assertIn('"mode": "preview"', preview.stdout)
            self.assertNotIn("EV-abc123", proposals.read_text(encoding="utf-8"))
            self.assertNotIn("processed_at", signals.read_text(encoding="utf-8"))

            commit = subprocess.run(
                [sys.executable, str(ROOT / "scripts/evolution_runner_mvp.py"), "--repo-root", str(repo), "--commit-proposals"],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(commit.returncode, 0, commit.stdout + commit.stderr)
            proposal_text = proposals.read_text(encoding="utf-8")
            self.assertIn("**Proposal OLD**", proposal_text)
            self.assertIn("**Proposal EV-abc123**", proposal_text)
            signal_text = signals.read_text(encoding="utf-8")
            self.assertIn("processed_at", signal_text)
            self.assertNotIn('"type":"_placeholder"', signal_text)

    def test_generated_run_requires_real_in_project_media(self) -> None:
        base = {
            "run_id": "real", "project_id": "p", "clip_id": "clip_001", "attempt_index": 1,
            "created_at": "now", "surface": "seedance_2_0", "prompt_version": "v1",
            "input_mode": "text_to_video", "reference_tags": [], "change_kind": "baseline",
            "changed_variable": "initial", "attempt_budget": 2, "good_enough_criteria": "x",
            "result_status": "generated", "review_route": "pending", "is_synthetic_fixture": False,
            "output_path": "04_videos/clip_001.mp4",
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            errors = validate([base], project)
            self.assertTrue(any("media evidence missing" in item for item in errors))
            media = project / "04_videos" / "clip_001.mp4"
            media.parent.mkdir(parents=True)
            media.write_bytes(b"video")
            self.assertEqual(validate([base], project), [])

    def test_media_evidence_rejects_accepted_manifest_without_take(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            (project / "01_assets").mkdir()
            (project / "03_audio").mkdir()
            (project / "04_videos").mkdir()
            (project / "05_runtime").mkdir()
            (project / "01_assets" / "render_manifest.json").write_text(json.dumps({"items": [{"asset_id": "a", "status": "planned"}]}), encoding="utf-8")
            (project / "03_audio" / "audio_manifest.json").write_text(json.dumps({"items": [{"audio_id": "x", "status": "pending"}]}), encoding="utf-8")
            media = project / "04_videos" / "clip.mp4"
            media.write_bytes(b"video")
            (project / "04_videos" / "video_manifest.json").write_text(json.dumps({"items": [{"unit_id": "P001", "status": "accepted", "output_path": "04_videos/clip.mp4", "generation_run_id": "run"}]}), encoding="utf-8")
            errors = validate_media_evidence(project)
            self.assertIn("video:P001:accepted_without_take_id", errors)

    def test_media_evidence_allows_empty_future_video_manifest_until_required(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            (project / "01_assets").mkdir()
            (project / "03_audio").mkdir()
            (project / "04_videos").mkdir()
            (project / "01_assets" / "render_manifest.json").write_text(
                json.dumps({"items": [{"asset_id": "a", "status": "planned"}]}), encoding="utf-8"
            )
            (project / "03_audio" / "audio_manifest.json").write_text(
                json.dumps({"items": []}), encoding="utf-8"
            )
            (project / "04_videos" / "video_manifest.json").write_text(
                json.dumps({"items": []}), encoding="utf-8"
            )
            self.assertEqual(validate_media_evidence(project), [])
            self.assertIn(
                "video_manifest_has_no_items",
                validate_media_evidence(project, require_videos=True),
            )

    def test_take_review_requires_generated_media_and_route_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            runtime = project / "05_runtime"
            runtime.mkdir(parents=True)
            media = project / "04_videos" / "clip.mp4"
            media.parent.mkdir()
            media.write_bytes(b"video")
            record = {
                "run_id": "run-1", "project_id": "p", "clip_id": "clip_001", "attempt_index": 1,
                "created_at": "now", "surface": "seedance_2_0", "prompt_version": "v1",
                "input_mode": "text_to_video", "reference_tags": [], "change_kind": "baseline",
                "changed_variable": "initial", "attempt_budget": 2, "good_enough_criteria": "x",
                "result_status": "planned", "review_route": "pending", "is_synthetic_fixture": False,
                "output_path": "04_videos/clip.mp4",
            }
            ledger = runtime / "generation_runs.jsonl"
            ledger.write_text(json.dumps(record) + "\n", encoding="utf-8")
            review = {"generation_run_id": "run-1", "take_id": "take-1", "source_status": "generated", "verdict": "accepted", "repair_route": "KEEP"}
            with self.assertRaisesRegex(SystemExit, "result_status generated or reviewed"):
                update_generation_run(runtime, review)

            record["result_status"] = "generated"
            ledger.write_text(json.dumps(record) + "\n", encoding="utf-8")
            bad_route = {**review, "repair_route": "REROLL"}
            with self.assertRaisesRegex(SystemExit, "accepted verdict requires KEEP"):
                update_generation_run(runtime, bad_route)
            updated = update_generation_run(runtime, review)
            self.assertEqual(updated["result_status"], "accepted")
            self.assertEqual(updated["take_id"], "take-1")

    def test_variation_plan_is_controlled_and_non_generating(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            runtime = project / "05_runtime"
            runtime.mkdir(parents=True)
            (runtime / "project_manifest.json").write_text(json.dumps({"project_id": "p", "manifests": {}}), encoding="utf-8")
            (runtime / "sequence_project_state.json").write_text(json.dumps({"clips": [{"clip_id": "clip_001", "narrative_job": "动作打斗开场", "felt_intent": "危险"}]}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/prepare_variation_plan_mvp.py"), str(project), "--attempt-budget", "5"],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            plan = json.loads((runtime / "variation_plan.json").read_text(encoding="utf-8"))
            self.assertEqual(plan["items"][0]["candidate_count"], 4)
            self.assertEqual(plan["items"][0]["variants"][0]["change_kind"], "baseline")
            self.assertTrue(all(item["change_kind"] == "seed_only" for item in plan["items"][0]["variants"][1:]))
            self.assertFalse(any(project.rglob("*.mp4")))

    def test_video_manifest_preserves_evidence_and_marks_prompt_change_stale(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            shot = project / "02_shots" / "shot_001"
            exports = project / "04_exports"
            videos = project / "04_videos"
            runtime = project / "05_runtime"
            for path in (shot, exports, videos, runtime):
                path.mkdir(parents=True, exist_ok=True)
            prompt = shot / "video_prompt_seedance.txt"
            prompt.write_text("[Seedance 2.0 视频生成指令]\n参考素材与主体定义\nA\n镜头1：A\n全局收束\nA", encoding="utf-8")
            (shot / "video_prompt_kling.txt").write_text("k", encoding="utf-8")
            (runtime / "project_manifest.json").write_text(json.dumps({"project_name": "p", "pipeline": {"sequence_state_enabled": False}}), encoding="utf-8")
            (runtime / "run_log.md").write_text("", encoding="utf-8")
            first = subprocess.run([sys.executable, str(ROOT / "scripts/prepare_video_stage_mvp.py"), str(project)], text=True, capture_output=True, check=False)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            manifest_path = videos / "video_manifest.json"
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            item = data["items"][0]
            item.update({"status": "accepted", "generation_run_id": "run", "accepted_take_id": "take", "output_path": "04_videos/clip.mp4"})
            manifest_path.write_text(json.dumps(data), encoding="utf-8")
            second = subprocess.run([sys.executable, str(ROOT / "scripts/prepare_video_stage_mvp.py"), str(project)], text=True, capture_output=True, check=False)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual(json.loads(manifest_path.read_text())["items"][0]["status"], "accepted")
            prompt.write_text(prompt.read_text() + "\nchanged", encoding="utf-8")
            third = subprocess.run([sys.executable, str(ROOT / "scripts/prepare_video_stage_mvp.py"), str(project)], text=True, capture_output=True, check=False)
            self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
            stale = json.loads(manifest_path.read_text())["items"][0]
            self.assertEqual(stale["status"], "stale")
            self.assertEqual(stale["previous_status"], "accepted")

    def test_one_generation_unit_can_contain_three_internal_shots(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            shot = project / "02_shots" / "shot_001"
            exports = project / "04_exports"
            videos = project / "04_videos"
            runtime = project / "05_runtime"
            for path in (shot, exports, videos, runtime):
                path.mkdir(parents=True, exist_ok=True)
            prompt = (
                "【AI导演分析｜导演讲戏】\n建议时长：10秒。\n\n"
                "[Seedance 2.0 视频生成指令]\n参考素材与主体定义\nA\n"
                "镜头1：A\n镜头2：B\n镜头3：C\n"
                "全局收束\nA"
            )
            (shot / "video_prompt_seedance.txt").write_text(prompt, encoding="utf-8")
            (shot / "video_prompt_kling.txt").write_text("k", encoding="utf-8")
            (shot / "shot_brief.md").write_text(
                "# Shot Brief\n\n- 建议时长：10秒\n- 时长来源：ai_director\n- 生成单元：unit_001\n- 内部镜头数：3\n",
                encoding="utf-8",
            )
            (shot / "shot_manifest.json").write_text(
                json.dumps({"generation_unit_id": "unit_001", "internal_shot_count": 3, "duration_source": "ai_director"}),
                encoding="utf-8",
            )
            (runtime / "project_manifest.json").write_text(
                json.dumps({"project_name": "p", "pipeline": {"sequence_state_enabled": False}}),
                encoding="utf-8",
            )
            (runtime / "run_log.md").write_text("", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/prepare_video_stage_mvp.py"), str(project)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            items = json.loads((videos / "video_manifest.json").read_text(encoding="utf-8"))["items"]
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["internal_shot_count"], 3)
            self.assertEqual(items[0]["duration_seconds"], 10)
            self.assertEqual(items[0]["duration_source"], "ai_director")

            from prompt_lint_mvp import scan_file
            self.assertEqual(scan_file(shot / "video_prompt_seedance.txt", project), [])
            (shot / "video_prompt_seedance.txt").write_text(prompt.replace("参考素材与主体定义\nA", "参考素材与主体定义\n建议10秒完成"), encoding="utf-8")
            self.assertTrue(any("must not contain seconds" in error for error in scan_file(shot / "video_prompt_seedance.txt", project)))


if __name__ == "__main__":
    unittest.main()
