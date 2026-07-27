#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agent_runtime.scene_blocking_map import (
    load_scene_blocking_maps,
    validate_scene_blocking_map,
)
from workflow_mvp.server import REPO_ROOT, project_snapshot


TEMPLATE_PATH = REPO_ROOT / "templates" / "asset_library" / "scene_blocking_map.template.json"
SCHEMA_PATH = REPO_ROOT / "agent_runtime" / "schemas" / "scene_blocking_map.schema.json"
WORKBENCH_PATH = REPO_ROOT / "workflow_mvp" / "static" / "index.html"
SCENE_SKILL_PATH = REPO_ROOT / ".agents" / "skills" / "scene-design" / "SKILL.md"
STORYBOARD_SKILL_PATH = REPO_ROOT / ".agents" / "skills" / "storyboard" / "SKILL.md"
MOTION_SKILL_PATH = REPO_ROOT / ".agents" / "skills" / "motion-prompt" / "SKILL.md"
SHOT_IR_PATH = REPO_ROOT / "templates" / "shot_package" / "shot_ir.template.json"


class SceneBlockingMapContractTests(unittest.TestCase):
    project_key = "_scene_blocking_map_contract"

    def template(self) -> dict:
        return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))

    def tearDown(self) -> None:
        shutil.rmtree(REPO_ROOT / "work" / self.project_key, ignore_errors=True)

    def test_template_is_valid_and_schema_is_declared(self) -> None:
        payload = self.template()
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(validate_scene_blocking_map(payload), [])
        self.assertEqual(schema["properties"]["schema_version"]["const"], "1.0")
        self.assertIn("text_diagram", schema["required"])
        self.assertIn("shot_overrides", schema["required"])
        self.assertEqual(
            schema["properties"]["coordinate_system"]["properties"]["screen_side_policy"]["enum"],
            ["WORLD_ONLY", "SCREEN_MAPPING_DECLARED_PER_SHOT"],
        )

    def test_approved_status_requires_same_revision_human_approval(self) -> None:
        payload = self.template()
        payload["status"] = "approved"
        self.assertIn("APPROVAL_REVISION_MISMATCH", validate_scene_blocking_map(payload))
        payload["approval"] = {
            "human_status": "approved",
            "reviewed_revision": payload["revision"],
            "review_note": "人工确认站位、朝向、动线与关系轴。",
        }
        self.assertEqual(validate_scene_blocking_map(payload), [])

    def test_cross_references_and_bounds_are_checked(self) -> None:
        payload = self.template()
        payload["subjects"][0]["zone_id"] = "zone_missing"
        payload["paths"][0]["points"][1]["x"] = 101
        payload["no_cross_zones"] = ["zone_missing"]
        issues = validate_scene_blocking_map(payload)
        self.assertIn("SUBJECT_UNKNOWN_ZONE:subject_character_a", issues)
        self.assertIn("PATH_INVALID_POINTS:path_character_b_entry", issues)
        self.assertIn("NO_CROSS_UNKNOWN_ZONE:zone_missing", issues)

    def test_loader_is_project_scoped_and_reports_invalid_declared_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir) / "project"
            location_dir = project / "01_assets" / "locations"
            location_dir.mkdir(parents=True)
            map_path = location_dir / "loc_001_blocking_map.json"
            map_path.write_text(json.dumps(self.template(), ensure_ascii=False), encoding="utf-8")
            loaded = load_scene_blocking_maps(
                project,
                {
                    "locations": [
                        {"blocking_map_path": "01_assets/locations/loc_001_blocking_map.json"},
                        {"blocking_map_path": "../../outside.json"},
                    ]
                },
            )
            self.assertEqual(len(loaded["items"]), 1)
            self.assertTrue(loaded["items"][0]["valid"])
            self.assertEqual(
                loaded["items"][0]["source_path"],
                "01_assets/locations/loc_001_blocking_map.json",
            )
            self.assertIn("PATH_OUTSIDE_PROJECT", {item["code"] for item in loaded["errors"]})

    def test_snapshot_exposes_real_map_without_inventing_one(self) -> None:
        project = REPO_ROOT / "work" / self.project_key
        (project / "01_assets" / "locations").mkdir(parents=True)
        (project / "05_runtime").mkdir(parents=True)
        (project / "05_runtime" / "project_manifest.json").write_text(
            json.dumps({"project_name": "站位图结构测试", "current_stage": "directing_packet"}),
            encoding="utf-8",
        )
        (project / "01_assets" / "asset_library_manifest.json").write_text(
            json.dumps({
                "project_name": "站位图结构测试",
                "characters": [],
                "locations": [{
                    "asset_id": "loc_001",
                    "blocking_map_path": "01_assets/locations/loc_001_blocking_map.json",
                }],
                "props": [],
                "color_palettes": [],
                "composition_keyframes": [],
            }, ensure_ascii=False),
            encoding="utf-8",
        )
        (project / "01_assets" / "locations" / "loc_001_blocking_map.json").write_text(
            json.dumps(self.template(), ensure_ascii=False),
            encoding="utf-8",
        )
        snapshot = project_snapshot(self.project_key)
        self.assertEqual(len(snapshot["scene_blocking_maps"]["items"]), 1)
        self.assertEqual(
            snapshot["scene_blocking_maps"]["items"][0]["blocking_map_id"],
            "blocking_scene_001",
        )

        (project / "01_assets" / "locations" / "loc_001_blocking_map.json").unlink()
        snapshot_without_file = project_snapshot(self.project_key)
        self.assertEqual(snapshot_without_file["scene_blocking_maps"]["items"], [])
        self.assertEqual(
            snapshot_without_file["scene_blocking_maps"]["errors"][0]["code"],
            "FILE_NOT_FOUND",
        )

    def test_workbench_places_map_inside_director_talk_with_truthful_empty_state(self) -> None:
        page = WORKBENCH_PATH.read_text(encoding="utf-8")
        for marker in (
            "空间站位图｜俯视",
            "renderSceneBlockingMap(shot)",
            "scene_blocking_maps",
            "项目唯一候选，尚未绑定本镜头",
            "当前版本尚未取得同版本人工批准",
            "查看可复制的文字俯视图",
            "当前镜头没有登记独立验收结果",
        ):
            self.assertIn(marker, page)
        self.assertNotIn("模拟问题：信封接触关系不稳定", page)
        self.assertNotIn('shot.shot_number === 2 ? "需要返工"', page)
        director_branch = page.index('state.inspectorTab === "director"')
        map_render = page.index("renderSceneBlockingMap(shot)", director_branch)
        director_heading = page.index('readerHeading("AI导演分析｜导演讲戏"', director_branch)
        self.assertLess(map_render, director_heading)

    def test_skill_and_shot_ir_handoff_are_explicit(self) -> None:
        skill_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (SCENE_SKILL_PATH, STORYBOARD_SKILL_PATH, MOTION_SKILL_PATH)
        )
        for marker in (
            "text_diagram",
            "world direction separate from screen direction",
            "human approval of the same revision",
            "map ID, coordinates, internal subject IDs",
        ):
            self.assertIn(marker, skill_text)
        shot_ir = json.loads(SHOT_IR_PATH.read_text(encoding="utf-8"))
        self.assertIn("blocking_map_id", shot_ir["blocking"])
        self.assertIn("blocking_map_revision", shot_ir["blocking"])
        self.assertIn("scene_blocking_maps", shot_ir["dependencies"])


if __name__ == "__main__":
    unittest.main()
