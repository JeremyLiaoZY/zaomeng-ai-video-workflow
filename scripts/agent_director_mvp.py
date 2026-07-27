#!/usr/bin/env python3
"""
Minimal two-shot director loop.

This script proves the core handoff: shot N writes a continuity_state.json,
then shot N+1 receives that state as real input.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = REPO_ROOT / "templates" / "shot_package" / "continuity_state.template.json"


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inherit_character_fields(character: dict[str, Any], previous_state: dict[str, Any] | None) -> dict[str, Any]:
    if previous_state is None:
      return character

    previous_by_id = {item.get("id"): item for item in previous_state.get("characters", [])}
    previous = previous_by_id.get(character.get("id"), {})
    merged = dict(character)
    for key in ("costume_state", "makeup_hair_state"):
        if not merged.get(key) and previous.get(key):
            merged[key] = previous[key]
    return merged


def normalize_character(character: dict[str, Any], previous_state: dict[str, Any] | None) -> dict[str, Any]:
    character = inherit_character_fields(character, previous_state)
    return {
        "id": character.get("id", ""),
        "display_name": character.get("display_name", ""),
        "position": character.get("position", ""),
        "facing": character.get("facing", ""),
        "pose_end": character.get("pose_end", ""),
        "emotion_end": character.get("emotion_end", ""),
        "gaze_target": character.get("gaze_target", ""),
        "costume_state": character.get("costume_state", ""),
        "makeup_hair_state": character.get("makeup_hair_state", ""),
        "held_props": character.get("held_props", []),
    }


def normalize_prop(prop: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": prop.get("id", ""),
        "name": prop.get("name", ""),
        "position": prop.get("position", ""),
        "holder": prop.get("holder", ""),
        "state": prop.get("state", ""),
    }


def merge_named_items(base: list[dict[str, Any]], overrides: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {item.get("id"): dict(item) for item in base}
    for item in overrides:
        item_id = item.get("id")
        if item_id in by_id:
            by_id[item_id].update(item)
        else:
            by_id[item_id] = dict(item)
    return list(by_id.values())


def build_state(
    template: dict[str, Any],
    scene: dict[str, Any],
    shot: dict[str, Any],
    previous_state: dict[str, Any] | None,
) -> dict[str, Any]:
    state = copy.deepcopy(template)
    state["shot_id"] = shot["shot_id"]
    state["scene_id"] = scene.get("scene_id", "")
    state["time_of_day"] = shot.get("time_of_day", scene.get("time_of_day", ""))
    state["camera"].update(shot.get("camera", {}))
    state["space"].update(
        {
            "location": shot.get("location", scene.get("location", "")),
            "entry_exit_points": shot.get("entry_exit_points", scene.get("entry_exit_points", [])),
            "dominant_axis": shot.get("dominant_axis", scene.get("dominant_axis", "")),
            "layout_notes": shot.get("layout_notes", scene.get("layout_notes", "")),
        }
    )
    state["lighting"].update(scene.get("lighting", {}))
    state["lighting"].update(shot.get("lighting", {}))

    characters = merge_named_items(scene.get("characters", []), shot.get("characters", []))
    props = merge_named_items(scene.get("props", []), shot.get("props", []))
    state["characters"] = [normalize_character(character, previous_state) for character in characters]
    state["props"] = [normalize_prop(prop) for prop in props]
    state["audio_tail"].update(shot.get("audio_tail", {}))
    state["visual_tail"].update(shot.get("visual_tail", {}))
    state["next_shot_handoff"].update(shot.get("next_shot_handoff", {}))

    if previous_state:
        previous_goal = previous_state.get("next_shot_handoff", {}).get("next_first_frame_goal", "")
        previous_tail = previous_state.get("visual_tail", {}).get("last_frame_summary", "")
        inherited = f"承接上一镜：{previous_tail}"
        if previous_goal:
            inherited += f"；上一镜要求下一镜首帧：{previous_goal}"
        state["space"]["layout_notes"] = "；".join(
            item for item in [state["space"].get("layout_notes", ""), inherited] if item
        )

    return state


def ensure_handoff_quality(state: dict[str, Any], previous_state: dict[str, Any] | None) -> list[str]:
    issues: list[str] = []
    if not state.get("characters"):
        issues.append(f"{state['shot_id']} missing characters")
    if not state.get("props"):
        issues.append(f"{state['shot_id']} missing props")
    if previous_state and "承接上一镜" not in state.get("space", {}).get("layout_notes", ""):
        issues.append(f"{state['shot_id']} did not record previous shot handoff")
    return issues


def run(scene_path: Path, output_dir: Path, shot_limit: int) -> dict[str, Any]:
    scene = read_json(scene_path)
    template = read_json(TEMPLATE_PATH)
    shots = scene.get("shots", [])[:shot_limit]
    if not shots:
        raise SystemExit("Scene file must include at least one shot.")

    previous_state: dict[str, Any] | None = None
    result: dict[str, Any] = {
        "project_name": scene.get("project_name", ""),
        "scene_path": str(scene_path),
        "output_dir": str(output_dir),
        "shots": [],
        "issues": [],
    }

    for index, shot in enumerate(shots, start=1):
        state = build_state(template, scene, shot, previous_state)
        shot_dir = output_dir / "02_shots" / state["shot_id"]
        write_json(shot_dir / "continuity_state.json", state)
        write_json(
            shot_dir / "director_context.json",
            {
                "shot_id": state["shot_id"],
                "shot_index": index,
                "beat": shot.get("beat", ""),
                "previous_continuity_state": previous_state,
                "generated_continuity_state": state,
            },
        )
        issues = ensure_handoff_quality(state, previous_state)
        result["issues"].extend(issues)
        result["shots"].append(
            {
                "shot_id": state["shot_id"],
                "continuity_state_path": str(shot_dir / "continuity_state.json"),
                "received_previous_state": previous_state is not None,
                "issues": issues,
            }
        )
        previous_state = state

    write_json(output_dir / "05_runtime" / "director_mvp_result.json", result)
    log_lines = [
        "# Director MVP Handoff Log",
        "",
        f"- Scene: {scene_path}",
        f"- Output: {output_dir}",
        f"- Shot count: {len(result['shots'])}",
        f"- Issues: {len(result['issues'])}",
        "",
    ]
    for shot in result["shots"]:
        log_lines.append(
            f"- {shot['shot_id']}: previous_state={shot['received_previous_state']}, "
            f"continuity={shot['continuity_state_path']}"
        )
    (output_dir / "05_runtime").mkdir(parents=True, exist_ok=True)
    (output_dir / "05_runtime" / "handoff_log.md").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a minimal continuity handoff loop for two shots.")
    parser.add_argument("scene_json", type=Path, help="Path to a compact scene JSON file.")
    parser.add_argument("output_dir", type=Path, help="Directory where the MVP output package is written.")
    parser.add_argument("--shot-limit", type=int, default=2, help="How many shots to process. Default: 2.")
    args = parser.parse_args()

    if args.output_dir.exists():
        raise SystemExit(f"Output path already exists: {args.output_dir}")
    result = run(args.scene_json, args.output_dir, args.shot_limit)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
