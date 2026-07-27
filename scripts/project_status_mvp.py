#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path

from review_gate_state import normalize_gate


SCRIPT_EXTENSIONS = {".md", ".txt", ".docx", ".doc", ".pdf"}
REQUIRED_STARTUP_FILES = [
    "Agent.md",
    "AGENTS.md",
    "memory.md",
    "init.md",
    "EVOLUTION.md",
    "docs/智能体运行协议_v0.1.md",
]

REQUIRED_OPTION_GROUPS = [
    ("skills_readme", [".agents/skills/README.md", ".claude/skills/README.md"]),
    ("runtime_status_script", ["scripts/project_status_mvp.py", ".runtime/scripts/project_status_mvp.py"]),
    ("prompt_instructions", ["prompts/Seedance_2.0_GPT_Instructions_提示词主用.txt"]),
    ("prompt_knowledge_v18_10", ["prompts/knowledge_v18.10"]),
]


def count_script_files(root: Path) -> tuple[str, int]:
    candidates = [
        root / "script",
        root / "scripts_input",
        root / "00_script",
    ]
    for directory in candidates:
        if directory.exists() and directory.is_dir():
            count = sum(1 for path in directory.iterdir() if path.is_file() and path.suffix.lower() in SCRIPT_EXTENSIONS)
            return directory.name, count
    return "", 0


def read_manifest(root: Path) -> dict | None:
    manifest_path = root / "05_runtime" / "project_manifest.json"
    if not manifest_path.exists():
        return None
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def detect_package_mode(root: Path) -> bool:
    return (root / "05_runtime" / "project_manifest.json").exists() and (
        (root / "00_script").exists() or (root / "02_shots").exists() or (root / "01_assets").exists()
    )


def is_legacy_manifest(manifest: dict | None) -> bool:
    return bool(manifest) and "review_gates" not in manifest and "script_path" in manifest and "shots" in manifest


def check_required_files(root: Path) -> tuple[list[str], list[str]]:
    present = []
    missing = []
    for rel in REQUIRED_STARTUP_FILES:
        path = root / rel
        if path.exists():
            present.append(rel)
        else:
            missing.append(rel)
    return present, missing


def check_required_groups(root: Path) -> tuple[list[str], list[str]]:
    present = []
    missing = []
    for label, candidates in REQUIRED_OPTION_GROUPS:
        if any((root / rel).exists() for rel in candidates):
            present.append(label)
        else:
            missing.append(label)
    return present, missing


def gate_label(value: str) -> str:
    mapping = {
        "pending": "未开始",
        "ready_for_review": "待送审",
        "ready_for_human_review": "待人审",
        "passed": "已通过",
        "failed": "未通过",
        "approved": "已通过",
        "backfilled": "历史记录（非当前批准）",
        "stale": "已失效，需重审",
        "blocked": "已阻塞",
        "rework_required": "打回重做",
    }
    return mapping.get(value, value or "未开始")


def packet_gate_label(value: object) -> str:
    if isinstance(value, dict):
        state = normalize_gate(value)
        return (
            f"结构={gate_label(state['validation_pass'])} / "
            f"语义AI={gate_label(state['semantic_ai_review'])} / "
            f"人审={gate_label(state['human_review'])}"
        )
    return gate_label(str(value))


def stage_rank(current_stage: str, status: str) -> int:
    if status == "ready_to_render":
        return 5
    if "video_delivery_packet" in current_stage:
        return 4
    if "shot_keyframe_packet" in current_stage or "shot_packet" in current_stage or "keyframe" in current_stage:
        return 3
    if "asset_packet" in current_stage:
        return 2
    if "story_packet" in current_stage or "script_breakdown" in current_stage:
        return 1
    return 0


def gate_display(
    gate_name: str,
    gate_value: object,
    current_stage: str,
    status: str,
    package_mode: bool,
) -> str:
    if not isinstance(gate_value, dict):
        return packet_gate_label(gate_value)
    gate_state = normalize_gate(gate_value)
    gate_rank = {
        "story_packet": 1,
        "asset_packet": 2,
        "shot_keyframe_packet": 3,
        "video_delivery_packet": 4,
    }.get(gate_name, 0)
    if (
        package_mode
        and gate_state["validation_pass"] == "pending"
        and gate_state["semantic_ai_review"] == "pending"
        and gate_state["human_review"] == "pending"
        and stage_rank(current_stage, status) > gate_rank
    ):
        return "历史状态未回填"
    return packet_gate_label(gate_value)


