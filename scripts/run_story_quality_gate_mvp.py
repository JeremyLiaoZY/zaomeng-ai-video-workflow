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
        if cleaned not in speakers:
            speakers.append(cleaned)
    return speakers


def infer_protagonist(script_text: str) -> str:
    speakers = extract_dialogue_speakers(script_text)
    if not speakers:
        return "待确认主角"
    counts = Counter(re.findall(r"【([^】]+)】", script_text))
    filtered = [(k, v) for k, v in counts.items() if k not in {"内景", "外景", "特写", "字幕", "旁白", "画面"} and "｜" not in k]
    filtered.sort(key=lambda item: item[1], reverse=True)
    return filtered[0][0] if filtered else speakers[0]


def parse_segments(beat_text: str) -> list[dict]:
    segments = []
    for seg_id, body in re.findall(r"(?ms)^## Segment\s*(\d+)\s*\n(.*?)(?=^## Segment|\Z)", beat_text):
        def field(label: str) -> str:
            match = re.search(rf"(?m)^- {re.escape(label)}:\s*(.+)$", body)
            return match.group(1).strip() if match else ""
        segments.append(
            {
                "scene_id": f"scene_{int(seg_id):03d}",
                "want": field("Narrative goal"),
                "obstacle": field("Start"),
                "new_information": field("End"),
                "emotional_shift": field("Emotional turn"),
                "irreversible_change": field("End"),
                "next_hook": field("End"),
            }
        )
    return segments


def build_character_action_system(characters: list[str]) -> list[dict]:
    return [
        {
            "character_id": f"char_{idx:03d}",
            "display_name": name,
            "daily_action": "按当前剧本日常动作继续细化",
            "pressure_action": "按当前剧本压力动作继续细化",
            "relationship_action": "按当前关系动作继续细化",
            "change_action": "按当前角色变化动作继续细化",
            "do_not_break": ["不要让人物突然做出完全不属于他的动作"],
        }
        for idx, name in enumerate(characters, start=1)
    ] or [
        {
            "character_id": "char_001",
            "display_name": "待确认主角",
            "daily_action": "待确认",
            "pressure_action": "待确认",
            "relationship_action": "待确认",
            "change_action": "待确认",
            "do_not_break": ["当前主角尚未从剧本中稳定提取"],
        }
    ]


def build_ad_checks(task: dict) -> dict:
    audience = task.get("creative_context", {}).get("audience", "") or "not_applicable"
    return {
        "target_audience": audience,
        "single_promise": "not_applicable",
        "proof": "not_applicable",
        "objection": "not_applicable",
        "memory_image": "not_applicable",
        "call_to_action": "not_applicable",
        "compliance_notes": [],
    }


def determine_ready(logline: str, protagonist: str, segments: list[dict], script_text: str) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if not logline:
        issues.append("missing_logline")
    if not protagonist or protagonist == "待确认主角":
        issues.append("missing_protagonist")
    if not segments:
        issues.append("missing_beat_segments")
    else:
        for seg in segments:
            if not seg["want"]:
                issues.append(f"{seg['scene_id']}:missing_want")
            if not seg["emotional_shift"]:
                issues.append(f"{seg['scene_id']}:missing_emotional_shift")
            if not seg["next_hook"]:
                issues.append(f"{seg['scene_id']}:missing_next_hook")
    if "Full script:" not in script_text:
        issues.append("missing_full_script_block")
    return (not issues, issues)


def build_markdown(result: dict) -> str:
    lines = [
        "# Story Quality Gate",
        "",
        "## Summary",
        "",
        f"- project_name: {result['project_name']}",
        f"- format: {result['format']}",
        f"- ready_for_assets: {'yes' if result['ready_for_assets'] else 'no'}",
        "",
        "## Core Checks",
        "",
        f"- dramatic_premise: {result['dramatic_premise']}",
        f"- protagonist_want: {result['protagonist_want']}",
        f"- main_obstacle: {result['main_obstacle']}",
        f"- irreversible_change: {result['irreversible_change']}",
        "",
        "## Risks",
        "",
    ]
    lines.extend([f"- {item}" for item in result.get("risks", [])] or ["- no major gate risks"])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a minimal story quality gate before asset/shot work.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    script_path = project_dir / "00_script" / "script.md"
    beat_path = project_dir / "00_script" / "beat_breakdown.md"
    task_path = project_dir / "05_runtime" / "task.json"
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    gate_json_path = project_dir / "00_script" / "story_quality_gate.json"
    gate_md_path = project_dir / "00_script" / "story_quality_gate.md"

    if not script_path.exists():
        raise SystemExit(f"Missing script file: {script_path}")

    script_text = read_text(script_path)
    beat_text = read_text(beat_path) if beat_path.exists() else ""
    task = read_json(task_path) if task_path.exists() else {}
    manifest = read_json(manifest_path)

    title = extract_title(script_text) or manifest.get("project_name", project_dir.name)
    logline = extract_logline(script_text)
    protagonist = infer_protagonist(script_text)
    segments = parse_segments(beat_text)
    ready_for_assets, risks = determine_ready(logline, protagonist, segments, script_text)

    result = {
        "project_name": title,
        "format": "short_drama",
        "dramatic_premise": logline or "待确认",
        "protagonist_want": segments[0]["want"] if segments else "待确认",
        "main_obstacle": segments[0]["obstacle"] if segments else "待确认",
        "key_choice": "",
        "cost": "",
        "irreversible_change": segments[0]["irreversible_change"] if segments else "待确认",
        "ending_echo": segments[-1]["next_hook"] if segments else "待确认",
        "character_action_system": build_character_action_system(extract_dialogue_speakers(script_text)),
        "scene_checks": segments or [
            {
                "scene_id": "scene_001",
                "want": "待确认",
                "obstacle": "待确认",
                "new_information": "待确认",
                "emotional_shift": "待确认",
                "irreversible_change": "待确认",
                "next_hook": "待确认",
            }
        ],
        "ad_checks": build_ad_checks(task),
        "risks": risks,
        "ready_for_assets": ready_for_assets,
    }

    write_json(gate_json_path, result)
    gate_md_path.write_text(build_markdown(result), encoding="utf-8")

    manifest["current_stage"] = "story_quality_gate_pass" if ready_for_assets else "story_quality_gate_fail"
    manifest["status"] = "planning" if ready_for_assets else "rework_required"
    write_json(manifest_path, manifest)

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Story Quality Gate\n\n"
            f"- ready_for_assets: {'yes' if ready_for_assets else 'no'}\n"
            f"- risks: {', '.join(risks) if risks else 'none'}\n"
        )

    print(json.dumps({"ok": True, "ready_for_assets": ready_for_assets, "risk_count": len(risks), "story_quality_gate": str(gate_json_path)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
