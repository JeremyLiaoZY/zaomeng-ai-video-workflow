#!/usr/bin/env python3
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS_INDEX = ROOT / ".agents" / "skills" / "README.md"
AGENT = ROOT / "Agent.md"
AGENTS = ROOT / "AGENTS.md"
SCENE_SKILL = ROOT / ".agents" / "skills" / "scene-design" / "SKILL.md"
SCENE_TEMPLATE = ROOT / "templates" / "asset_library" / "location_master_scene.template.md"


class FullDomainSelectiveRoutingTests(unittest.TestCase):
    def test_all_intelligence_skills_are_registered_in_the_shared_route(self) -> None:
        text = "\n".join(
            path.read_text(encoding="utf-8") for path in (SKILLS_INDEX, AGENT, AGENTS)
        )
        for skill in (
            "universal-intake",
            "story-development",
            "campaign-creative",
            "commerce-ugc",
            "short-video-director",
            "animation-direction",
            "editorial-doctor",
        ):
            self.assertIn(skill, text)

    def test_scene_master_is_story_serving_and_not_replaceable_by_blocking(self) -> None:
        text = SCENE_SKILL.read_text(encoding="utf-8")
        for marker in (
            "story-serving",
            "entry_path",
            "exit_or_retreat_path",
            "primary_action_zone",
            "reveal_direction",
            "state_change_areas",
            "blocking board with people cannot replace the unobstructed master",
        ):
            self.assertIn(marker, text)

    def test_scene_master_contract_blocks_full_frame_dirty_styling(self) -> None:
        text = SCENE_SKILL.read_text(encoding="utf-8") + SCENE_TEMPLATE.read_text(
            encoding="utf-8"
        )
        self.assertIn("optically clean", text)
        self.assertIn("不得用全图脏灰/脏黄/灰绿滤镜代替类型氛围", text)
        self.assertIn("人物退出 / 撤离路径", text)
        self.assertIn("信息揭示方向", text)


if __name__ == "__main__":
    unittest.main()
