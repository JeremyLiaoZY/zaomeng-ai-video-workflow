from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE = ROOT / "prompts" / "knowledge_v18.13"
K02 = KNOWLEDGE / "K02_PROJECT_BIBLE_状态依赖_实验日志_v18.13.txt"
K08 = KNOWLEDGE / "K08_叙事剪辑_SOUND_BIBLE_音乐_v18.13.txt"
K14 = KNOWLEDGE / "K14_失败图谱_回归测试_黄金模板_v18.13.txt"


class StoryAudioKnowledgeAbsorptionTests(unittest.TestCase):
    def test_story_hierarchy_has_one_reusable_knowledge_owner(self) -> None:
        text = K02.read_text(encoding="utf-8")
        self.assertIn("SERIES_BIBLE", text)
        self.assertIn("MASTER_SERIES_OUTLINE", text)
        self.assertIn("EPISODE_OUTLINE", text)
        self.assertIn("LITERARY_SCRIPT", text)
        self.assertIn("stale_requires_review", text)
        self.assertIn("文学剧本不得先于对应集大纲获批", text)

    def test_audio_cue_sheet_has_music_rights_and_evidence_boundaries(self) -> None:
        text = K08.read_text(encoding="utf-8")
        self.assertIn("AUDIO_CUE_SHEET", text)
        self.assertIn("先从文学剧本、集大纲、导演讲戏和已批准 SHOT_IR 读取", text)
        self.assertIn("先写叙事功能和进入/退出点", text)
        self.assertIn("accepted 的真实音频必须 rights=cleared", text)
        self.assertIn("not_measured", text)

    def test_regression_ids_exist_once(self) -> None:
        text = K14.read_text(encoding="utf-8")
        ids = re.findall(r"^(STORYH\d{2}|AUDIOPOST\d{2})｜", text, flags=re.MULTILINE)
        self.assertEqual(len(ids), 10)
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
