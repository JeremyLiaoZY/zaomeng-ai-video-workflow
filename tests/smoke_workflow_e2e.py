#!/usr/bin/env python3
"""Minimal end-to-end regression check for the production workflow.

This intentionally uses only local scaffold data.  It proves the handoff path
without pretending that an image, voice, or video model rendered anything:

script -> story review -> assets -> asset review -> shots/keyframes -> video
packet -> AI review -> human render gate.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def run(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(args),
        cwd=REPO_ROOT,
        check=check,
        capture_output=True,
        text=True,
    )


def write(path: Path, text: str) -> None:
    path.write_text(text.strip() + "\n", encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_shot_brief(project_dir: Path, shot_id: str, content: str) -> None:
    write(project_dir / "02_shots" / shot_id / "shot_brief.md", content)


def assert_ok_review(project_dir: Path, packet: str) -> None:
    result = run("python3", "scripts/run_packet_review_mvp.py", str(project_dir))
    verdict = json.loads(result.stdout)
    assert verdict["packet_type"] == packet, verdict
    if verdict["overall"] != "pass":
        detail = read_json(project_dir / "05_runtime" / "review_verdict.json")
        raise AssertionError(detail)
    detail = read_json(project_dir / "05_runtime" / "review_verdict.json")
    assert detail["project_name"] == "rainy_cafe", detail


def main() -> None:
    if shutil.which("jq") is None:
        raise SystemExit("This smoke test requires jq because the scaffold script uses it.")

    with tempfile.TemporaryDirectory(prefix="seedance-e2e-") as temp_dir:
        project_dir = Path(temp_dir) / "rainy_cafe"
        run("bash", "scripts/scaffold_ai_video_project.sh", str(project_dir), "2")
        style_bible = read_json(project_dir / "00_script" / "style_look_sound_bible.json")
        assert style_bible["id"] == "STYLE_LOOK_SOUND_BIBLE_v001", style_bible
        manifest = read_json(project_dir / "05_runtime" / "project_manifest.json")
        assert manifest["stage_outputs"]["style_look_sound_bible"] == "00_script/style_look_sound_bible.json", manifest
        assert manifest["stage_outputs"]["master_series_outline"] == "00_script/master_series_outline.md", manifest
        assert manifest["stage_outputs"]["episode_outline"] == "00_script/episode_outline.md", manifest
        assert manifest["manifests"]["story_hierarchy"] == "05_runtime/story_hierarchy.json", manifest
        assert manifest["manifests"]["audio_cue_sheet"] == "03_audio/audio_cue_sheet.json", manifest
        hierarchy_check = run(
            "python3",
            "scripts/story_hierarchy_mvp.py",
            str(project_dir / "05_runtime" / "story_hierarchy.json"),
            "--project-root",
            str(project_dir),
            "--check-files",
        )
        assert json.loads(hierarchy_check.stdout)["status"] == "passed", hierarchy_check.stdout
        cue_sheet = read_json(project_dir / "03_audio" / "audio_cue_sheet.json")
        assert cue_sheet["project_id"] == "rainy_cafe", cue_sheet
        for shot_id in ("shot_001", "shot_002"):
            shot_ir = read_json(project_dir / "02_shots" / shot_id / "shot_ir.json")
            shot_manifest = read_json(project_dir / "02_shots" / shot_id / "shot_manifest.json")
            assert shot_ir["shot_id"] == shot_id, shot_ir
            assert shot_manifest["inputs"]["shot_ir"] == "shot_ir.json", shot_manifest

        write(
            project_dir / "00_script" / "script.md",
            """
# Script

Title: 咖啡未凉

Logline: 雨夜咖啡馆里，林岚从旧信封里认出失联多年的顾远。

Full script:
【内景｜旧城咖啡馆｜雨夜】
雨水敲在窗上。林岚坐在窗边，顾远推门进来，右手捏着湿信封。
【林岚】你终于来了。
【顾远】这封信，不该现在给你。
""",
        )
        write(
            project_dir / "00_script" / "beat_breakdown.md",
            """
# Beat Breakdown

## Segment 1

- Start: 林岚独自等在雨夜咖啡馆
- End: 顾远带着湿信封推门而入
- Narrative goal: 让观众确认两人关系未断
- Emotional turn: 等待转为压住呼吸的警惕
- Suggested shot count: 1

## Segment 2

- Start: 顾远停在门内侧，湿信封没有交出
- End: 林岚认出信封并抬眼看向顾远
- Narrative goal: 把旧信变成下一镜的冲突钩子
- Emotional turn: 克制转为无法回避的震动
- Suggested shot count: 1
""",
        )
        write(
            project_dir / "00_script" / "project_configuration_draft.md",
            """
