import unittest

from scripts.hydrate_asset_prompts_mvp import extract_characters
from scripts.prepare_asset_packet import count_anchor_lines, ensure_explicit_skill_packet, format_file_list


class AssetHydrationTests(unittest.TestCase):
    def test_silent_declared_character_is_not_dropped(self) -> None:
        script = """Title: 雨夜旧信

Characters:

- 林岚：29岁东亚女性。
- 顾远：32岁东亚男性，保持沉默。

Full script:

【内景｜咖啡馆｜雨夜】
【林岚】你找到了。
"""
        self.assertEqual(extract_characters(script), ["林岚", "顾远"])

    def test_dialogue_character_is_appended_when_not_declared(self) -> None:
        script = """Characters:
- 林岚：主角。
Full script:
【林岚】你来了。
【顾远】我来了。
"""
        self.assertEqual(extract_characters(script), ["林岚", "顾远"])

    def test_asset_packet_anchor_count_supports_registered_headings(self) -> None:
        lines = ["### char-001 · 林岚", "- @char-002", "### scene-001 · 咖啡馆"]
        self.assertEqual(count_anchor_lines(lines, "char"), 2)
        self.assertEqual(count_anchor_lines(lines, "scene"), 1)

    def test_empty_optional_file_list_is_explicit_not_placeholder(self) -> None:
        self.assertEqual(format_file_list([]), "none_declared")

    def test_empty_skill_scaffold_becomes_explicit_no_skill_decision(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "skill_packet.md"
            path.write_text("# Skill Packet\n\n- skill_id:\n- state:\n", encoding="utf-8")
            self.assertEqual(ensure_explicit_skill_packet(path), "explicit_none")
            self.assertIn("specialized_visual_skill_required: no", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
