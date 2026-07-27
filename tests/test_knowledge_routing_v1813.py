#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
K07 = ROOT / "prompts" / "knowledge_v18.13" / "K07_导演摄影_LOOK_BIBLE_260识别索引_v18.13.txt"
REGISTER = ROOT / "docs" / "KNOWLEDGE_ROUTING_REGISTER_v18.13.json"
STYLE_TEMPLATE = ROOT / "templates" / "project_bible" / "style_look_sound_bible.template.json"
CONFIG_TEMPLATE = ROOT / "templates" / "story_engine" / "project_configuration_draft.template.md"


class KnowledgeRoutingV1813Tests(unittest.TestCase):
    def test_register_covers_every_current_knowledge_owner(self) -> None:
        data = json.loads(REGISTER.read_text(encoding="utf-8"))
        self.assertEqual(data["knowledge_version"], "v18.13")
        self.assertEqual({item["id"] for item in data["entries"]}, {f"K{i:02d}" for i in range(1, 15)})
        for item in data["entries"]:
            self.assertTrue(item["producer_skills"], item)
            self.assertTrue(item["artifacts"], item)
            self.assertTrue(item["consumers"], item)
            self.assertTrue(item["verification"], item)

    def test_style_contract_is_a_project_bible_not_a_prompt_name_list(self) -> None:
        data = json.loads(STYLE_TEMPLATE.read_text(encoding="utf-8"))
        self.assertEqual(data["owner_file"], "K02_PROJECT_BIBLE_状态依赖_实验日志_v18.13.txt")
        self.assertTrue(data["style_route"]["user_specified_priority"])
        self.assertIn("Final model prompts use translated", data["style_route"]["reference_boundary"])
        for key in ("look_bible", "sound_bible", "variation_policy", "approval"):
            self.assertIn(key, data)

    def test_first_core_style_cards_and_route_contract_exist(self) -> None:
        text = K07.read_text(encoding="utf-8")
        self.assertIn("核心导演语言卡｜第一批可直接转译卡", text)
        self.assertEqual(set(re.findall(r"^S(0[1-9])｜", text, flags=re.MULTILINE)), {f"0{i}" for i in range(1, 10)})
        self.assertIn("STYLE_ROUTING_DECISION｜项目级风格路由", text)
        self.assertIn("姓名只作为内部研究锚", text)
        self.assertIn("AESTHETIC_DIRECTION_COMPILER", text)
        self.assertIn("三、260位姓名识别索引", text)
        self.assertIn("style_route_mode", CONFIG_TEMPLATE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
