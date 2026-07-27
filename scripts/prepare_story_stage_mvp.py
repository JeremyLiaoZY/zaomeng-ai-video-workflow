#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def extract_value_block(text: str, label: str) -> str:
    match = re.search(rf"(?ms)^{re.escape(label)}:\s*(.*?)(?=^\w[\w ]*:|\Z)", text)
    return match.group(1).strip() if match else ""


def extract_title(script_text: str) -> str:
    match = re.search(r"(?m)^Title:\s*(.+)$", script_text)
    return match.group(1).strip() if match else ""


def extract_logline(script_text: str) -> str:
    return extract_value_block(script_text, "Logline")


def extract_dialogue_speakers(script_text: str) -> list[str]:
    ignored = {"内景", "外景", "特写", "字幕", "旁白", "画面"}
    speakers = []
    for name in re.findall(r"【([^】]+)】", script_text):
        cleaned = name.strip()
        if cleaned in ignored or "｜" in cleaned:
            continue
        speakers.append(cleaned)
    return speakers


def infer_protagonist(script_text: str) -> str:
    speakers = extract_dialogue_speakers(script_text)
    if not speakers:
        return "待从剧本主叙事中确认主角"
    counts = Counter(speakers)
    return counts.most_common(1)[0][0]


def infer_pressure(logline: str, beat_text: str) -> str:
    segments = re.findall(r"(?m)^- Narrative goal:\s*(.+)$", beat_text)
    if segments:
        return segments[0].strip()
    if logline:
        return logline
    return "当前外部压力尚未从剧情摘要中自动提纯，需要在导演讲戏时再细化。"


def infer_turn(beat_text: str) -> str:
    turns = re.findall(r"(?m)^- Emotional turn:\s*(.+)$", beat_text)
    if len(turns) >= 2:
        return turns[1].strip()
    if turns:
        return turns[-1].strip()
    return "当前转折尚未从 beat 中自动提纯，需要在正式拆解时再确认。"


def infer_end_hook(script_text: str, beat_text: str) -> str:
    ends = re.findall(r"(?m)^- End:\s*(.+)$", beat_text)
    if ends:
        return ends[-1].strip()
    stripped_lines = [line.strip() for line in script_text.splitlines() if line.strip()]
    return stripped_lines[-1] if stripped_lines else "当前结尾钩子尚未自动提纯。"


def count_segments(beat_text: str) -> int:
    return len(re.findall(r"(?m)^## Segment", beat_text))


def build_story_packet(script_text: str, beat_text: str, config_text: str, breakdown_text: str, scene_cards_text: str) -> str:
    title = extract_title(script_text)
    logline = extract_logline(script_text)
    protagonist = infer_protagonist(script_text)
    pressure = infer_pressure(logline, beat_text)
    turn = infer_turn(beat_text)
    hook = infer_end_hook(script_text, beat_text)
    segments = count_segments(beat_text)
    scene_count = len(re.findall(r"【[^｜]+｜([^】]+)】", script_text))
    speaker_count = len(set(extract_dialogue_speakers(script_text)))

    lines = [
        "# Story Packet",
        "",
        "## Source",
        "",
        f"- title: {title or '未从剧本标题行提取到标题'}",
        "- source_script: 00_script/script.md",
        f"- beat_breakdown: {'00_script/beat_breakdown.md' if beat_text else '[missing]'}",
        f"- project_configuration_draft: {'00_script/project_configuration_draft.md' if config_text else '[missing]'}",
        f"- script_breakdown: {'00_script/script_breakdown.md' if breakdown_text else '[missing]'}",
        f"- scene_cards: {'00_script/scene_cards.md' if scene_cards_text else '[missing]'}",
        "",
        "## Core premise",
        "",
        f"- premise: {logline or '当前故事 premise 需要从剧本正文中继续确认。'}",
        f"- protagonist: {protagonist}",
        f"- pressure: {pressure}",
        f"- irreversible_turn: {turn}",
        f"- end_hook: {hook}",
        "",
        "## Locked rules",
        "",
        "- preserve_dialogue: true",
        "- forbidden_drift: 不要私自改用户给定设定、主角关系、权力逻辑和原对白。",
        "- world_rules: 保持当前剧本已显露的世界观与人物位阶逻辑，不额外升级角色智力或更换题材底色。",
        f"- episode_goal: 先把本集拆成可继续进入资产层和镜头层的生产骨架，共识别 {segments or 1} 个主要 narrative units。",
        "",
        "## Breakdown Snapshot",
        "",
        f"- segment_count: {segments or 1}",
        f"- scene_count_hint: {scene_count or 1}",
        f"- speaker_count: {speaker_count or 1}",
        f"- director_talk_ready: {'yes' if config_text or breakdown_text else 'pending'}",
        "",
        "## Notes",
        "",
        "- 本 story_packet 由现有 script / beat / config 草案自动汇总生成，后续如用户修正导演视野或结构判断，应以新版本覆盖本文件。",
        "",
    ]
    return "\n".join(lines) + "\n"


