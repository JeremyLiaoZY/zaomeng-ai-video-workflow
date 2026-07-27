from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "story_hierarchy_mvp.py"
SPEC = importlib.util.spec_from_file_location("story_hierarchy_mvp", SCRIPT)
assert SPEC and SPEC.loader
hierarchy_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hierarchy_module)


def review(ai: str = "pending", human: str = "pending") -> dict:
    return {"ai_review": ai, "human_review": human, "review_note": ""}


def episode(number: int, previous: str = "") -> dict:
    episode_id = f"EP{number:02d}"
    return {
        "episode_id": episode_id,
        "episode_number": number,
        "episode_name": f"第{number}集",
        "previous_episode_id": previous,
        "outline_path": f"00_script/episode_{number:02d}_outline.md",
        "literary_script_path": f"00_script/episode_{number:02d}_script.md",
        "source_master_outline_revision": "r1",
        "inheritance_status": "current",
        "inheritance": {
            "world_rules": [],
            "character_state_in": [],
            "planted_clues_in": [],
            "required_main_arc_advance": "",
            "forbidden_changes": [],
        },
        "dramatic_contract": {
            "episode_goal": "",
            "conflict": "",
            "irreversible_turn": "",
            "reveal": "",
            "ending_hook": "",
        },
        "continuity_out": {
            "character_state_out": [],
            "planted_clues_out": [],
            "resolved_clues": [],
            "visual_motifs_out": [],
            "sound_motifs_out": [],
        },
        "outline_status": "draft",
        "literary_script_status": "missing",
        "outline_review": review(),
        "literary_script_review": review(),
    }


def sample_hierarchy() -> dict:
    return {
        "version": "zaomeng.story_hierarchy.v1",
        "mode": "series",
        "series": {
            "series_id": "series_test",
            "series_name": "测试系列",
            "format": "short_drama",
            "series_bible_path": "00_script/series_bible.md",
            "master_outline_path": "00_script/master_series_outline.md",
            "episode_map_path": "00_script/episode_map.md",
            "master_outline_revision": "r1",
            "status": "draft",
            "review": review(),
        },
        "current_episode_id": "EP02",
        "episodes": [episode(1), episode(2, "EP01")],
    }


class StoryHierarchyContractTests(unittest.TestCase):
    def test_validates_separate_series_and_episode_layers(self) -> None:
        checks = hierarchy_module.validate_hierarchy(sample_hierarchy(), ROOT)
        self.assertIn("series_outline_is_separate", checks)
        self.assertIn("outline_before_literary_script", checks)

    def test_rejects_broken_previous_episode_chain(self) -> None:
        value = sample_hierarchy()
        value["episodes"][1]["previous_episode_id"] = ""
        with self.assertRaisesRegex(hierarchy_module.StoryHierarchyError, "previous_episode_id"):
            hierarchy_module.validate_hierarchy(value, ROOT)

    def test_rejects_stale_approved_episode_outline(self) -> None:
        value = sample_hierarchy()
        target = value["episodes"][1]
        target["inheritance_status"] = "stale_requires_review"
        target["outline_status"] = "approved"
        target["outline_review"] = review("passed", "approved")
        with self.assertRaisesRegex(hierarchy_module.StoryHierarchyError, "stale outline"):
            hierarchy_module.validate_hierarchy(value, ROOT)

    def test_requires_outline_approval_before_script_approval(self) -> None:
        value = sample_hierarchy()
        target = value["episodes"][0]
        target["literary_script_status"] = "approved"
        target["literary_script_review"] = review("passed", "approved")
        with self.assertRaisesRegex(hierarchy_module.StoryHierarchyError, "cannot precede"):
            hierarchy_module.validate_hierarchy(value, ROOT)

    def test_check_files_uses_project_relative_paths(self) -> None:
        value = sample_hierarchy()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            script_dir = root / "00_script"
            script_dir.mkdir()
            paths = [
                value["series"]["series_bible_path"],
                value["series"]["master_outline_path"],
                value["series"]["episode_map_path"],
                value["episodes"][0]["outline_path"],
                value["episodes"][1]["outline_path"],
            ]
            for relative in paths:
                path = root / relative
                path.write_text("# test\n", encoding="utf-8")
            checks = hierarchy_module.validate_hierarchy(value, root, check_files=True)
            self.assertIn("project_relative_story_paths", checks)

    def test_schema_and_template_declare_same_version(self) -> None:
        schema = json.loads(
            (ROOT / "agent_runtime" / "schemas" / "story_hierarchy.schema.json").read_text(encoding="utf-8")
        )
        template = json.loads(
            (ROOT / "templates" / "story_engine" / "story_hierarchy.template.json").read_text(encoding="utf-8")
        )
        self.assertEqual(schema["properties"]["version"]["const"], template["version"])


if __name__ == "__main__":
    unittest.main()
