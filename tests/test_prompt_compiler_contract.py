#!/usr/bin/env python3
from __future__ import annotations

import unittest
import json
import tempfile
from pathlib import Path

from scripts.compile_shot_artifacts_mvp import (
    build_kling_prompt,
    build_seedance_compile_metadata,
    build_seedance_prompt,
    load_audio_layers,
    merge_shot_ir,
)
from scripts.run_packet_review_mvp import has_required_anchor
from scripts.prompt_lint_mvp import scan as prompt_lint_scan
from scripts.voice_chain_check import validate_project as validate_voice_chain
from scripts.ability_chain_check import validate_project as validate_ability_chain
from scripts.reference_analysis_chain_check import validate_project as validate_reference_analysis_chain
from scripts.compliance_profile_check import validate_project as validate_compliance_profile
from scripts.camera_chain_check import validate_project as validate_camera_chain


class PromptCompilerContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.brief = {
            "duration": "5秒", "scene": "scene_001", "time_of_day": "深夜",
            "narrative_function": "人物拿起信封", "emotion_function": "克制的惊讶",
            "pov": "女主视角", "shot_size": "中近景", "composition": "人物在画面左侧",
            "camera_movement": "缓慢前推", "lighting": "窗外冷雨光压住室内暖灯", "sound": "雨声与纸张摩擦声",
            "previous_handoff": "", "first_frame_goal": "信封留在桌面", "last_frame_goal": "手指停在封口", "next_handoff": "",
        }
        self.context = {
            "sequence_relation": "standalone", "narrative_job": "人物拿起信封", "felt_intent": "克制的惊讶",
            "first_frame_goal": "信封留在桌面", "last_frame_goal": "手指停在封口", "handoff_note": "留下呼吸停顿",
            "opening_state_source": "planned_start_state", "completed_exclusions": [], "future_exclusions": [],
            "output_mode": "GENERAL", "shot_skeleton_source": "EXISTING_STORYBOARD",
        }

    def test_seedance_uses_upload_refs_not_internal_asset_ids(self) -> None:
        prompt = build_seedance_prompt(
            self.brief,
            {
                "character_assets": ["char_001"], "location_assets": ["scene_001"], "prop_assets": ["prop_001"],
                "uploaded_references": [
                    {"upload_ref": "@图片1", "kind": "image", "confirmed_uploaded": True},
                    {"upload_ref": "@图片2", "kind": "image", "confirmed_uploaded": True},
                    {"upload_ref": "@图片3", "kind": "image", "confirmed_uploaded": True},
                ],
                "reference_bindings": [
                    {"asset_id": "char_001", "upload_ref": "@图片1", "display_name": "林岚_基础身份板", "authority": "女主脸、年龄感和基础发型"},
                    {"asset_id": "scene_001", "upload_ref": "@图片2", "display_name": "旧城咖啡馆_场景母图", "authority": "咖啡馆空间和门窗关系"},
                    {"asset_id": "prop_001", "upload_ref": "@图片3", "display_name": "湿信封_潮湿状态", "authority": "信封的材质、比例和湿润状态"},
                ],
            },
            {}, None, self.context, [], [], [], [],
            {"char_001": "林岚", "scene_001": "旧城咖啡馆", "prop_001": "湿信封"},
        )
        headings = ["[Seedance 2.0 视频生成指令]", "参考素材与主体定义", "镜头1：", "全局收束"]
        self.assertEqual([prompt.index(heading) for heading in headings], sorted(prompt.index(heading) for heading in headings))
        self.assertIn("【AI导演分析｜导演讲戏】", prompt)
        self.assertIn("建议时长：5秒", prompt)
        self.assertIn("将@图片1（林岚_基础身份板）中的女主脸、年龄感和基础发型定义为林岚", prompt)
        self.assertIn("将@图片3（湿信封_潮湿状态）中的信封的材质、比例和湿润状态定义为湿信封", prompt)
        self.assertIn("镜头1：", prompt)
        timeline = prompt.split("镜头1：", 1)[1]
        self.assertNotRegex(timeline, r"@(图片|视频|音频)\d+")
        self.assertIn("场景为旧城咖啡馆", timeline)
        self.assertIn("人物为林岚", prompt)
        self.assertNotIn("人物为林岚_基础身份板", prompt)
        self.assertNotIn("生成任务与参考绑定", prompt)
        self.assertNotIn("\n精准主体\n", prompt)
        self.assertNotIn("@char_001", prompt)
        self.assertNotIn("@scene_001", prompt)
        self.assertNotIn("@prop_001", prompt)
        self.assertNotIn("scene_001", prompt)
        self.assertTrue(has_required_anchor("video_delivery_packet", "04_exports/full_prompt_pack.md", prompt))

    def test_staged_workbench_references_compile_to_named_upload_slots(self) -> None:
        prompt = build_seedance_prompt(
            self.brief,
            {
                "character_assets": ["char_001"], "location_assets": [], "prop_assets": [],
                "uploaded_references": [{"upload_ref": "@图片1", "kind": "image", "staged_for_upload": True}],
                "reference_bindings": [{
                    "asset_id": "char_001", "upload_ref": "@图片1", "asset_path": "01_assets/characters/林岚_当前妆造四视图.png",
                    "authority": "该人物当前妆造、服装与发型", "definition_mode": "define_subject",
                }],
            },
            {}, None, self.context, [], [], [], [], {"char_001": "林岚"},
        )
        body = prompt.split("[Seedance 2.0 视频生成指令]", 1)[1]
        self.assertIn("@图片1（林岚_当前妆造四视图）", body)
        self.assertNotRegex(body.split("镜头1：", 1)[1], r"@图片\d+")
        self.assertNotIn("生成一段 Seedance 2.0 视频", body)

    def test_field_verified_four_view_compiles_as_one_character_design(self) -> None:
        prompt = build_seedance_prompt(
            self.brief,
            {
                "character_assets": ["char_001"], "location_assets": [], "prop_assets": [],
                "uploaded_references": [{"upload_ref": "@图片1", "kind": "image", "staged_for_upload": True}],
                "reference_bindings": [{
                    "asset_id": "char_001", "upload_ref": "@图片1",
                    "asset_path": "01_assets/characters/陆鸣_当前妆造四视图.png",
                    "authority": "角色身份、五官特征、发型、服装配色与身体比例",
                    "definition_mode": "field_verified_four_view",
                }],
            },
            {}, None, self.context, [], [], [], [], {"char_001": "陆鸣"},
        )
        body = prompt.split("[Seedance 2.0 视频生成指令]", 1)[1]
        self.assertIn("参考@图片1（陆鸣_当前妆造四视图）中的陆鸣同一角色设计", body)
        self.assertIn("只提取单一角色设计，不生成四视图、拼贴或重复人物", body)

    def test_general_and_human_fine_keep_the_same_shot_skeleton(self) -> None:
        args = (
            self.brief,
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": []},
            {}, None,
        )
        general = build_seedance_prompt(*args, {**self.context, "output_mode": "GENERAL"}, [], [], [], [], {})
        human = build_seedance_prompt(*args, {**self.context, "output_mode": "HUMAN_FINE"}, [], [], [], [], {})
        self.assertEqual(general.count("镜头1："), human.count("镜头1："))
        self.assertNotIn("镜头2：", general)
        self.assertNotIn("镜头2：", human)
        self.assertIn("主要反应", general)
        self.assertIn("第一反应", human)

    def test_seedance_body_does_not_leak_cross_segment_management_language(self) -> None:
        prompt = build_seedance_prompt(
            {**self.brief, "previous_handoff": "人物右手仍握着湿信封"},
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": []},
            {}, None, {**self.context, "output_mode": "GENERAL"}, [], [], [], [], {},
        )
        body = prompt.split("[Seedance 2.0 视频生成指令]", 1)[1]
        for marker in ("承接上一条", "保持上一条尾帧", "延续上一镜", "上一条结尾"):
            self.assertNotIn(marker, body)

    def test_intentional_next_shot_explains_readback_but_does_not_replay_tail(self) -> None:
        previous = {"visual_tail": {"last_frame_summary": "右手正把杯子举向嘴边"}}
        context = {
            **self.context,
            "sequence_relation": "intentional_next_shot",
            "transition_strategy": "elliptical_cut",
            "opening_state_source": "director_inferred_start",
            "first_frame_goal": "侧面近景中杯沿已经贴到嘴唇，吞咽刚开始",
            "completed_exclusions": ["举起杯子"],
        }
        prompt = build_seedance_prompt(
            self.brief,
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": []},
            {}, previous, context, [], [], [], [], {},
        )
        talk, body = prompt.split("[Seedance 2.0 视频生成指令]", 1)
        self.assertIn("真实尾态只作连续性证据", talk)
        self.assertIn("杯沿已经贴到嘴唇", body)
        self.assertNotIn("右手正把杯子举向嘴边", body)
        for marker in ("sequence_relation", "transition_strategy", "observed_end_state", "上一条"):
            self.assertNotIn(marker, body)

    def test_final_prompt_translates_internal_camera_and_state_labels(self) -> None:
        prompt = build_seedance_prompt(
            self.brief,
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": []},
            {}, None,
            {
                **self.context,
                "output_mode": "HUMAN_FINE",
                "ir_art_direction": "林岚保持干燥LOOK01；顾远保持WET状态。",
                "ir_constraints": ["林岚正脸朝CAM-A或椅背贴墙", "不得增加第二只杯子"],
                "shot_plan": [{
                    "shot_number": 1,
                    "camera": "CAM-A 背影反拍修订位，24mm全景建立镜头，固定机位",
                    "action": "林岚低声说出锁定台词",
                    "performance": "她认出信封后先停住呼吸，再抬眼确认顾远。",
                }],
            },
            [], [], [], [], {},
        )
        body = prompt.split("[Seedance 2.0 视频生成指令]", 1)[1]
        for internal_term in ("CAM-A", "LOOK01", "WET状态", "锁定台词", "表演按触发"):
            self.assertNotIn(internal_term, body)
        self.assertIn("24mm全景建立镜头", body)
        self.assertIn("低声开口说话", body)
        self.assertIn("淋湿状态", body)

    def test_only_human_approved_style_contract_reaches_compiled_prompt(self) -> None:
        style_bible = {
            "id": "STYLE_LOOK_SOUND_BIBLE_v001",
            "version": "v001",
            "status": "approved",
            "style_route": {
                "internal_reference_anchor": "某位导演姓名只供内部研究",
                "primary_director_language": "以克制停顿和有限主观信息制造关系张力",
                "supporting_narrative_method": "把关键信息留在角色看见后的短暂空白里",
                "local_camera_technique": "沿人物可达路径做缓慢观察与必要构图让位",
            },
            "look_bible": {
                "visual_baseline": "低饱和暖暗对比，保留空间深度和人物皮肤层次",
                "palette_logic": "深木色与冷雨窗光形成有限冷暖关系",
                "material_texture_logic": "湿木桌面、纸张与羊毛衣料保留真实触感",
                "lighting_language": "窗外冷雨光压住局部暖灯，不制造无来源轮廓光",
                "camera_language": "观察性中近景优先，揭示时才改变视点",
                "editing_language": "反应完成后再切镜，避免无动机碎切",
                "performance_language": "情绪从视线、呼吸和手指变化中泄露",
                "frame_format_adaptation": "9:16中保留人物与门窗纵深",
            },
            "sound_bible": {
                "sound_language": "雨声与室内安静共同维持压迫感",
                "music_strategy": "音乐只在信息落点后低频进入",
                "dialogue_strategy": "短句、留白、句尾收短",
                "ambience_strategy": "环境声持续但不过度铺满",
                "foley_strategy": "纸张和脚步只在接触点出现",
                "silence_and_transition_strategy": "关键反应前保留短暂静默",
            },
            "variation_policy": {"forbidden_drift": ["廉价霓虹滤镜", "无动机甩镜"]},
            "approval": {"ai_review": "approved", "human_review": "approved"},
        }
        prompt = build_seedance_prompt(
            self.brief,
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": []},
            {}, None, self.context, [], [], [], [], {}, style_bible,
        )
        self.assertIn("以克制停顿和有限主观信息制造关系张力", prompt)
        self.assertIn("沿人物可达路径做缓慢观察与必要构图让位", prompt)
        self.assertIn("雨声与室内安静共同维持压迫感", prompt)
        self.assertIn("避免出现以下项目禁用漂移：廉价霓虹滤镜、无动机甩镜", prompt)
        self.assertNotIn("某位导演姓名只供内部研究", prompt)
        metadata = build_seedance_compile_metadata({}, self.context, [], style_bible)
        self.assertTrue(metadata["style_contract"]["applied"])
        self.assertNotIn("internal_reference_anchor", metadata["style_contract"])

        draft_prompt = build_seedance_prompt(
            self.brief,
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": []},
            {}, None, self.context, [], [], [], [], {}, {**style_bible, "status": "draft"},
        )
        self.assertNotIn("以克制停顿和有限主观信息制造关系张力", draft_prompt)

    def test_approved_shot_ir_is_compiled_but_draft_ir_is_not(self) -> None:
        shot_ir = {
            "status": "approved",
            "director": {"narrative_job": "林岚拆开湿信封", "felt_intent": "确认后压住不安", "suggested_duration": "6秒", "shot_skeleton_source": "APPROVED_SHOT_IR"},
            "performance": {"output_mode": "HUMAN_FINE", "trigger": "看见熟悉落款", "first_reaction": "呼吸短暂停住", "masking_or_tactic": "立刻压平表情"},
            "blocking": {"visible_opening_state": "林岚坐在窗边桌内侧，湿信封位于右手前方", "screen_relationship": "林岚在左前景，信封在桌面中部", "contact_geometry": "右手只捏住封口边缘，不遮挡落款", "end_state": "手指停在信封开口处"},
            "camera": {"camera_decision": "COMPOSITE", "camera_role": "陪伴林岚确认信息的观察者", "physical_rig": "桌边稳定器短路径移动", "primary_move": "沿桌边极缓慢靠近", "complexity_budget": "人物坐姿与手部操作同时进行，禁止额外环绕"},
            "sound": {"summary": "雨声压住室内安静", "layers": {"dialogue": [], "voiceover": [], "foley": ["纸张轻擦桌面"], "atmos": ["窗外连续雨声"], "music": [], "vfx": [], "subtitles": []}},
            "action_and_vfx": {"physics_chain": "纸张沿桌面移动后才被手指捏起"},
            "art_direction": {"lighting_state": "冷雨窗光压住桌面局部暖灯", "material_response": "湿纸纤维边缘发暗，桌面反光克制"},
            "constraints": {"generation_constraints": ["不得把信封变成第二份文件"], "forbidden_drift": ["无动机甩镜"]},
        }
        blank_brief = {**self.brief, "duration": "", "narrative_function": "", "emotion_function": "", "lighting": "", "sound": ""}
        blank_context = {**self.context, "narrative_job": "", "felt_intent": "", "first_frame_goal": "", "last_frame_goal": "", "output_mode": "AUTO", "shot_skeleton_source": ""}
        merged_brief, merged_context = merge_shot_ir(blank_brief, blank_context, shot_ir)
        self.assertEqual(merged_brief["narrative_function"], "林岚拆开湿信封")
        self.assertEqual(merged_context["output_mode"], "HUMAN_FINE")
        prompt = build_seedance_prompt(
            merged_brief,
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": []},
            {}, None, merged_context, [], [], [], [], {},
        )
        self.assertIn("呼吸短暂停住", prompt)
        self.assertIn("湿纸纤维边缘发暗", prompt)
        self.assertIn("不得把信封变成第二份文件", prompt)
        self.assertIn("无动机甩镜", prompt)

        unchanged_brief, unchanged_context = merge_shot_ir(blank_brief, blank_context, {**shot_ir, "status": "draft"})
        self.assertEqual(unchanged_brief["narrative_function"], "")
        self.assertEqual(unchanged_context["output_mode"], "AUTO")

    def test_kling_modes_keep_mode_specific_contracts(self) -> None:
        expectations = {
            "first_last_frame_transition": "首尾帧只允许可达",
            "motion_control": "动作参考只负责身体重心",
            "camera_control": "运镜参考只负责摄影机路径",
            "motion_brush": "只让已点名的局部区域",
            "continuation": "从当前视频的真实尾态继续",
        }
        for mode, expected in expectations.items():
            with self.subTest(mode=mode):
                prompt = build_kling_prompt(self.brief, {**self.context, "generation_mode": mode}, {})
                self.assertIn("[Kling 视频生成指令]", prompt)
                self.assertIn(expected, prompt)

    def test_unregistered_or_wrong_type_upload_reference_is_rejected(self) -> None:
        inputs = {
            "character_assets": ["char_001"],
            "uploaded_references": [{"upload_ref": "@视频1", "kind": "video", "confirmed_uploaded": True}],
            "reference_bindings": [{"asset_id": "char_001", "upload_ref": "@图片9", "authority": "脸部"}],
        }
        with self.assertRaisesRegex(ValueError, "unregistered upload_ref"):
            build_seedance_prompt(self.brief, inputs, {}, None, self.context, [], [], [], [], {"char_001": "林岚"})

        with self.assertRaisesRegex(ValueError, "kind mismatch"):
            build_seedance_prompt(
                self.brief,
                {"uploaded_references": [{"upload_ref": "@视频1", "kind": "image", "confirmed_uploaded": True}]},
                {}, None, self.context, [], [], [], [], {},
            )
        with self.assertRaisesRegex(ValueError, "not confirmed_uploaded"):
            build_seedance_prompt(
                self.brief,
                {"uploaded_references": [{"upload_ref": "@图片1", "kind": "image"}]},
                {}, None, self.context, [], [], [], [], {},
            )

    def test_multishot_and_typed_sound_compile_with_official_symbols(self) -> None:
        context = {
            **self.context,
            "shot_plan": [
                {
                    "shot_number": 1,
                    "camera": "固定中景",
                    "action": "林岚发现信封",
                    "sound_layers": {"atmos": ["窗外连续雨声"], "foley": ["纸张轻响"]},
                },
                {
                    "shot_number": 2,
                    "camera": "近景缓慢推近",
                    "action": "林岚打开信封",
                    "sound_layers": {
                        "dialogue": [{"speaker": "林岚", "text": "终于来了。", "delivery": "低声克制", "mouth_visibility": "visible"}],
                        "music": ["低频弦乐在台词后进入"],
                    },
                },
                {"shot_number": 3, "camera": "固定手部特写", "action": "手指停在落款处"},
            ],
            "sound_layers": {},
        }
        prompt = build_seedance_prompt(
            self.brief,
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": [], "uploaded_references": []},
            {}, None, context, [], [], [], [], {},
        )
        self.assertIn("镜头1：", prompt)
        self.assertIn("镜头2：", prompt)
        self.assertIn("镜头3：", prompt)
        self.assertIn("<窗外连续雨声>", prompt)
        self.assertIn("<纸张轻响>", prompt)
        self.assertIn("说{终于来了。}", prompt)
        self.assertIn("（低频弦乐在台词后进入）", prompt)

    def test_composite_camera_path_is_compiled_as_timed_natural_language(self) -> None:
        context = {
            **self.context,
            "shot_plan": [{
                "shot_number": 1,
                "shot_purpose": "发现门外来人并建立咖啡馆路径",
                "opening_state": "林岚背对摄影机坐在窗边桌内侧",
                "action": "顾远从左后方玻璃门进入，沿通道走向桌边",
                "start_scale": "林岚背影中全景",
                "start_angle": "右后方斜侧视角",
                "camera_height": "略高于坐姿眼线",
                "lens_feel": "24mm广角空间透视",
                "camera_role": "陪伴林岚观察来客的目击者",
                "physical_rig": "窗边稳定器短路径移动",
                "path_beats": ["林岚椅背外侧", "中央通道", "顾远停到桌外侧的位置"],
                "camera_start": "靠近右侧雨窗",
                "primary_move": "沿林岚背影外侧短距离后退跟随，保留门、通道和桌位",
                "auxiliary_moves": ["顾远进入完整身位后极轻抬升", "在他停到桌外侧时小幅向左校正构图"],
                "speed_curve": "门铃响起后缓慢启动，人物落位时减速",
                "reveal_nodes": "顾远完整身位与中央通道同时出现",
                "focus_plan": "先保持林岚背影与门口同焦，随后落到顾远湿外套",
                "occlusion_plan": "林岚背影只占右侧前景，不遮挡顾远入口路径",
                "foreground_layers": "右侧椅背为近前景，顾远为中景，玻璃门和雨巷为远景",
                "parallax_source": "椅背、桌沿与中央通道",
                "motion_energy": "门铃响起后从静止转为克制跟随，不使用全屏模糊",
                "camera_end": "停在两人隔桌的可读双人构图",
                "end_composition": "林岚位于右侧前景，顾远位于左后方，通道完整可见",
                "sound_perspective": "门铃先于顾远完整入画，摄影机后退时雨声空间感逐步打开",
                "end_state": "顾远站在桌外侧左方，林岚仍坐在桌内侧",
            }],
            "sound_layers": {},
        }
        prompt = build_seedance_prompt(
            self.brief,
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": [], "uploaded_references": []},
            {}, None, context, [], [], [], [], {},
        )
        self.assertIn("主路径沿林岚背影外侧短距离后退跟随", prompt)
        self.assertIn("摄影机以陪伴林岚观察来客的目击者的观察立场进入", prompt)
        self.assertIn("镜头承载为窗边稳定器短路径移动", prompt)
        self.assertIn("利用椅背、桌沿与中央通道形成可读视差", prompt)
        self.assertIn("随后顾远进入完整身位后极轻抬升，再在他停到桌外侧时小幅向左校正构图", prompt)
        self.assertIn("在顾远完整身位与中央通道同时出现时完成信息揭示", prompt)
        self.assertIn("声音透视门铃先于顾远完整入画", prompt)
        self.assertIn("最后停在两人隔桌的可读双人构图", prompt)
        self.assertNotIn("primary_move", prompt)
        self.assertNotIn("auxiliary_moves", prompt)

    def test_structured_camera_plan_in_shot_brief_reaches_single_shot_prompt(self) -> None:
        brief = {
            **self.brief,
            "camera_decision": "COMPOSITE",
            "camera_reason": "让观众先与人物一起穿过狭窄通道，再看见尽头的危险",
            "camera_role": "陪伴主角进入危险区的同行者",
            "physical_rig": "贴近人物背后的稳定器短路径移动",
            "camera_start": "人物背后中全景",
            "path_beats": ["门框前景", "狭窄通道", "尽头的火光"],
            "primary_move": "沿人物背后向前跟随，保持通道中心线可读",
            "auxiliary_moves": ["火光出现时小幅向左让出人物视线", "危险完整出现后减速回锁人物与出口"],
            "speed_curve": "推门后缓慢启动，接近火光时略加速，危险完整出现后立刻减速",
            "foreground_layers": "门框为近前景，人物为中景，火光与出口为远景",
            "parallax_source": "门框、墙面与通道收窄关系",
            "end_composition": "人物位于画面下方，危险出口占据上方纵深",
            "sound_perspective": "脚步和呼吸先贴近，火焰低频随距离缩短逐渐压过环境声",
        }
        prompt = build_seedance_prompt(
            brief,
            {"character_assets": [], "location_assets": [], "prop_assets": [], "reference_bindings": [], "uploaded_references": []},
            {}, None, self.context, [], [], [], [], {},
        )
        self.assertIn("摄影机以陪伴主角进入危险区的同行者的观察立场进入", prompt)
        self.assertIn("路径先后经过门框前景，再经过狭窄通道，再经过尽头的火光", prompt)
        self.assertIn("主路径沿人物背后向前跟随", prompt)
        self.assertIn("利用门框、墙面与通道收窄关系形成可读视差", prompt)
        self.assertIn("最后人物位于画面下方，危险出口占据上方纵深", prompt)
        self.assertNotIn("camera_decision", prompt)
        self.assertNotIn("camera_reason", prompt)

    def test_seedance_task_modes_use_distinct_official_routes(self) -> None:
        uploaded = [
            {"upload_ref": "@视频1", "kind": "video", "confirmed_uploaded": True},
            {"upload_ref": "@视频2", "kind": "video", "confirmed_uploaded": True},
            {"upload_ref": "@音频1", "kind": "audio", "confirmed_uploaded": True},
            {"upload_ref": "@图片1", "kind": "image", "confirmed_uploaded": True},
        ]
        cases = [
            ({"generation_mode": "video_edit", "target_video_ref": "@视频1"}, "严格编辑@视频1"),
            ({"generation_mode": "extend_forward", "target_video_ref": "@视频1"}, "向后延长@视频1"),
            ({"generation_mode": "extend_backward", "target_video_ref": "@视频1"}, "向前延长@视频1"),
            ({"generation_mode": "action_reference", "reference_refs": ["@视频2"]}, "参考@视频2中的动作路径"),
            ({"generation_mode": "camera_reference", "reference_refs": ["@视频2"]}, "参考@视频2中的构图"),
            ({"generation_mode": "audio_reference", "reference_refs": ["@音频1"], "reference_dimension_map": {"@音频1": ["voice_timbre"]}}, "参考@音频1中的音色"),
            ({"generation_mode": "combination", "target_video_ref": "@视频1", "reference_refs": ["@图片1"]}, "严格编辑@视频1"),
        ]
        for mode_fields, expected in cases:
            with self.subTest(mode=mode_fields["generation_mode"]):
                prompt = build_seedance_prompt(
                    self.brief,
                    {"uploaded_references": uploaded, "reference_bindings": []},
                    {}, None, {**self.context, **mode_fields}, [], [], [], [], {},
                )
                body = prompt.split("[Seedance 2.0 视频生成指令]", 1)[1]
                self.assertIn(expected, body)

    def test_typed_audio_manifest_routes_only_matching_shot(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            (project / "03_audio").mkdir()
            manifest = {
                "version": "2.0",
                "items": [
                    {"audio_id": "audio-001", "layer": "dialogue", "content": "别动。", "speaker": "林岚", "delivery": "低声短促", "mouth_visibility": "visible", "used_in": ["shot_001"], "status": "planned"},
                    {"audio_id": "audio-002", "layer": "foley", "content": "信封纸张轻响", "used_in": ["shot_001"], "status": "planned"},
                    {"audio_id": "audio-003", "layer": "music", "content": "低频弦乐渐弱", "used_in": ["shot_002"], "status": "planned"},
                ],
            }
            (project / "03_audio" / "audio_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            layers = load_audio_layers(project, "shot_001")
            self.assertEqual(layers["dialogue"][0]["text"], "别动。")
            self.assertEqual(layers["foley"], ["信封纸张轻响"])
            self.assertEqual(layers["music"], [])

    def test_voice_bible_hydrates_delivery_without_leaking_internal_voice_id(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            (project / "03_audio").mkdir()
            (project / "03_audio" / "voice_bible.json").write_text(json.dumps({
                "voices": [{
                    "voice_id": "voice-linlan-001",
                    "voice_profile": {
                        "vocal_texture": "低厚温润",
                        "pace": "语速偏慢",
                        "breath": "气息克制",
                        "ending_behavior": "句尾短促收住",
                    },
                    "status": "approved",
                    "approval": {"ai_review": "approved", "human_review": "approved"},
                }],
            }, ensure_ascii=False), encoding="utf-8")
            (project / "03_audio" / "audio_manifest.json").write_text(json.dumps({
                "items": [{
                    "audio_id": "audio-001", "layer": "dialogue", "content": "别动。", "speaker": "林岚",
                    "voice_id": "voice-linlan-001", "mouth_visibility": "visible", "used_in": ["shot_001"],
                }],
            }, ensure_ascii=False), encoding="utf-8")
            layers = load_audio_layers(project, "shot_001")
            line = layers["dialogue"][0]
            self.assertEqual(line["voice_id"], "voice-linlan-001")
            self.assertIn("低厚温润", line["delivery"])
            self.assertIn("句尾短促收住", line["delivery"])

    def test_voice_chain_requires_approved_bible_and_shot_ir_binding(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            audio_dir = project / "03_audio"
            shot_dir = project / "02_shots" / "shot_001"
            audio_dir.mkdir(parents=True)
            shot_dir.mkdir(parents=True)
            (audio_dir / "voice_bible.json").write_text(json.dumps({
                "voices": [{
                    "voice_id": "voice-linlan-001",
                    "status": "approved",
                    "approval": {"ai_review": "approved", "human_review": "approved"},
                }],
            }, ensure_ascii=False), encoding="utf-8")
            (audio_dir / "audio_manifest.json").write_text(json.dumps({
                "items": [{
                    "audio_id": "audio-001", "layer": "dialogue", "content": "别动。", "speaker": "林岚",
                    "voice_id": "voice-linlan-001", "used_in": ["shot_001"],
                }],
            }, ensure_ascii=False), encoding="utf-8")
            (shot_dir / "shot_ir.json").write_text(json.dumps({
                "status": "approved",
                "sound": {"layers": {"dialogue": [{"text": "别动。", "speaker": "林岚", "audio_id": "audio-001"}]}, "voice_bindings": [{"audio_id": "audio-001", "layer": "dialogue", "voice_id": "voice-linlan-001"}]},
            }, ensure_ascii=False), encoding="utf-8")
            errors, warnings = validate_voice_chain(project)
            self.assertEqual(errors, [])
            self.assertEqual(warnings, [])

            (shot_dir / "shot_ir.json").write_text(json.dumps({
                "status": "approved", "sound": {"layers": {"dialogue": [{"text": "别动。", "speaker": "林岚"}]}, "voice_bindings": []},
            }, ensure_ascii=False), encoding="utf-8")
            errors, _ = validate_voice_chain(project)
            self.assertTrue(any("missing voice_id" in error for error in errors))

    def test_legacy_voice_lock_is_a_nonblocking_migration_warning(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            (project / "03_audio").mkdir()
            (project / "03_audio" / "audio_manifest.json").write_text(json.dumps({
                "items": [{"audio_id": "audio-001", "layer": "dialogue", "content": "别动。", "voice_lock": "voice-old-001"}],
            }, ensure_ascii=False), encoding="utf-8")
            errors, warnings = validate_voice_chain(project)
            self.assertEqual(errors, [])
            self.assertTrue(any("legacy voice_lock" in warning for warning in warnings))

    def test_ability_chain_requires_registered_unlocked_and_budgeted_shot_usage(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            skill_dir = project / "01_assets" / "skills"
            shot_dir = project / "02_shots" / "shot_001"
            skill_dir.mkdir(parents=True)
            shot_dir.mkdir(parents=True)
            (skill_dir / "ability_registry.json").write_text(json.dumps({
                "abilities": [{
                    "ability_id": "ability-water-whip-001", "status": "CURRENT",
                    "approval": {"ai_review": "approved", "human_review": "approved"},
                }],
            }, ensure_ascii=False), encoding="utf-8")
            (skill_dir / "episode_loadout.json").write_text(json.dumps({
                "episodes": [{"episode_id": "ep01", "unlocked_abilities": ["ability-water-whip-001"], "disabled_abilities": []}],
            }, ensure_ascii=False), encoding="utf-8")
            (skill_dir / "scene_ability_budget.json").write_text(json.dumps({
                "scenes": [{"scene_id": "scene-001", "allowed_abilities": ["ability-water-whip-001"], "forbidden_abilities": [], "max_distinct_abilities": 1, "max_uses_per_ability": {"ability-water-whip-001": 1}}],
            }, ensure_ascii=False), encoding="utf-8")
            (shot_dir / "shot_ir.json").write_text(json.dumps({
                "status": "approved",
                "action_and_vfx": {
                    "episode_id": "ep01", "scene_id": "scene-001",
                    "ability_loadout": [{"ability_id": "ability-water-whip-001", "use_count": 1}],
                    "combat_state": {"current_energy": "70%", "cooldowns": {}, "last_skill": ""},
                },
            }, ensure_ascii=False), encoding="utf-8")
            errors, warnings = validate_ability_chain(project)
            self.assertEqual(errors, [])
            self.assertEqual(warnings, [])

            (shot_dir / "shot_ir.json").write_text(json.dumps({
                "status": "approved",
                "action_and_vfx": {"episode_id": "ep01", "scene_id": "scene-001", "ability_loadout": ["ability-unregistered"], "combat_state": {}},
            }, ensure_ascii=False), encoding="utf-8")
            errors, _ = validate_ability_chain(project)
            self.assertTrue(any("unregistered ability_id" in error for error in errors))

    def test_reference_analysis_requires_human_approval_before_style_or_shot_transfer(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            registry_dir = project / "01_assets" / "references"
            script_dir = project / "00_script"
            shot_dir = project / "02_shots" / "shot_001"
            registry_dir.mkdir(parents=True)
            script_dir.mkdir()
            shot_dir.mkdir(parents=True)
            (registry_dir / "reference_analysis_registry.json").write_text(json.dumps({
                "analyses": [{
                    "reference_analysis_id": "refcam-001", "status": "approved",
                    "transferable_dimensions": ["camera_path", "speed_curve"],
                    "approval": {"ai_review": "approved", "human_review": "approved"},
                }],
            }, ensure_ascii=False), encoding="utf-8")
            (script_dir / "style_look_sound_bible.json").write_text(json.dumps({"approved_reference_analysis_ids": ["refcam-001"]}, ensure_ascii=False), encoding="utf-8")
            (shot_dir / "shot_ir.json").write_text(json.dumps({"camera": {"reference_analysis_ids": ["refcam-001"]}}, ensure_ascii=False), encoding="utf-8")
            errors, warnings = validate_reference_analysis_chain(project)
            self.assertEqual(errors, [])
            self.assertEqual(warnings, [])

            (shot_dir / "shot_ir.json").write_text(json.dumps({"camera": {"reference_analysis_ids": ["refcam-unknown"]}}, ensure_ascii=False), encoding="utf-8")
            errors, _ = validate_reference_analysis_chain(project)
            self.assertTrue(any("unknown reference_analysis_id" in error for error in errors))

    def test_commercial_profile_requires_independent_human_review(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            script_dir = project / "00_script"
            script_dir.mkdir()
            profile = {
                "content_mode": "product_claim",
                "requires_independent_compliance_review": True,
                "commercial_claims": ["视觉概念演示，不作为真实功效证明"],
                "reference_rights_status": "cleared",
                "likeness_or_voice_rights_status": "cleared",
                "status": "approved",
                "approval": {"ai_review": "approved", "human_review": "approved"},
            }
            (script_dir / "compliance_profile.json").write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")
            errors, warnings = validate_compliance_profile(project)
            self.assertEqual(errors, [])
            self.assertEqual(warnings, [])
            profile["approval"]["human_review"] = "pending"
            (script_dir / "compliance_profile.json").write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")
            errors, _ = validate_compliance_profile(project)
            self.assertTrue(any("independently human-approved" in error for error in errors))

    def test_camera_chain_requires_executable_composite_and_staged_long_take(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            shot_dir = project / "02_shots" / "shot_001"
            shot_dir.mkdir(parents=True)
            composite = {
                "status": "approved",
                "camera": {
                    "camera_decision": "COMPOSITE",
                    "camera_reason": "跟随人物穿过走廊，再揭示尽头威胁",
                    "camera_role": "陪伴进入危险区的同行者",
                    "physical_rig": "人物背后稳定器短路径移动",
                    "camera_start": "门框后的背面中全景",
                    "path_beats": ["门框前景", "狭窄通道", "尽头火光"],
                    "primary_move": "沿人物背后向前跟随",
                    "auxiliary_moves": ["火光出现时小幅侧移让出视线"],
                    "speed_curve": "推门后缓慢启动，揭示后减速",
                    "camera_end": "停在危险出口前",
                    "end_composition": "人物居下方，出口占上方纵深",
                    "complexity_budget": "人物步行和一次空间揭示，禁止额外环绕",
                },
            }
            (shot_dir / "shot_ir.json").write_text(json.dumps(composite, ensure_ascii=False), encoding="utf-8")
            errors, warnings = validate_camera_chain(project)
            self.assertEqual(errors, [])
            self.assertEqual(warnings, [])

            composite["camera"].pop("physical_rig")
            (shot_dir / "shot_ir.json").write_text(json.dumps(composite, ensure_ascii=False), encoding="utf-8")
            errors, _ = validate_camera_chain(project)
            self.assertTrue(any("physical_rig" in error for error in errors))

            staged = {
                "status": "approved",
                "director": {"editing_strategy": "一镜到底分阶段，危险揭示后回锁结果", "information_order": ["路线", "威胁", "结果"]},
                "camera": {**composite["camera"], "physical_rig": "稳定器可达长路径", "camera_decision": "LONG_TAKE_STAGED"},
                "action_and_vfx": {"action_stages": ["进入通道", "看见火光", "停在出口"]},
            }
            (shot_dir / "shot_ir.json").write_text(json.dumps(staged, ensure_ascii=False), encoding="utf-8")
            errors, _ = validate_camera_chain(project)
            self.assertEqual(errors, [])

            staged["action_and_vfx"]["action_stages"] = ["进入通道"]
            (shot_dir / "shot_ir.json").write_text(json.dumps(staged, ensure_ascii=False), encoding="utf-8")
            errors, _ = validate_camera_chain(project)
            self.assertTrue(any("action_stages" in error for error in errors))

            combination = {
                "status": "approved",
                "director": {
                    "editing_strategy": "先建立路线，再切到人物反应，最后重建危险出口",
                    "information_order": ["路线可读", "人物意识到威胁", "出口结果"],
                },
                "camera": {
                    "camera_decision": "COMBINATION",
                    "camera_reason": "路线、反应与结果需要由不同镜头承担",
                    "end_composition": "人物与危险出口同时可读",
                },
            }
            (shot_dir / "shot_ir.json").write_text(json.dumps(combination, ensure_ascii=False), encoding="utf-8")
            errors, _ = validate_camera_chain(project)
            self.assertEqual(errors, [])

            combination["director"]["information_order"] = ["路线可读"]
            (shot_dir / "shot_ir.json").write_text(json.dumps(combination, ensure_ascii=False), encoding="utf-8")
            errors, _ = validate_camera_chain(project)
            self.assertTrue(any("information_order" in error for error in errors))

    def test_repo_prompt_lint_skips_only_pre_shot_scaffold(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "work" / "pilot"
            prompt = project / "02_shots" / "shot_001" / "video_prompt_seedance.txt"
            runtime = project / "05_runtime"
            prompt.parent.mkdir(parents=True)
            runtime.mkdir(parents=True)
            prompt.write_text("scaffold placeholder", encoding="utf-8")
            manifest = {"current_stage": "review:story_packet:pass", "review_gates": {"shot_keyframe_packet": {"ai_review": "pending", "human_review": "pending"}}}
            (runtime / "project_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            self.assertEqual(prompt_lint_scan(root), [])
            manifest["current_stage"] = "shot_keyframe_packet_ready"
            (runtime / "project_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            self.assertTrue(any("missing v18.11 fused prompt markers" in error for error in prompt_lint_scan(root)))


if __name__ == "__main__":
    unittest.main()