def ensure_scene_cards(project_dir: Path, script_text: str, beat_text: str) -> Path:
    scene_cards_path = project_dir / "00_script" / "scene_cards.md"
    if scene_cards_path.exists():
        existing = scene_cards_path.read_text(encoding="utf-8").strip()
        if existing and not any(marker in existing for marker in ("- objective:\n", "- obstacle:\n", "- turn:\n", "- new_information:\n")):
            return scene_cards_path

    segment_blocks = re.findall(
        r"(?ms)^## Segment\s*(\d+)\s*\n(.*?)(?=^## Segment|\Z)",
        beat_text,
    )
    lines = ["# Scene Cards", ""]
    if segment_blocks:
        for seg_id, body in segment_blocks:
            start = re.search(r"(?m)^- Start:\s*(.+)$", body)
            end = re.search(r"(?m)^- End:\s*(.+)$", body)
            goal = re.search(r"(?m)^- Narrative goal:\s*(.+)$", body)
            turn = re.search(r"(?m)^- Emotional turn:\s*(.+)$", body)
            lines.extend(
                [
                    f"## Scene {int(seg_id):03d}",
                    "",
                    f"- objective: {(goal.group(1).strip() if goal else '沿用当前 segment 的主要叙事目标。')}",
                    f"- obstacle: {(start.group(1).strip() if start else '当前场景阻碍需要从剧本中继续细化。')}",
                    f"- turn: {(turn.group(1).strip() if turn else '当前情绪转折待在正式分镜时再补。')}",
                    f"- new_information: {(end.group(1).strip() if end else '当前场景的新信息待从剧本正文继续提纯。')}",
                    f"- emotional_shift: {(turn.group(1).strip() if turn else '待确认')}",
                    f"- hook: {(end.group(1).strip() if end else '待确认')}",
                    "",
                ]
            )
    else:
        lines.extend(
            [
                "## Scene 001",
                "",
                "- objective: 由当前 script 和 beat 自动生成的 scene card 还没有足够结构化信息，请在正式 script-breakdown 时补齐。",
                "- obstacle: 待确认",
                "- turn: 待确认",
                "- new_information: 待确认",
                "- emotional_shift: 待确认",
                "- hook: 待确认",
                "",
            ]
        )
    scene_cards_path.write_text("\n".join(lines), encoding="utf-8")
    return scene_cards_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare a minimal story packet from current script files.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    script_path = project_dir / "00_script" / "script.md"
    beat_path = project_dir / "00_script" / "beat_breakdown.md"
    config_path = project_dir / "00_script" / "project_configuration_draft.md"
    breakdown_path = project_dir / "00_script" / "script_breakdown.md"
    story_packet_path = project_dir / "00_script" / "story_packet.md"
    scene_cards_path = project_dir / "00_script" / "scene_cards.md"
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"

    if not script_path.exists():
        raise SystemExit(f"Missing script file: {script_path}")

    script_text = read_text(script_path)
    beat_text = read_text(beat_path) if beat_path.exists() else ""
    config_text = read_text(config_path) if config_path.exists() else ""
    breakdown_text = read_text(breakdown_path) if breakdown_path.exists() else ""
    scene_cards_path = ensure_scene_cards(project_dir, script_text, beat_text)
    scene_cards_text = read_text(scene_cards_path) if scene_cards_path.exists() else ""

    story_packet_path.write_text(
        build_story_packet(script_text, beat_text, config_text, breakdown_text, scene_cards_text),
        encoding="utf-8",
    )

    manifest = read_json(manifest_path)
    manifest["current_stage"] = "story_packet_ready"
    manifest["status"] = "planning"
    write_json(manifest_path, manifest)

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Story Packet Prepared\n\n"
            f"- story_packet: {story_packet_path}\n"
            f"- scene_cards: {scene_cards_path}\n"
            f"- script_source: {script_path}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "project_dir": str(project_dir),
                "story_packet_path": str(story_packet_path),
                "scene_cards_path": str(scene_cards_path),
                "current_stage": "story_packet_ready",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