# Project Configuration Draft
- genre: 真人都市悬疑
- director_viewpoint: 林岚限制视角
- visual_style: 冷雨夜与室内暖灯
- target_medium: Seedance 2.0
- total_duration_range: 11秒
- unit_length_rule: 既有2镜骨架不变
- aspect_ratio: 9:16
""",
        )
        write(
            project_dir / "00_script" / "script_breakdown.md",
            """
# Script Breakdown
- total_narrative_units: 2
- protagonist: 林岚
- scene: 旧城咖啡馆
- locked_dialogue: 你终于来了。 / 这封信，不该现在给你。
""",
        )
        write_shot_brief(
            project_dir,
            "shot_001",
            """
# shot_001

## 基础信息

- 镜头编号：shot_001
- 所属段落：segment_001
- 建议时长：5 秒
- 场景编号：scene-001
- 时间段：雨夜

## 叙事与情绪

- 叙事功能：让顾远带着湿信封进入林岚的等待
- 情绪功能：安静等待被门响打断
- 视角立场：林岚
- 关键信息揭示：顾远右手捏着湿信封

## 画面设计

- 景别：中景
- 构图：林岚在画面左前景，门在右后景
- 运镜：缓慢后撤
- 光线：窗外冷蓝雨光与室内暖灯并存
- 声音：雨声、门铃和湿鞋踩地声

## 演员与空间

- 角色出场：林岚、顾远
- 角色站位：林岚坐在画左窗边，顾远停在画右门内侧
- 角色朝向：林岚朝画右，顾远朝画左
- 主要动作：顾远推门后停住，林岚抬眼
- 道具状态：湿信封被顾远捏在右手

## 状态与依赖

- 角色状态变体依赖：
- 场景状态变体依赖：
- 道具状态变体依赖：
- 组合关键帧依赖：

## 首尾帧

- 首帧目标：林岚坐在窗边等人，门外雨光压进室内
- 尾帧目标：顾远站在门内侧，右手捏着湿信封，林岚抬眼看向他
- 上一镜承接：
- 下一镜交接：保持顾远捏着湿信封的右手和林岚的抬眼视线

## 提示词重点

- 首帧提示词重点：锁住林岚、门和雨夜空间
- 尾帧提示词重点：锁住湿信封和两人的对视
- Seedance 提示词重点：不要提前交信
- 可灵提示词重点：不要提前交信

## 连续性检查

- 必须保留：湿信封仍在顾远右手
- 可以变化：门从打开到半合
- 容易出错点：不要让信封跳到林岚手里
""",
        )
        write_shot_brief(
            project_dir,
            "shot_002",
            """
# shot_002

## 基础信息

- 镜头编号：shot_002
- 所属段落：segment_002
- 建议时长：6 秒
- 场景编号：scene-001
- 时间段：雨夜

## 叙事与情绪

- 叙事功能：让林岚认出湿信封并接住危机
- 情绪功能：克制转为震动
- 视角立场：林岚
- 关键信息揭示：信封来自旧日关系

## 画面设计

- 景别：中近景
- 构图：林岚在画左中景，顾远在画右后景，湿信封位于画面中部
- 运镜：轻微前推
- 光线：冷蓝雨光压着暖灯反光
- 声音：雨声不断，门铃余响渐弱

## 演员与空间

- 角色出场：林岚、顾远
- 角色站位：林岚仍坐在画左窗边，顾远仍站在画右门内侧
- 角色朝向：两人隔着湿信封对视
- 主要动作：林岚看向湿信封后抬眼，顾远不交出信
- 道具状态：湿信封仍被顾远捏在右手

## 状态与依赖

- 角色状态变体依赖：
- 场景状态变体依赖：
- 道具状态变体依赖：
- 组合关键帧依赖：

## 首尾帧

- 首帧目标：接住顾远捏着湿信封和林岚抬眼的尾态
- 尾帧目标：林岚的视线停在湿信封上，顾远仍没有把信交出
- 上一镜承接：顾远站在门内侧，右手捏着湿信封，林岚抬眼看向他
- 下一镜交接：把湿信封留在两人之间，给下一镜的递交或拒绝动作留空间

## 提示词重点

- 首帧提示词重点：保留上一镜右手湿信封和抬眼视线
- 尾帧提示词重点：不要完成递信
- Seedance 提示词重点：本镜只完成认出信封
- 可灵提示词重点：本镜只完成认出信封

## 连续性检查

