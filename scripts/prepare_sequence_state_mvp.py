#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def extract_line_value(text: str, keys: list[str]) -> str:
    for key in keys:
        for separator in ("：", ":"):
            match = re.search(rf"(?m)^- {re.escape(key)}{separator}[ \t]*(.*)$", text)
            if match:
                return match.group(1).strip()
    return ""


def split_list_value(value: str) -> list[str]:
    if not value.strip():
        return []
    parts = re.split(r"[\n,，;；|]+", value)
    return [part.strip() for part in parts if part.strip()]


def parse_duration_seconds(value: object) -> int | None:
    if isinstance(value, (int, float)) and value > 0:
        return int(value)
    match = re.search(r"(\d+)", str(value or ""))
    return int(match.group(1)) if match else None


def parse_shot_brief(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    return {
        "aspect_ratio": extract_line_value(text, ["画幅", "Aspect ratio"]),
        "scene": extract_line_value(text, ["场景编号", "Scene"]),
        "time_of_day": extract_line_value(text, ["时间段", "Time of day"]),
        "narrative_function": extract_line_value(text, ["叙事功能", "Narrative function"]),
        "emotion_function": extract_line_value(text, ["情绪功能", "Emotional function"]),
        "shot_size": extract_line_value(text, ["景别", "Shot size"]),
        "composition": extract_line_value(text, ["构图", "Composition"]),
        "camera_movement": extract_line_value(text, ["运镜", "Camera movement"]),
        "lighting": extract_line_value(text, ["光线", "Lighting"]),
        "sound": extract_line_value(text, ["声音", "Sound"]),
        "character_state_variants": split_list_value(extract_line_value(text, ["角色状态变体依赖", "Character state variants"])),
        "location_state_variants": split_list_value(extract_line_value(text, ["场景状态变体依赖", "Location state variants"])),
        "prop_state_variants": split_list_value(extract_line_value(text, ["道具状态变体依赖", "Prop state variants"])),
        "composition_keyframes": split_list_value(extract_line_value(text, ["组合关键帧依赖", "Composition keyframes"])),
        "first_frame_goal": extract_line_value(text, ["首帧目标", "First frame goal"]),
        "last_frame_goal": extract_line_value(text, ["尾帧目标", "Last frame goal"]),
        "next_handoff": extract_line_value(text, ["下一镜交接", "Next shot handoff"]),
        "duration": extract_line_value(text, ["建议时长", "Duration"]),
        "duration_source": extract_line_value(text, ["时长来源", "Duration source"]),
        "generation_unit_id": extract_line_value(text, ["生成单元", "Generation unit"]),
        "internal_shot_count": extract_line_value(text, ["内部镜头数", "Internal shot count"]),
    }


def resolve_sequence_enabled(task: dict, manifest: dict) -> tuple[str, bool]:
    mode = task.get("sequence_state_mode", "auto")
    shot_count = len(manifest.get("episodes", [{}])[0].get("shots", []))
    preserve = task.get("constraints", {}).get("preserve_continuity_between_shots", True)
    if mode == "required":
        return mode, True
    if mode == "off":
        return mode, False
    return mode, bool(preserve and shot_count > 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare an optional sequence-project-state layer for multi-shot projects.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    task_path = project_dir / "05_runtime" / "task.json"
    seq_path = project_dir / "05_runtime" / "sequence_project_state.json"
    contract_path = project_dir / "05_runtime" / "clip_contract.json"
    prompt_spec_path = project_dir / "05_runtime" / "prompt_spec.json"
    take_review_path = project_dir / "05_runtime" / "take_review.json"

    manifest = read_json(manifest_path)
    task = read_json(task_path)
    creative_context = task.get("creative_context", {}) or {}
    existing_prompt_spec = read_json(prompt_spec_path) if prompt_spec_path.exists() else {}

    sequence_state_mode, sequence_enabled = resolve_sequence_enabled(task, manifest)
    pipeline = manifest.setdefault("pipeline", {})
    pipeline["sequence_state_mode"] = sequence_state_mode
    pipeline["sequence_state_enabled"] = sequence_enabled

    shots = manifest.get("episodes", [{}])[0].get("shots", [])
    project_id = manifest.get("project_id", "project_001")
    requested_output_mode = str(task.get("constraints", {}).get("prompt_output_mode") or "AUTO").strip().upper()
    output_mode = requested_output_mode if requested_output_mode in {"AUTO", "GENERAL", "HUMAN_FINE"} else "AUTO"

    if not sequence_enabled:
        manifest["current_stage"] = manifest.get("current_stage", "planning")
        write_json(manifest_path, manifest)
        with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
            fh.write("\n## Sequence State Prepared\n\n- sequence_state_enabled: false\n")
        print(json.dumps({"ok": True, "sequence_state_enabled": False, "reason": "mode off or single-shot project"}, ensure_ascii=False, indent=2))
        return

    scene_id = "scene_ep01_001"
    clip_entries = []
    beat_entries = []
    assigned_clip_ids = []

    for idx, shot in enumerate(shots, start=1):
        clip_id = shot["shot_id"].replace("shot_", "clip_")
        beat_id = shot["shot_id"].replace("shot_", "beat_")
        parent_clip_id = None if idx == 1 else clip_entries[-1]["clip_id"]
        shot_dir = project_dir / shot.get("shot_dir", "")
        shot_manifest = read_json(shot_dir / "shot_manifest.json") if (shot_dir / "shot_manifest.json").exists() else {}
        shot_brief = parse_shot_brief(shot_dir / "shot_brief.md")
        generation_unit_id = (
            shot_manifest.get("generation_unit_id")
            or shot_brief.get("generation_unit_id")
            or f"unit_{idx:03d}"
        )
        internal_shot_count = int(
            shot_manifest.get("internal_shot_count")
            or parse_duration_seconds(shot_brief.get("internal_shot_count"))
            or 1
        )
        target_duration_sec = (
            parse_duration_seconds(shot_brief.get("duration"))
            or parse_duration_seconds(creative_context.get("duration_seconds"))
        )
        duration_source = (
            shot_manifest.get("duration_source")
            or shot_brief.get("duration_source")
            or creative_context.get("duration_source")
            or "ai_director"
        )
        existing_shot_plan = (
            existing_prompt_spec.get("shot_plan", [])
            if existing_prompt_spec.get("clip_id") in {"", clip_id}
            else []
        )
        state_variant_dependencies = {
            "character_state_variants": shot_manifest.get("inputs", {}).get("character_state_variants", shot_brief.get("character_state_variants", [])),
            "location_state_variants": shot_manifest.get("inputs", {}).get("location_state_variants", shot_brief.get("location_state_variants", [])),
            "prop_state_variants": shot_manifest.get("inputs", {}).get("prop_state_variants", shot_brief.get("prop_state_variants", [])),
        }
        composition_keyframe_dependencies = shot_manifest.get("inputs", {}).get("composition_keyframes", shot_brief.get("composition_keyframes", []))
        first_frame_goal = shot_brief.get("first_frame_goal", "")
        last_frame_goal = shot_brief.get("last_frame_goal", "")
        continuity_handoff_note = shot_brief.get("next_handoff", "")
        assigned_clip_ids.append(clip_id)
        beat_entries.append(
            {
                "beat_id": beat_id,
                "description": f"{shot['shot_id']} narrative beat",
                "narrative_function": shot_brief.get("narrative_function") or "待补",
                "status": "planned",
                "assigned_clip_id": clip_id,
                "dependencies": [] if idx == 1 else [beat_entries[-1]["beat_id"]],
            }
        )
        clip_entries.append(
            {
                "clip_id": clip_id,
                "generation_unit_id": generation_unit_id,
                "internal_shot_count": internal_shot_count,
                "target_duration_sec": target_duration_sec,
                "duration_source": duration_source,
                "parent_clip_id": parent_clip_id,
                "scene_id": scene_id,
                "sequence_index": idx,
                "prompt_version": "v1",
                "generation_mode": "text_to_video",
                "prompt_output_mode": output_mode,
                "status": "planned",
                "narrative_job": shot_brief.get("narrative_function") or f"{shot['shot_id']} 当前 narrative job 待补",
                "felt_intent": shot_brief.get("emotion_function") or f"{shot['shot_id']} 当前 felt intent 待补",
                "already_happened": [] if idx == 1 else [b["beat_id"] for b in beat_entries[:-1]],
                "this_clip_only": [beat_id],
                "reserved_for_later": [],
                "planned_start_state": {
                    "scene": shot_brief.get("scene", ""),
                    "time_of_day": shot_brief.get("time_of_day", ""),
                    "shot_size": shot_brief.get("shot_size", ""),
                    "composition": shot_brief.get("composition", ""),
                    "lighting": shot_brief.get("lighting", ""),
                    "sound": shot_brief.get("sound", ""),
                    "first_frame_goal": first_frame_goal,
                },
                "planned_end_state": {
                    "last_frame_goal": last_frame_goal,
                    "next_handoff": continuity_handoff_note,
                },
                "state_variant_dependencies": state_variant_dependencies,
                "composition_keyframe_dependencies": composition_keyframe_dependencies,
                "first_frame_goal": first_frame_goal,
                "last_frame_goal": last_frame_goal,
                "continuity_handoff_note": continuity_handoff_note,
                "observed_start_state": None,
                "observed_end_state": None,
                "continuity_locks": [
                    *([f"角色状态变体：{', '.join(state_variant_dependencies['character_state_variants'])}"] if state_variant_dependencies["character_state_variants"] else []),
                    *([f"场景状态变体：{', '.join(state_variant_dependencies['location_state_variants'])}"] if state_variant_dependencies["location_state_variants"] else []),
                    *([f"道具状态变体：{', '.join(state_variant_dependencies['prop_state_variants'])}"] if state_variant_dependencies["prop_state_variants"] else []),
                    *([f"组合关键帧：{', '.join(composition_keyframe_dependencies)}"] if composition_keyframe_dependencies else []),
                ],
                "allowed_changes": [],
                "continuity_breaks": [],
                "accepted_deviations": [],
                "sequence_relation": "sequence_first_clip" if idx == 1 else "intentional_next_shot",
                "transition_strategy": "sequence_start" if idx == 1 else "elliptical_cut",
                "transition_reason": "建立序列开场" if idx == 1 else "按下一镜叙事任务有意切镜并推进动作",
                "continuity_source_state": {},
                "transition_in": "sequence_start" if idx == 1 else f"after {parent_clip_id}",
                "transition_out": continuity_handoff_note or "待补",
                "open_motion_vectors": [],
                "handoff_requirements": [item for item in [first_frame_goal, last_frame_goal, continuity_handoff_note] if item],
                "extension_depth": 0 if idx == 1 else 1,
                "target_video_ref": "",
                "reference_refs": [],
                "shot_plan": existing_shot_plan or [
                    {
                        "shot_number": 1,
                        "camera": shot_brief.get("camera_movement", ""),
                        "opening_state": first_frame_goal,
                        "action": shot_brief.get("narrative_function") or f"{shot['shot_id']} 当前动作待补",
                        "performance": shot_brief.get("emotion_function", ""),
                        "end_state": last_frame_goal,
                    }
                ],
                "sound_layers": {"dialogue": [], "voiceover": [], "foley": [], "atmos": [shot_brief.get("sound", "")] if shot_brief.get("sound") else [], "music": [], "vfx": [], "subtitles": []},
            }
        )

    sequence_state = read_json(seq_path)
    sequence_state.update(
        {
            "schema_version": "0.1",
            "state_revision": 1,
            "project_id": project_id,
            "project_mode": "sequence_project",
            "surface": {
                "platform": (task.get("constraints", {}) or {}).get("platform", "seedance_2_0"),
                "workflow_mode": task.get("workflow_mode", "manual_render"),
            },
            "clip_budget_sec": parse_duration_seconds(creative_context.get("duration_seconds")),
            "prompt_budget": None,
            "story": {
                "logline": task.get("creative_context", {}).get("primary_goal", "") or "待补",
                "story_promise": "待补",
                "objective": "把多镜头项目作为 sequence state 管理",
                "initial_condition": "待补",
                "final_outcome": "待补",
                "target_duration_sec": parse_duration_seconds(creative_context.get("duration_seconds")),
                "tone": task.get("creative_context", {}).get("genre", "") or "待补",
                "medium": "Seedance sequence workflow",
            },
            "reference_registry": [],
            "scenes": [
                {
                    "scene_id": scene_id,
                    "scene_index": 1,
                    "narrative_function": "待补",
                    "arc_position": "open",
                    "location": parse_shot_brief(project_dir / shots[0].get("shot_dir", "") / "shot_brief.md").get("scene", "") if shots else "待补",
                    "time_of_day": parse_shot_brief(project_dir / shots[0].get("shot_dir", "") / "shot_brief.md").get("time_of_day", "") if shots else "待补",
                    "anchor_source": [],
                    "max_chain_depth": 2,
                    "audio_plan": "待补",
                    "assigned_clip_ids": assigned_clip_ids,
                    "transition_out": "待补",
                    "status": "current",
                }
            ],
            "beats": beat_entries,
            "clips": clip_entries,
            "take_history": [],
            "generation_runs": [],
            "current_clip_id": clip_entries[0]["clip_id"] if clip_entries else "",
            "canon_revision": 1,
            "updated_at": "",
        }
    )
    write_json(seq_path, sequence_state)

    contract = read_json(contract_path)
    if clip_entries:
        first_clip = clip_entries[0]
        contract.update(
            {
                "project_id": project_id,
                "clip_id": first_clip["clip_id"],
                "parent_clip_id": first_clip["parent_clip_id"],
                "scene_id": first_clip["scene_id"],
                "sequence_index": first_clip["sequence_index"],
                "narrative_job": first_clip["narrative_job"],
                "felt_intent": first_clip["felt_intent"],
                "target_duration_sec": first_clip["target_duration_sec"],
                "duration_source": first_clip["duration_source"],
                "generation_unit_id": first_clip["generation_unit_id"],
                "internal_shot_count": first_clip["internal_shot_count"],
                "generation_mode": first_clip["generation_mode"],
                "prompt_output_mode": output_mode,
                "target_video_ref": first_clip["target_video_ref"],
                "reference_refs": first_clip["reference_refs"],
                "shot_structure": "internal_multishot_sequence" if first_clip["internal_shot_count"] > 1 else "compact_single_take",
                "shot_plan": first_clip["shot_plan"],
                "sound_layers": first_clip["sound_layers"],
                "already_happened": first_clip["already_happened"],
                "this_clip_only": first_clip["this_clip_only"],
                "reserved_for_later": first_clip["reserved_for_later"],
                "planned_start_state": first_clip["planned_start_state"],
                "planned_end_state": first_clip["planned_end_state"],
                "state_variant_dependencies": first_clip["state_variant_dependencies"],
                "composition_keyframe_dependencies": first_clip["composition_keyframe_dependencies"],
                "first_frame_goal": first_clip["first_frame_goal"],
                "last_frame_goal": first_clip["last_frame_goal"],
                "continuity_handoff_note": first_clip["continuity_handoff_note"],
                "sequence_relation": first_clip["sequence_relation"],
                "transition_strategy": first_clip["transition_strategy"],
                "transition_reason": first_clip["transition_reason"],
                "continuity_source_state": first_clip["continuity_source_state"],
                "opening_state_source": "planned_start_state",
                "continuity_locks": first_clip["continuity_locks"],
                "allowed_changes": first_clip["allowed_changes"],
                "status": first_clip["status"],
            }
        )
        write_json(contract_path, contract)

        prompt_spec = read_json(prompt_spec_path)
        prompt_spec.update(
            {
                "project_id": project_id,
                "clip_id": first_clip["clip_id"],
                "prompt_version": "v1",
                "sequence_relation": "sequence_first_clip",
                "transition_strategy": "sequence_start",
                "transition_reason": "建立序列开场",
                "continuity_source_state": {},
                "generation_mode": first_clip["generation_mode"],
                "target_video_ref": "",
                "reference_refs": [],
                "uploaded_references": [],
                "reference_bindings": [],
                "reference_roles": [],
                "output_mode": output_mode,
                "generation_unit_id": first_clip["generation_unit_id"],
                "internal_shot_count": first_clip["internal_shot_count"],
                "target_duration_sec": first_clip["target_duration_sec"],
                "duration_source": first_clip["duration_source"],
                "shot_plan": first_clip["shot_plan"],
                "sound_layers": first_clip["sound_layers"],
                "opening_state_source": "planned_start_state",
                "current_clip_action": first_clip["narrative_job"],
                "endpoint": first_clip["last_frame_goal"] or "待补",
                "state_variant_dependencies": first_clip["state_variant_dependencies"],
                "composition_keyframe_dependencies": first_clip["composition_keyframe_dependencies"],
                "first_frame_goal": first_clip["first_frame_goal"],
                "last_frame_goal": first_clip["last_frame_goal"],
                "continuity_handoff_note": first_clip["continuity_handoff_note"],
                "completed_beat_exclusions": first_clip["already_happened"],
                "reserved_future_exclusions": first_clip["reserved_for_later"],
                "natural_language_prompt": f"开场先接住{first_clip['first_frame_goal'] or '当前起始状态'}，本条只完成{first_clip['narrative_job']}，停在{first_clip['last_frame_goal'] or '当前镜头尾态'}。"
            }
        )
        write_json(prompt_spec_path, prompt_spec)

        take_review = read_json(take_review_path)
        take_review.update(
            {
                "project_id": project_id,
                "clip_id": first_clip["clip_id"],
                "take_id": "",
                "generation_run_id": None,
                "source_status": "",
                "verdict": "",
                "repair_route": "",
                "observed_start_state": {},
                "observed_end_state": {},
                "confirmed_state_variant_dependencies": first_clip["state_variant_dependencies"],
                "confirmed_composition_keyframe_dependencies": first_clip["composition_keyframe_dependencies"],
                "completed_beats": [],
                "incomplete_beats": [],
                "unexpected_completed_beats": [],
                "continuity_breaks": [],
                "accepted_deviations": [],
                "recommended_state_variant_updates": [],
                "recommended_composition_updates": [],
                "observation_confidence": "",
                "uncertainties": [],
                "requires_user_confirmation": False,
            }
        )
        write_json(take_review_path, take_review)

    write_json(manifest_path, manifest)
    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Sequence State Prepared\n\n"
            f"- sequence_state_enabled: true\n"
            f"- sequence_project_state: {seq_path}\n"
            f"- current_clip_contract: {contract_path}\n"
            f"- current_prompt_spec: {prompt_spec_path}\n"
            f"- clip_count: {len(clip_entries)}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "sequence_state_enabled": True,
                "sequence_project_state_path": str(seq_path),
                "clip_contract_path": str(contract_path),
                "prompt_spec_path": str(prompt_spec_path),
                "clip_count": len(clip_entries),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
