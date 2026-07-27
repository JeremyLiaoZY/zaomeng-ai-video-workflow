#!/usr/bin/env python3
from __future__ import annotations

import tempfile
import unittest
import json
from unittest.mock import patch
from pathlib import Path

from scripts.compile_shot_artifacts_mvp import read_previous_state
from workflow_mvp.server import (
    MAX_REQUEST_BYTES,
    REPO_ROOT,
    DEFAULT_REWORK_ATTEMPT_BUDGET,
    build_visual_target_contract,
    build_evolution_command,
    build_task,
    discover_projects,
    ensure_project_output_path,
    ensure_workspace_path,
    export_asset_media,
    ai_review_asset_media,
    project_snapshot,
    prepare_rework_prompt,
    production_runtime_snapshot,
    queue_initial_asset_generation,
    request_origin_allowed,
    review_rework_candidate,
    import_asset_media,
    import_video_media,
    review_asset_media,
    stage_prompt_references,
    update_storyboard,
    update_project_decision,
    resolve_work_project,
    update_project_text,
    validate_content_length,
    visual_review_needs_missing_evidence,
    visual_review_signature,
    write_task_file,
)


class WorkflowServerSecurityTests(unittest.TestCase):
    def test_workspace_path_rejects_escape_and_symlink_escape(self) -> None:
        with self.assertRaisesRegex(ValueError, "inside the repository"):
            ensure_workspace_path("/tmp")
        temp_root = REPO_ROOT / ".tmp" / "security-test"
        temp_root.mkdir(parents=True, exist_ok=True)
        link = temp_root / "outside"
        link.unlink(missing_ok=True)
        link.symlink_to("/tmp")
        try:
            with self.assertRaisesRegex(ValueError, "inside the repository"):
                ensure_workspace_path(str(link / "project"))
        finally:
            link.unlink(missing_ok=True)

    def test_task_validation_rejects_unsafe_id_and_path(self) -> None:
        with self.assertRaises(ValueError):
            build_task({"task_type": "unknown", "target_project_dir": str(REPO_ROOT / "work" / "x")})
        task = build_task({"task_id": "../escape", "target_project_dir": str(REPO_ROOT / "work" / "x")})
        with self.assertRaisesRegex(ValueError, "task_id"):
            write_task_file(task)
        with self.assertRaisesRegex(ValueError, "child of work"):
            ensure_project_output_path(str(REPO_ROOT))
        self.assertEqual(ensure_project_output_path(str(REPO_ROOT / "work" / "safe-project")), (REPO_ROOT / "work" / "safe-project").resolve())

    def test_task_builder_preserves_valid_runtime_route_fields(self) -> None:
        task = build_task(
            {
                "task_type": "auto",
                "project_name": "First project",
                "target_project_dir": str(REPO_ROOT / "work" / "first-project"),
                "workflow_mode": "manual_render",
                "entry_stage": "universal_intake",
                "sequence_state_mode": "required",
                "render_strategy": "shot_per_clip",
            }
        )
        self.assertEqual(task["workflow_mode"], "manual_render")
        self.assertEqual(task["entry_stage"], "universal_intake")
        self.assertEqual(task["sequence_state_mode"], "required")
        self.assertEqual(task["render_strategy"], "shot_per_clip")
        with self.assertRaisesRegex(ValueError, "entry_stage"):
            build_task(
                {
                    "target_project_dir": str(REPO_ROOT / "work" / "invalid"),
                    "entry_stage": "nonexistent_skill",
                }
            )

    def test_project_discovery_returns_empty_when_work_folder_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("workflow_mvp.server.REPO_ROOT", Path(temp_dir)):
                self.assertEqual(discover_projects(), [])

    def test_previous_state_cannot_escape_project(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir) / "project"
            shot = project / "02_shots" / "shot_002"
            shot.mkdir(parents=True)
            outside = Path(temp_dir) / "outside.json"
            outside.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "escapes project"):
                read_previous_state(project, shot, "../../../../outside.json")

    def test_request_limit_and_evolution_commit_authorization(self) -> None:
        self.assertEqual(validate_content_length("1024"), 1024)
        with self.assertRaises(OverflowError):
            validate_content_length(str(MAX_REQUEST_BYTES + 1))
        self.assertEqual(build_evolution_command({"mode": "preview"})[-1], str(REPO_ROOT / "scripts" / "evolution_runner_mvp.py"))
        with self.assertRaisesRegex(PermissionError, "not_authorized"):
            build_evolution_command({"mode": "commit_proposals", "approval_token": "wrong"}, expected_token="correct")
        cmd = build_evolution_command({"mode": "commit_proposals", "approval_token": "correct"}, expected_token="correct")
        self.assertEqual(cmd[-1], "--commit-proposals")

    def test_mutation_origin_guard_rejects_cross_site_requests(self) -> None:
        self.assertTrue(request_origin_allowed("", "", "127.0.0.1:8765"))
        self.assertTrue(request_origin_allowed("http://127.0.0.1:8765", "same-origin", "127.0.0.1:8765"))
        self.assertFalse(request_origin_allowed("https://malicious.example", "cross-site", "127.0.0.1:8765"))
        self.assertFalse(request_origin_allowed("http://localhost:9000", "same-site", "127.0.0.1:8765"))

    @unittest.skipUnless(
        (REPO_ROOT / "work" / "real_pilot_rain_letter_3shot").is_dir(),
        "private real-project fixture is intentionally absent from the public release",
    )
    def test_workbench_snapshot_reads_registered_project_only(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid project name"):
            resolve_work_project("../outside")
        snapshot = project_snapshot("real_pilot_rain_letter_3shot")
        self.assertGreaterEqual(len(snapshot["assets"]), 18)
        planned_scene_variants = {
            asset["variant"]
            for asset in snapshot["assets"]
            if asset["type"] == "scene" and not asset["media_exists"]
        }
        self.assertEqual(planned_scene_variants, set())
        self.assertEqual(snapshot["generation_unit"]["internal_shot_count"], 3)
        self.assertEqual(snapshot["generation_unit"]["target_duration_sec"], 10)
        self.assertIn("[Seedance 2.0 视频生成指令]", snapshot["generation_unit"]["seedance_prompt"])
        self.assertEqual(
            [document["id"] for document in snapshot["script_documents"]],
            ["series_bible", "master_outline", "episode_map", "episode_outline", "literary_script"],
        )

    def test_workbench_reads_orchestrator_sidecar_without_inferring_approval(self) -> None:
        from agent_runtime.production_orchestrator import initialize_run, pause_run

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            work_root = root / "work"
            project = work_root / "runtime-project"
            (project / "05_runtime").mkdir(parents=True)
            (project / "05_runtime" / "project_manifest.json").write_text(
                json.dumps({"project_id": "project_001", "project_name": "Runtime Project"}),
                encoding="utf-8",
            )
            initialize_run(
                project,
                work_root,
                {"input_type": "no_idea", "content_mode": "narrative", "execution_mode": "simulation"},
                actor="test",
            )
            pause_run(project, work_root, reason="test pause", actor="test")
            with patch("workflow_mvp.server.REPO_ROOT", root):
                runtime = production_runtime_snapshot(project)
            self.assertTrue(runtime["available"])
            self.assertEqual(runtime["status"], "paused")
            self.assertEqual(runtime["next_action"]["action"], "resume_required")
            self.assertFalse(runtime["paid_generation_allowed"])

    def test_project_text_edit_checks_conflicts_and_invalidates_review(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            prompt_path = project / "02_shots" / "shot_001" / "prompt.txt"
            prompt_path.parent.mkdir(parents=True)
            prompt_path.write_text("old", encoding="utf-8")
            runtime = project / "05_runtime"
            runtime.mkdir()
            (runtime / "project_manifest.json").write_text('{"review_gates": {}, "review_history": []}', encoding="utf-8")
            with patch("workflow_mvp.server.resolve_work_project", return_value=project):
                result = update_project_text("demo", "02_shots/shot_001/prompt.txt", "new", "old")
                self.assertEqual(prompt_path.read_text(encoding="utf-8"), "new")
                self.assertEqual(result["invalidated_gates"], ["shot_keyframe_packet", "video_delivery_packet"])
                with self.assertRaisesRegex(RuntimeError, "edit_conflict"):
                    update_project_text("demo", "02_shots/shot_001/prompt.txt", "again", "old")
                with self.assertRaisesRegex(ValueError, "editable folders"):
                    update_project_text("demo", "../outside.txt", "x", "x")

    def test_four_path_project_decision_persists_recommendation_or_custom_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            script_dir = project / "00_script"
            runtime = project / "05_runtime"
            script_dir.mkdir(parents=True)
            runtime.mkdir()
            decisions = {
                "version": "1.0",
                "decisions": [{
                    "decision_id": "d1", "status": "pending",
                    "options": [
                        {"option_id": "a", "label": "推荐", "recommended": True},
                        {"option_id": "b", "label": "备选"},
                        {"option_id": "c", "label": "备选"},
                        {"option_id": "custom", "label": "自定义", "allows_custom_text": True},
                    ],
                }],
            }
            (script_dir / "project_decisions.json").write_text(json.dumps(decisions, ensure_ascii=False), encoding="utf-8")
            (runtime / "project_manifest.json").write_text('{"review_gates": {}, "review_history": []}', encoding="utf-8")
            with patch("workflow_mvp.server.resolve_work_project", return_value=project):
                result = update_project_decision("demo", {"decision_id": "d1", "option_id": "a"})
                self.assertEqual(result["decision"]["selected_option_id"], "a")
                custom = update_project_decision("demo", {"decision_id": "d1", "option_id": "custom", "custom_value": "更克制"})
                self.assertEqual(custom["decision"]["custom_value"], "更克制")
                with self.assertRaisesRegex(ValueError, "requires text"):
                    update_project_decision("demo", {"decision_id": "d1", "option_id": "custom"})
            saved = json.loads((script_dir / "project_decisions.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["decisions"][0]["selected_option_id"], "custom")

    def test_asset_import_and_rejection_create_reviewable_rework_task(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            assets = project / "01_assets"
            runtime = project / "05_runtime"
            assets.mkdir()
            runtime.mkdir()
            library = {
                "project_name": "demo",
                "characters": [],
                "locations": [{
                    "asset_id": "scene-001",
                    "name": "测试场景",
                    "output_paths": ["01_assets/locations/scene-001_spatial-master-wide.png"],
                    "output_statuses": {"01_assets/locations/scene-001_spatial-master-wide.png": "planned"},
                    "status": "planned",
                }],
                "props": [],
                "color_palettes": [],
                "composition_keyframes": [],
            }
            render = {"waves": [{"items": [{
                "asset_id": "scene-001",
                "output_path": "01_assets/locations/scene-001_spatial-master-wide.png",
                "status": "planned",
            }]}]}
            (assets / "asset_library_manifest.json").write_text(json.dumps(library), encoding="utf-8")
            (assets / "render_manifest.json").write_text(json.dumps(render), encoding="utf-8")
            (runtime / "project_manifest.json").write_text('{"review_gates": {}, "review_history": []}', encoding="utf-8")
            with patch("workflow_mvp.server.resolve_work_project", return_value=project):
                imported = import_asset_media(
                    "demo",
                    "scene-001:1:scene-001_spatial-master-wide",
                    "external.png",
                    b"\x89PNG\r\n\x1a\nfixture",
                )
                self.assertEqual(imported["relative_path"], "01_assets/locations/scene-001_spatial-master-wide.png")
                self.assertTrue((project / imported["relative_path"]).exists())
                replaced = import_asset_media(
                    "demo",
                    "scene-001:1:scene-001_spatial-master-wide",
                    "replacement.png",
                    b"\x89PNG\r\n\x1a\nreplacement",
                )
                result = review_asset_media("demo", imported["asset_id"], "rejected", "空间角度不符合需求")
                candidate = import_asset_media(
                    "demo",
                    imported["asset_id"],
                    "candidate.png",
                    b"\x89PNG\r\n\x1a\ncandidate",
                )
                export_result = export_asset_media("demo", [imported["asset_id"]])
            self.assertTrue(replaced["archived_previous"])
            self.assertTrue((project / replaced["archived_previous"]).exists())
            self.assertEqual(result["decision"], "rejected")
            self.assertEqual(result["rework"]["status"], "awaiting_rework")
            self.assertEqual(candidate["rework_task"]["status"], "candidate_imported")
            queue = json.loads((runtime / "asset_rework_queue.json").read_text(encoding="utf-8"))
            self.assertEqual(queue["items"][0]["human_rejection_reason"], "空间角度不符合需求")
            self.assertEqual(queue["items"][0]["candidate_path"], candidate["relative_path"])
            export_path = REPO_ROOT / ".tmp" / "workbench_exports" / export_result["download_url"].split("/")[-1]
            self.assertTrue(export_path.exists())
            export_path.unlink()

    def test_visual_target_contract_has_authority_and_bounded_stop_rules(self) -> None:
        target = {
            "id": "scene-001:1:master",
            "asset_id": "scene-001",
            "name": "剧情空间母图",
            "type": "scene",
            "usage_context": "服务第一集门口追逐剧情",
            "details": ["门、走廊和楼梯空间关系可见", "保持夜雨光线"],
        }
        contract = build_visual_target_contract(
            target,
            "生成剧情空间母图，不要文字。",
            [{"asset_id": "char-001", "path": "01_assets/char.png", "usage_context": "只锁人物比例"}],
            generation_origin="initial_asset",
        )
        self.assertEqual(contract["generation_origin"], "initial_asset")
        self.assertEqual(contract["authority_references"][0]["authority"], "只锁人物比例")
        self.assertTrue(any(str(DEFAULT_REWORK_ATTEMPT_BUDGET) in rule for rule in contract["stop_rules"]))
        self.assertIn("阻断问题", contract["pass_rule"])

    def test_visual_review_stop_signals_are_deterministic(self) -> None:
        first = {
            "root_cause": "角色参考职责冲突",
            "deviations": ["脸部身份漂移", "服装颜色错误"],
            "blocking_issues": [],
        }
        reordered = {
            "root_cause": "角色参考职责冲突",
            "deviations": ["服装颜色错误", "脸部身份漂移"],
            "blocking_issues": [],
        }
        self.assertEqual(visual_review_signature(first), visual_review_signature(reordered))
        self.assertTrue(visual_review_needs_missing_evidence({"blocking_issues": ["缺少可比对的侧脸参考"]}))
        self.assertFalse(visual_review_needs_missing_evidence(first))

    def test_initial_asset_generation_queues_t2i_loop_without_real_call(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            assets = project / "01_assets"
            runtime = project / "05_runtime"
            assets.mkdir()
            runtime.mkdir()
            (assets / "scene-prompt.txt").write_text("一张干净的剧情空间母图", encoding="utf-8")
            library = {
                "project_name": "demo",
                "characters": [],
                "locations": [{
                    "asset_id": "scene-001",
                    "name": "剧情空间母图",
                    "output_paths": ["01_assets/locations/scene-master.png"],
                    "output_statuses": {"01_assets/locations/scene-master.png": "planned"},
                    "status": "planned",
                }],
                "props": [],
                "color_palettes": [],
                "composition_keyframes": [],
            }
            render = {"waves": [{"items": [{
                "asset_id": "scene-001",
                "output_path": "01_assets/locations/scene-master.png",
                "prompt_source": "01_assets/scene-prompt.txt",
                "status": "planned",
            }]}]}
            (assets / "asset_library_manifest.json").write_text(json.dumps(library), encoding="utf-8")
            (assets / "render_manifest.json").write_text(json.dumps(render), encoding="utf-8")
            with patch("workflow_mvp.server.resolve_work_project", return_value=project), patch(
                "workflow_mvp.server.image_generation_capability", return_value={"configured": True, "model": "gpt-image-2"}
            ), patch(
                "workflow_mvp.server.require_paid_image_authorization",
                return_value={"allowed": True, "max_attempts": 3},
            ), patch(
                "workflow_mvp.server.schedule_rework_generation",
                side_effect=lambda _project, task_id, force=False: {"task_id": task_id, "status": "queued"},
            ):
                result = queue_initial_asset_generation("demo", "scene-001:1:scene-master", "auth-test")
            self.assertEqual(result["status"], "queued")
            queue = json.loads((runtime / "asset_rework_queue.json").read_text(encoding="utf-8"))
            task = queue["items"][0]
            self.assertEqual(task["generation_origin"], "initial_asset")
            self.assertEqual(task["attempt_budget"], 3)
            self.assertEqual(task["cost_authorization_id"], "auth-test")
            self.assertEqual(task["visual_target_contract"]["generation_origin"], "initial_asset")

            with patch("workflow_mvp.server.asset_prompt_data", return_value=("原始提示词", "prompt.txt")), patch(
                "workflow_mvp.server.asset_generation_references", return_value=[]
            ):
                prompt, references, include_failed = prepare_rework_prompt(
                    "demo", project, task, {"type": "scene"}, {}, "01_assets/locations/scene-master.png"
                )
            self.assertEqual(references, [])
            self.assertFalse(include_failed)
            self.assertIn("不虚构参考图", prompt)

    def test_third_failed_candidate_names_asset_for_human_attention(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            runtime = project / "05_runtime"
            runtime.mkdir(parents=True)
            task = {
                "task_id": "asset-rework-scene-001-test",
                "asset_key": "scene-001:1:master",
                "asset_id": "scene-001",
                "status": "candidate_generated",
                "attempt_index": 3,
                "attempt_budget": 3,
            }
            (runtime / "asset_rework_queue.json").write_text(
                json.dumps({"version": "1.0", "items": [task]}), encoding="utf-8"
            )
            target = {
                "id": task["asset_key"], "name": "旧小区入口", "variant": "剧情空间母图",
                "type": "scene", "type_label": "场景", "usage_context": "锁定追逐空间", "details": [],
            }
            rejected = {
                "decision": "rejected", "summary": "楼梯方向错误", "passed_checks": [],
                "blocking_issues": ["楼梯方向错误"], "rework_direction": "只修楼梯方向",
                "visible_state": "楼梯向左", "matched": [], "deviations": ["楼梯方向错误"],
                "root_cause": "空间轴线错误", "preserve": ["保持入口和雨夜光线"], "patch_scope": "仅楼梯区域",
            }
            with patch("workflow_mvp.server.asset_prompt_data", return_value=("场景提示词", "prompt.md")), patch(
                "workflow_mvp.server.run_ai_visual_review", return_value=rejected
            ):
                should_continue = review_rework_candidate(
                    "demo", project, task["task_id"], task, target, {"asset_id": "scene-001"},
                    "01_assets/scene.png", [], "01_assets/candidates/attempt-03.png", 3, 3,
                )
            self.assertFalse(should_continue)
            saved = json.loads((runtime / "asset_rework_queue.json").read_text(encoding="utf-8"))["items"][0]
            self.assertEqual(saved["status"], "needs_human_intervention")
            self.assertTrue(saved["requires_human_attention"])
            self.assertEqual(saved["human_attention_asset_name"], "旧小区入口")
            self.assertEqual(saved["human_attention_variant"], "剧情空间母图")
            self.assertIn("第 3/3 次", saved["human_attention_reason"])

    def test_video_import_is_registered_and_left_pending_review(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            videos = project / "04_videos"
            runtime = project / "05_runtime"
            videos.mkdir()
            runtime.mkdir()
            video_manifest = {
                "version": "2.0",
                "items": [{
                    "unit_id": "P001",
                    "output_path": "04_videos/video-P001.mp4",
                    "status": "planned",
                    "review_route": "pending",
                }],
            }
            (videos / "video_manifest.json").write_text(json.dumps(video_manifest), encoding="utf-8")
            (runtime / "project_manifest.json").write_text('{"review_gates": {}, "review_history": []}', encoding="utf-8")
            with patch("workflow_mvp.server.resolve_work_project", return_value=project), patch(
                "workflow_mvp.server.probe_video_file",
                return_value={"format": "mov,mp4,m4a,3gp,3g2,mj2", "duration_seconds": 10.0, "codec": "h264", "width": 720, "height": 1280},
            ):
                result = import_video_media("demo", "P001", "rain-letter.mp4", b"fixture-video")
                replacement = import_video_media("demo", "P001", "rain-letter-replacement.mp4", b"fixture-video-2")
            self.assertEqual(result["relative_path"], "04_videos/video-P001.mp4")
            self.assertTrue((project / result["relative_path"]).is_file())
            self.assertTrue(replacement["archived_previous"])
            saved = json.loads((videos / "video_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["items"][0]["status"], "needs_review")
            self.assertEqual(saved["items"][0]["review_route"], "workbench_video_review_pending")
            project_manifest = json.loads((runtime / "project_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(project_manifest["review_gates"]["video_delivery_packet"]["ai_review"], "pending")
            self.assertEqual(project_manifest["review_gates"]["video_delivery_packet"]["human_review"], "pending")

    def test_video_unit_reference_binding_rewrites_only_selected_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            assets = project / "01_assets"
            generated = assets / "generated"
            runtime = project / "05_runtime"
            videos = project / "04_videos"
            unit_root = project / "02_shots" / "episode_01_units"
            generated.mkdir(parents=True)
            runtime.mkdir()
            videos.mkdir()
            (unit_root / "G01").mkdir(parents=True)
            (unit_root / "G02").mkdir(parents=True)

            character_path = generated / "CHAR-LU-BASE_candidate_001.png"
            scene_path = generated / "SCENE-ENTRY-MASTER_candidate_001.png"
            character_path.write_bytes(b"character-image")
            scene_path.write_bytes(b"scene-image")
            library = {
                "project_name": "demo",
                "characters": [{
                    "asset_id": "char-lu-base",
                    "name": "陆鸣｜身份版",
                    "output_path": "01_assets/generated/CHAR-LU-BASE_candidate_001.png",
                    "status": "approved",
                }],
                "locations": [{
                    "asset_id": "scene-entry-master",
                    "name": "旧小区入口｜场景母图",
                    "output_path": "01_assets/generated/SCENE-ENTRY-MASTER_candidate_001.png",
                    "status": "approved",
                }],
                "props": [],
                "color_palettes": [],
                "composition_keyframes": [],
            }
            (assets / "asset_library_manifest.json").write_text(json.dumps(library, ensure_ascii=False), encoding="utf-8")
            (assets / "render_manifest.json").write_text(json.dumps({"waves": []}), encoding="utf-8")
            (runtime / "project_manifest.json").write_text('{"review_gates": {}}', encoding="utf-8")
            prompt_template = (
                "【AI导演分析｜导演讲戏】\n原讲戏\n\n"
                "[Seedance 2.0 视频生成指令]\n\n"
                "参考素材与主体定义\n旧的待绑定说明。\n\n"
                "镜头1：保留原始镜头动作。\n\n全局收束\n保持干净。\n"
            )
            g01_prompt = unit_root / "G01" / "video_prompt_seedance.txt"
            g02_prompt = unit_root / "G02" / "video_prompt_seedance.txt"
            g01_prompt.write_text(prompt_template, encoding="utf-8")
            g02_prompt.write_text(prompt_template.replace("原始镜头", "第二单元镜头"), encoding="utf-8")
            video_manifest = {
                "version": "2.0",
                "items": [
                    {
                        "unit_id": "G01",
                        "prompt_source": "02_shots/episode_01_units/G01/video_prompt_seedance.txt",
                        "image_refs": [
                            "01_assets/generated/CHAR-LU-BASE_candidate_001.png",
                            "01_assets/generated/SCENE-ENTRY-MASTER_candidate_001.png",
                        ],
                    },
                    {
                        "unit_id": "G02",
                        "prompt_source": "02_shots/episode_01_units/G02/video_prompt_seedance.txt",
                        "image_refs": [],
                    },
                ],
            }
            (videos / "video_manifest.json").write_text(json.dumps(video_manifest), encoding="utf-8")
            selected_keys = [
                "char-lu-base:1:CHAR-LU-BASE_candidate_001",
                "scene-entry-master:1:SCENE-ENTRY-MASTER_candidate_001",
            ]

            with patch("workflow_mvp.server.resolve_work_project", return_value=project):
                snapshot = project_snapshot("demo")
                self.assertEqual(snapshot["video_manifest"]["items"][0]["reference_asset_keys"], selected_keys)
                result = stage_prompt_references("demo", selected_keys, "G01")

            compiled = g01_prompt.read_text(encoding="utf-8")
            self.assertIn("@图片1（CHAR-LU-BASE_candidate_001）定义“陆鸣”", compiled)
            self.assertIn("@图片2（SCENE-ENTRY-MASTER_candidate_001）定义“旧小区入口”", compiled)
            self.assertIn("镜头1：保留原始镜头动作。", compiled)
            self.assertNotIn("旧的待绑定说明", compiled)
            self.assertIn("第二单元镜头动作", g02_prompt.read_text(encoding="utf-8"))
            self.assertTrue((project / result["prompt_version_archive"]).is_file())
            saved = json.loads((videos / "video_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["items"][0]["reference_upload_status"], "staged_in_workbench")
            self.assertEqual(saved["items"][0]["reference_asset_keys"], selected_keys)
            self.assertNotIn("reference_upload_status", saved["items"][1])

    def test_verified_four_view_staging_writes_single_character_guard(self) -> None:
        from workflow_mvp.server import compile_staged_reference_block

        block, uploaded, bindings = compile_staged_reference_block([{
            "id": "char-lu-look01:2:CHAR-LU-LOOK01_candidate_002",
            "asset_id": "char-lu-look01",
            "name": "陆鸣｜夜班外卖员装造四视图",
            "reference_name": "CHAR-LU-LOOK01_candidate_002",
            "type": "character",
            "variant": "装造四视图",
            "path": "01_assets/generated/CHAR-LU-LOOK01_candidate_002.png",
            "reference_profile": "FIELD_VERIFIED_FOUR_VIEW",
        }])
        self.assertIn("参考@图片1（CHAR-LU-LOOK01_candidate_002）中的“陆鸣”同一角色设计", block)
        self.assertIn("不生成四视图、拼贴或重复人物", block)
        self.assertEqual(bindings[0]["definition_mode"], "field_verified_four_view")
        self.assertEqual(uploaded[0]["upload_ref"], "@图片1")

    def test_ai_image_review_rejection_creates_single_rework_task(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            assets = project / "01_assets"
            runtime = project / "05_runtime"
            assets.mkdir()
            runtime.mkdir()
            image_path = assets / "props" / "prop-001.png"
            image_path.parent.mkdir()
            image_path.write_bytes(b"\x89PNG\r\n\x1a\nfixture")
            library = {
                "project_name": "demo",
                "characters": [], "locations": [], "color_palettes": [], "composition_keyframes": [],
                "props": [{"asset_id": "prop-001", "name": "信封", "output_path": "01_assets/props/prop-001.png", "status": "needs_review"}],
            }
            render = {"waves": [{"items": [{"asset_id": "prop-001", "output_path": "01_assets/props/prop-001.png", "status": "needs_review"}]}]}
            (assets / "asset_library_manifest.json").write_text(json.dumps(library), encoding="utf-8")
            (assets / "render_manifest.json").write_text(json.dumps(render), encoding="utf-8")
            (runtime / "project_manifest.json").write_text('{"review_gates": {}, "review_history": []}', encoding="utf-8")
            review_response = {
                "decision": "rejected",
                "summary": "信封材质与湿润状态不符合要求。",
                "passed_checks": ["主体清晰"],
                "blocking_issues": ["信封没有湿痕"],
                "rework_direction": "保留旧信封结构，增加雨水浸湿痕迹。",
            }
            with patch("workflow_mvp.server.resolve_work_project", return_value=project), patch("workflow_mvp.server.subprocess.run") as run, patch("workflow_mvp.server.schedule_rework_generation"):
                def write_response(cmd, **kwargs):
                    output_path = Path(cmd[cmd.index("--output-last-message") + 1])
                    output_path.write_text(json.dumps(review_response), encoding="utf-8")
                    return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()

                run.side_effect = write_response
                result = ai_review_asset_media("demo", "prop-001:1:prop-001")
            self.assertEqual(result["review"]["decision"], "rejected")
            self.assertEqual(result["rework"]["status"], "ai_rework_ready")
            saved = json.loads((assets / "render_manifest.json").read_text(encoding="utf-8"))
            review = saved["waves"][0]["items"][0]["review"]
            self.assertEqual(review["ai"]["status"], "rejected")
            queue = json.loads((runtime / "asset_rework_queue.json").read_text(encoding="utf-8"))
            self.assertEqual(len(queue["items"]), 1)

    def test_human_approval_overrides_ai_rework_task(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            assets = project / "01_assets"
            runtime = project / "05_runtime"
            assets.mkdir()
            runtime.mkdir()
            library = {
                "project_name": "demo", "characters": [], "props": [], "color_palettes": [], "composition_keyframes": [],
                "locations": [{
                    "asset_id": "scene-001", "name": "测试场景",
                    "output_paths": ["01_assets/locations/scene-001_master.png"],
                    "output_statuses": {"01_assets/locations/scene-001_master.png": "needs_regeneration"},
                    "status": "needs_regeneration",
                }],
            }
            render = {"waves": [{"items": [{
                "asset_id": "scene-001", "output_path": "01_assets/locations/scene-001_master.png",
                "status": "needs_regeneration",
                "review": {
                    "ai": {"status": "rejected", "note": "场景角度错误", "reviewed_at": ""},
                    "human": {"status": "pending", "note": "", "reviewed_at": ""},
                },
            }]}]}
            (assets / "asset_library_manifest.json").write_text(json.dumps(library), encoding="utf-8")
            (assets / "render_manifest.json").write_text(json.dumps(render), encoding="utf-8")
            (runtime / "project_manifest.json").write_text('{"review_gates": {}, "review_history": []}', encoding="utf-8")
            (runtime / "asset_rework_queue.json").write_text(json.dumps({"version": "1.0", "items": [{
                "task_id": "rework-1", "asset_key": "scene-001:1:scene-001_master", "asset_id": "scene-001",
                "status": "ai_rework_ready", "candidate_path": "01_assets/candidates/scene-001/attempt-01.png",
            }]}), encoding="utf-8")
            with patch("workflow_mvp.server.resolve_work_project", return_value=project):
                result = review_asset_media("demo", "scene-001:1:scene-001_master", "approved", "")
            self.assertEqual(result["decision"], "approved")
            self.assertEqual(result["human_override"]["status"], "human_override_approved")
            saved = json.loads((assets / "render_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["waves"][0]["items"][0]["status"], "approved")
            queue = json.loads((runtime / "asset_rework_queue.json").read_text(encoding="utf-8"))
            self.assertEqual(queue["items"][0]["status"], "human_override_approved")

    def test_human_can_adopt_candidate_after_ai_review_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            assets = project / "01_assets"
            runtime = project / "05_runtime"
            formal_path = assets / "composition_keyframes" / "comp-001.png"
            candidate_path = assets / "candidates" / "comp-001" / "attempt-01.png"
            formal_path.parent.mkdir(parents=True)
            candidate_path.parent.mkdir(parents=True)
            runtime.mkdir()
            formal_path.write_bytes(b"old-formal-image")
            candidate_path.write_bytes(b"human-approved-candidate")
            library = {
                "project_name": "demo", "characters": [], "locations": [], "props": [], "color_palettes": [],
                "composition_keyframes": [{
                    "asset_id": "comp-001", "name": "双人空间主锚",
                    "output_path": "01_assets/composition_keyframes/comp-001.png", "status": "needs_regeneration",
                }],
            }
            render = {"waves": [{"items": [{
                "asset_id": "comp-001", "output_path": "01_assets/composition_keyframes/comp-001.png",
                "status": "needs_regeneration",
                "review": {
                    "ai": {"status": "unavailable", "note": "审核超时", "reviewed_at": ""},
                    "human": {"status": "pending", "note": "", "reviewed_at": ""},
                },
            }]}]}
            (assets / "asset_library_manifest.json").write_text(json.dumps(library), encoding="utf-8")
            (assets / "render_manifest.json").write_text(json.dumps(render), encoding="utf-8")
            (runtime / "project_manifest.json").write_text('{"review_gates": {}, "review_history": []}', encoding="utf-8")
            (runtime / "asset_rework_queue.json").write_text(json.dumps({"version": "1.0", "items": [{
                "task_id": "rework-1", "asset_key": "comp-001:1:comp-001", "asset_id": "comp-001",
                "status": "ai_review_failed", "candidate_path": "01_assets/candidates/comp-001/attempt-01.png",
                "attempt_index": 1, "attempt_budget": 3,
            }]}), encoding="utf-8")
            with patch("workflow_mvp.server.resolve_work_project", return_value=project):
                result = review_asset_media("demo", "comp-001:1:comp-001", "approved", "空间关系已人工确认")
            self.assertTrue(result["human_override"])
            self.assertEqual(formal_path.read_bytes(), b"human-approved-candidate")
            saved = json.loads((assets / "render_manifest.json").read_text(encoding="utf-8"))
            review = saved["waves"][0]["items"][0]["review"]
            self.assertEqual(saved["waves"][0]["items"][0]["status"], "approved")
            self.assertEqual(review["ai"]["status"], "unavailable")
            self.assertEqual(review["human"]["status"], "approved")
            queue = json.loads((runtime / "asset_rework_queue.json").read_text(encoding="utf-8"))
            self.assertEqual(queue["items"][0]["status"], "human_override_approved")

    def test_storyboard_edit_updates_execution_plan_and_invalidates_downstream(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir).resolve()
            runtime = project / "05_runtime"
            runtime.mkdir(parents=True)
            plan = [{
                "shot_number": 1,
                "action": "原动作",
                "camera": "原机位",
                "performance": "原表演",
                "opening_state": "原开场",
                "end_state": "原终态",
                "sound_layers": {"dialogue": [{"text": "原台词", "speaker": "甲"}]},
            }]
            (runtime / "prompt_spec.json").write_text(json.dumps({"shot_plan": plan}), encoding="utf-8")
            (runtime / "project_manifest.json").write_text('{"review_gates": {}, "review_history": []}', encoding="utf-8")
            with patch("workflow_mvp.server.resolve_work_project", return_value=project):
                result = update_storyboard("demo", {
                    "expected_shot_plan": plan,
                    "shot_plan": [{
                        "shot_number": 1,
                        "action": "新动作",
                        "camera": "新机位",
                        "performance": "新表演",
                        "dialogue": "新台词",
                        "shot_purpose": "锁定新信息",
                        "generation_constraints": "不增人、不穿模",
                        "storyboard_notes": "保留轴线",
                    }],
                })
            self.assertEqual(result["shot_plan"][0]["action"], "新动作")
            self.assertEqual(result["shot_plan"][0]["sound_layers"]["dialogue"][0]["text"], "新台词")
            self.assertEqual(result["shot_plan"][0]["shot_purpose"], "锁定新信息")
            self.assertEqual(result["shot_plan"][0]["generation_constraints"], "不增人、不穿模")
            self.assertEqual(result["invalidated_gates"], ["shot_keyframe_packet", "video_delivery_packet"])


if __name__ == "__main__":
    unittest.main()