- 必须保留：角色站位、雨夜光线、顾远右手湿信封
- 可以变化：林岚从看信封到抬眼
- 容易出错点：不要新增人物，不要提前递信
""",
        )

        # Story packet and its independent AI gate.
        run("python3", "scripts/run_story_stage_mvp.py", str(project_dir))
        assert_ok_review(project_dir, "story_packet")

        # The asset stage should infer and register the two characters, cafe,
        # and envelope before shots are compiled.
        run("python3", "scripts/run_asset_stage_mvp.py", str(project_dir))
        write(
            project_dir / "03_audio" / "dialogue.md",
            """
# Dialogue

- shot_001: 林岚可见口型说{你终于来了。}
- shot_002: 顾远可见口型说{这封信，不该现在给你。}
""",
        )
        write(
            project_dir / "03_audio" / "voice_direction.md",
            """
# Voice Direction

- 林岚：年轻女性中低音区，克制、语速偏慢、句尾短促收住。
- 顾远：成年男性低音区，沉默压抑、气息稳定、停顿明确。
""",
        )
        write(
            project_dir / "03_audio" / "music_plan.md",
            """
# Music Plan

- 全段不使用明显音乐；持续雨声、门铃和湿鞋声承担叙事。
- shot_001 的雨声尾巴连续进入 shot_002，不重新起音。
""",
        )
        (project_dir / "03_audio" / "audio_manifest.json").write_text(
            json.dumps(
                {
                    "version": "2.0",
                    "project_name": "rainy_cafe",
                    "reference_index_path": "01_assets/reference-index.md",
                    "items": [
                        {
                            "audio_id": "audio-001",
                            "layer": "atmos",
                            "content": "持续雨声",
                            "speaker": "",
                            "delivery": "跨镜连续",
                            "mouth_visibility": "offscreen",
                            "voice_lock": "",
                            "upload_ref": "",
                            "prompt_source": "03_audio/music_plan.md",
                            "generator": "seedance_2_0_native",
                            "duration_seconds": 11,
                            "used_in": ["shot_001", "shot_002"],
                            "output_path": "03_audio/planned/audio-001.wav",
                            "status": "planned",
                            "reason_if_blocked": "",
                        }
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        assert_ok_review(project_dir, "asset_packet")
        asset_manifest = read_json(project_dir / "01_assets" / "asset_library_manifest.json")
        assert {item["asset_id"] for item in asset_manifest["characters"]} >= {"char-001", "char-002"}
        assert asset_manifest["locations"][0]["asset_id"] == "scene-001"
        assert asset_manifest["props"][0]["name"] == "湿信封"

        # The shot stage must initialize sequence planning and compile concrete
        # asset names into the final Seedance shell.
        run("python3", "scripts/run_shot_stage_mvp.py", str(project_dir))
        assert_ok_review(project_dir, "shot_keyframe_packet")
        sequence = read_json(project_dir / "05_runtime" / "sequence_project_state.json")
        assert len(sequence["clips"]) == 2
        assert sequence["clips"][1]["planned_start_state"]

        prompt_path = project_dir / "02_shots" / "shot_002" / "video_prompt_seedance.txt"
        prompt = prompt_path.read_text(encoding="utf-8")
        headings = ["[Seedance 2.0 视频生成指令]", "参考素材与主体定义", "镜头1：", "全局收束"]
        positions = [prompt.index(heading) for heading in headings]
        assert positions == sorted(positions)
        assert "林岚" in prompt
        assert "顾远" in prompt
        assert "湿信封" in prompt
        assert "旧城咖啡馆" in prompt
        assert "@char-001" not in prompt
        assert "@char-002" not in prompt
        assert "@prop-001" not in prompt
        assert "@scene-001" not in prompt
        assert "生成任务与参考绑定" not in prompt
        assert "\n精准主体\n" not in prompt
        assert "\n动作细节\n" not in prompt
        assert "镜头1：" in prompt
        assert "。。" not in prompt

        first_frame = (project_dir / "02_shots" / "shot_002" / "first_frame_prompt.txt").read_text(encoding="utf-8")
        assert "顾远站在门内侧" in first_frame
        assert "湿信封" in first_frame

        # Video packet can pass AI review, but the render gate must still block
        # until a human explicitly approves it.
        run("python3", "scripts/run_video_stage_mvp.py", str(project_dir))
        assert_ok_review(project_dir, "video_delivery_packet")
        render_gate = run(
            "python3",
            "scripts/check_render_gate.py",
            str(project_dir),
            "--gate",
            "video_delivery_packet",
            check=False,
        )
        assert render_gate.returncode == 1, render_gate.stdout + render_gate.stderr
        gate_result = json.loads(render_gate.stdout)
        assert gate_result["human_review"] == "pending"
        assert "ai_and_human_review_not_both_approved" in gate_result["issues"]

    print("Workflow E2E smoke test passed.")


if __name__ == "__main__":
    main()
