from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from agent_runtime.directing_maps import (
    validate_action_board,
    validate_emotion_curve,
)


ROOT = Path(__file__).resolve().parents[1]
EMOTION_TEMPLATE = ROOT / "templates/story_engine/emotion_curve.template.json"
ACTION_TEMPLATE = ROOT / "templates/shot_package/action_board.template.json"


class DirectingMapsContractTests(unittest.TestCase):
    def load_json(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    def test_emotion_curve_template_and_two_distinct_cases_validate(self) -> None:
        dramatic = self.load_json(EMOTION_TEMPLATE)
        result = validate_emotion_curve(dramatic)
        self.assertEqual(result["beat_count"], 2)
        self.assertFalse(result["authoritative"])

        commercial = copy.deepcopy(dramatic)
        commercial["emotion_curve_id"] = "EMO_PRODUCT_REVEAL"
        commercial["scope"] = "sequence"
        commercial["source_revision"] = "campaign_route_r2"
        commercial["beats"][0]["trigger"] = "产品第一次完成可见演示结果"
        commercial["beats"][0]["audience_state_before"] = "不知道功能是否可信"
        commercial["beats"][0]["audience_state_after"] = "看见一项可核验结果"
        commercial["beats"][0]["character_states"][0]["character_id"] = "CREATOR_A"
        commercial["beats"][1]["trigger"] = "创作者把结果与商品事实并列说明"
        commercial["beats"][1]["audience_state_before"] = "理解演示结果"
        commercial["beats"][1]["audience_state_after"] = "知道下一步如何核验商品信息"
        commercial["beats"][1]["character_states"][0]["character_id"] = "CREATOR_A"
        result = validate_emotion_curve(commercial)
        self.assertEqual(result["scope"], "sequence")
        self.assertEqual(result["beat_count"], 2)

    def test_emotion_curve_requires_matching_human_approval_for_authority(self) -> None:
        payload = self.load_json(EMOTION_TEMPLATE)
        payload["status"] = "approved"
        payload["approval"] = {
            "state": "human_approved",
            "revision": 2,
            "approved_by": "user",
            "approved_at": "2026-07-27T12:00:00+08:00",
        }
        with self.assertRaisesRegex(ValueError, "revision"):
            validate_emotion_curve(payload)
        payload["approval"]["revision"] = 1
        self.assertTrue(validate_emotion_curve(payload)["authoritative"])

    def test_action_board_template_and_two_distinct_cases_validate(self) -> None:
        duel = self.load_json(ACTION_TEMPLATE)
        result = validate_action_board(duel)
        self.assertEqual(result["stage_count"], 2)
        self.assertEqual(result["action_camera_mode"], "CHOREOGRAPHY_FIRST")

        chase = copy.deepcopy(duel)
        chase["action_board_id"] = "ACT_CROWD_CHASE_R1"
        chase["scene_id"] = "SC_MARKET"
        chase["action_camera_mode"] = "HYBRID"
        chase["participants"].append({
            "id": "GROUP_CROWD",
            "role": "受惊后向两侧让开的群体",
            "opening_state": "中央市场通道两侧，保持不规则间距",
            "ability_or_prop_refs": [],
        })
        chase["stages"][0]["actor_id"] = "CHAR_A"
        chase["stages"][0]["target_id"] = "CHAR_B"
        chase["stages"][1]["actor_id"] = "GROUP_CROWD"
        chase["stages"][1]["target_id"] = ""
        chase["stages"][1]["intent"] = "为追逐路径让出可读通道"
        chase["stages"][1]["action"] = "群体从中央向摊位两侧分流"
        chase["stages"][1]["path_or_contact"] = "不穿过追逐双方，沿世界左右退到摊位边"
        chase["stages"][1]["reaction_or_counter"] = "后排先停步，前排再顺势侧让"
        chase["stages"][1]["physics_and_result"] = "通道被逐步打开而非人群瞬间消失"
        chase["stages"][1]["camera_observation"] = "高位中全景确认群体分流与追逐路径"
        chase["stages"][1]["end_state"] = "中央通道可读，人群留在两侧并保持反应"
        result = validate_action_board(chase)
        self.assertEqual(result["participant_count"], 3)
        self.assertEqual(result["action_camera_mode"], "HYBRID")

    def test_action_board_rejects_unknown_actor_and_revision_mismatch(self) -> None:
        payload = self.load_json(ACTION_TEMPLATE)
        payload["stages"][0]["actor_id"] = "CHAR_UNKNOWN"
        with self.assertRaisesRegex(ValueError, "not a participant"):
            validate_action_board(payload)

        payload = self.load_json(ACTION_TEMPLATE)
        payload["status"] = "approved"
        payload["approval"] = {
            "state": "human_approved",
            "revision": 3,
            "approved_by": "user",
            "approved_at": "2026-07-27T12:00:00+08:00",
        }
        with self.assertRaisesRegex(ValueError, "revision"):
            validate_action_board(payload)

    def test_skill_and_director_talk_handoffs_are_registered(self) -> None:
        paths = [
            ROOT / ".agents/skills/story-development/SKILL.md",
            ROOT / ".agents/skills/storyboard/SKILL.md",
            ROOT / ".agents/skills/camera/SKILL.md",
            ROOT / ".agents/skills/performance/SKILL.md",
            ROOT / ".agents/skills/motion-prompt/SKILL.md",
            ROOT / ".agents/skills/review/SKILL.md",
            ROOT / "templates/story_engine/director_talk_packet.template.md",
        ]
        combined = "\n".join(path.read_text(encoding="utf-8") for path in paths)
        for marker in (
            "emotion_curve",
            "action_board",
            "CHOREOGRAPHY_FIRST",
            "human",
        ):
            self.assertIn(marker, combined)


if __name__ == "__main__":
    unittest.main()