def build_status(root: Path) -> str:
    script_dir_name, script_count = count_script_files(root)
    manifest = read_manifest(root)
    package_mode = detect_package_mode(root)
    present_files, missing_files = ([], []) if package_mode else check_required_files(root)
    present_groups, missing_groups = ([], []) if package_mode else check_required_groups(root)

    startup_ok = not missing_files and not missing_groups

    lines = [
        "项目启动检查",
        "",
        "我是你的 AI 影视制作助手。",
        "你负责提供故事或剧本，我负责把它推进成资产、分镜、Seedance 2.0 提示词、送审和可交付项目包。",
        "",
        ("项目包模式：已识别。" if package_mode else "仓库模式：已识别。"),
        "启动自检：" + ("通过。" if startup_ok or package_mode else "未通过。"),
        ("- 已检测到关键文件：" + "、".join(present_files)) if present_files else ("- 已检测到关键文件：项目包模式下不检查仓库根文件。" if package_mode else "- 已检测到关键文件：无。"),
        ("- 缺失文件：" + "、".join(missing_files)) if missing_files else ("- 缺失文件：项目包模式下不检查仓库根文件。" if package_mode else "- 缺失文件：无。"),
        ("- 已检测到关键能力组：" + "、".join(present_groups)) if present_groups else ("- 已检测到关键能力组：项目包模式下不检查仓库能力组。" if package_mode else "- 已检测到关键能力组：无。"),
        ("- 缺失能力组：" + "、".join(missing_groups)) if missing_groups else ("- 缺失能力组：项目包模式下不检查仓库能力组。" if package_mode else "- 缺失能力组：无。"),
        "",
        "进化检查：evolution/proposals.md " + ("有待审批提案。" if (root / "evolution" / "proposals.md").exists() and "None." not in (root / "evolution" / "proposals.md").read_text(encoding="utf-8", errors="ignore") else "暂无待审批建议。"),
        "",
        "项目进度检测",
    ]

    if manifest is None:
        lines.append(f"- 剧本拆解：未开始{f'，{script_dir_name}/ 里已有 {script_count} 份脚本' if script_count else ''}")
        lines.append("- 人物/场景/道具设计：未开始")
        lines.append("- 运动提示词：未开始")
        lines.append("- 分镜：未开始")
        lines.append("- 批量生成素材（图/声）：未开始")
        lines.append("- 出视频（可选）：未开始")
        if script_count:
            lines.append("")
            lines.append("当前环节：项目配置草案")
            lines.append("下一步：先确认导演视野、视觉风格、目标媒介、时长与画幅，再正式进入 script-breakdown。")
        else:
            lines.append("")
            lines.append("当前环节：等待输入")
            lines.append("下一步：把剧本丢进来，或直接告诉我你要从点子开始还是从现成剧本开始。")
        return "\n".join(lines)

    if is_legacy_manifest(manifest):
        lines.extend(
            [
                "- 旧版项目包：已检测到 legacy manifest",
                f"- 旧阶段：{manifest.get('current_stage', 'unknown')}",
                f"- 镜头数量：{len(manifest.get('shots', []))}",
                "",
                f"当前环节：{manifest.get('current_stage', 'legacy_project_package')}",
                "下一步：先运行 scripts/migrate_legacy_project_package_mvp.py，把旧项目包升级到当前 runtime shell。",
            ]
        )
        return "\n".join(lines)

    review_gates = manifest.get("review_gates", {})
    current_stage = manifest.get("current_stage", "unknown")
    pipeline = manifest.get("pipeline", {})
    workflow_mode = pipeline.get("workflow_mode", "manual_render")
    entry_stage = pipeline.get("resolved_entry_stage") or pipeline.get("entry_stage", "auto")
    sequence_state_mode = pipeline.get("sequence_state_mode", "auto")
    sequence_state_enabled = pipeline.get("sequence_state_enabled", False)

    lines.extend(
        [
            f"- 剧本拆解：{gate_display('story_packet', review_gates.get('story_packet', 'pending'), current_stage, manifest.get('status', ''), package_mode)}",
            f"- 人物/场景/道具设计：{gate_display('asset_packet', review_gates.get('asset_packet', 'pending'), current_stage, manifest.get('status', ''), package_mode)}",
            f"- 运动提示词 / 分镜：{gate_display('shot_keyframe_packet', review_gates.get('shot_keyframe_packet', 'pending'), current_stage, manifest.get('status', ''), package_mode)}",
            f"- 出视频前终审：{gate_display('video_delivery_packet', review_gates.get('video_delivery_packet', 'pending'), current_stage, manifest.get('status', ''), package_mode)}",
            f"- 运行模式：{workflow_mode}",
            f"- 入口阶段：{entry_stage}",
            f"- Sequence State：mode={sequence_state_mode} / enabled={'yes' if sequence_state_enabled else 'no'}",
            "",
            f"当前环节：{current_stage}",
        ]
    )

    next_step = "继续当前 packet。"
    if "scriptwriting" in current_stage:
        next_step = "先把故事写成可冻结的 story_packet。"
    elif "project_configuration_draft" in current_stage:
        next_step = "先确认项目配置草案，再正式进入 script-breakdown。"
    elif "story_quality_gate_fail" in current_stage:
        next_step = "先修补剧本源头：至少补清 premise、主角、beat 与情绪转折，再重跑 story_quality_gate。"
    elif "story_quality_gate_pass" in current_stage:
        next_step = "故事质量闸门已过；下一步准备 story_packet 并送 AI 审。"
    elif "script_breakdown" in current_stage:
        next_step = "先完成 story_packet，再送 AI 审。"
    elif "story_packet_ready" in current_stage:
        next_step = "story_packet 已准备好；下一步送 AI 审。"
    elif "asset_packet_ready" in current_stage:
        next_step = "asset_packet 已准备好；下一步送 AI 审。"
    elif "shot_keyframe_packet_ready" in current_stage:
        next_step = "shot_packet 和 keyframe_packet 已准备好；下一步送 AI 审。"
    elif "video_delivery_packet_ready" in current_stage:
        next_step = "video_delivery_packet 已准备好；下一步送 AI 审。"
    elif "review:story_packet:pass" in current_stage:
        next_step = "AI 审已过，等待人审；人审通过后进入 asset_packet。"
    elif "review:asset_packet:pass" in current_stage:
        next_step = "AI 审已过，等待人审；人审通过后进入 shot_packet 和 keyframe_packet。"
    elif "review:shot_keyframe_packet:pass" in current_stage:
        next_step = "AI 审已过，等待人审；人审通过后进入 video_packet。"
    elif "review:video_delivery_packet:pass" in current_stage:
        next_step = "AI 审已过，等待人审；人审通过后可以进入手动渲染或全自动渲染。"
    elif manifest.get("status", "") == "ready_to_render":
        next_step = "已满足最终放行条件；建议先查看 final_qc_report，再进入手动渲染或全自动渲染。"
    elif "human_review:story_packet:approved" in current_stage:
        next_step = "进入 asset_packet。"
    elif "human_review:asset_packet:approved" in current_stage:
        next_step = "进入 shot_packet 和 keyframe_packet。"
    elif "human_review:shot_keyframe_packet:approved" in current_stage:
        next_step = "进入 video_packet。"
    elif "human_review:video_delivery_packet:approved" in current_stage:
        next_step = "可以进入手动渲染或全自动渲染。"
    elif "sequence_runtime:" in current_stage:
        next_step = "sequence 中段状态已推进；如需继续生成下一条 clip，先看 clip_contract / prompt_spec / take_review。"

    lines.append(f"下一步：{next_step}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a startup project status card.")
    parser.add_argument("root", nargs="?", default=".", type=Path)
    args = parser.parse_args()
    print(build_status(args.root.resolve()))


if __name__ == "__main__":
    main()
