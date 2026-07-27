#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

REQUIRED_PROJECT_FIELDS = {
    "schema_version", "state_revision", "project_id", "project_mode", "surface",
    "clip_budget_sec", "prompt_budget", "story", "reference_registry",
    "scenes", "beats", "clips", "take_history", "generation_runs", "current_clip_id", "canon_revision", "updated_at",
}
REQUIRED_CLIP_FIELDS = {
    "clip_id", "parent_clip_id", "scene_id", "sequence_index", "prompt_version", "generation_mode",
    "status", "narrative_job", "felt_intent", "already_happened", "this_clip_only", "reserved_for_later",
    "planned_start_state", "planned_end_state", "state_variant_dependencies", "composition_keyframe_dependencies",
    "first_frame_goal", "last_frame_goal", "continuity_handoff_note", "observed_start_state", "observed_end_state",
    "continuity_locks", "allowed_changes", "continuity_breaks", "accepted_deviations",
    "transition_in", "transition_out", "open_motion_vectors", "handoff_requirements",
    "extension_depth",
}


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def check_required(obj: dict, required: set[str], label: str, errors: list[str]) -> None:
    missing = sorted(required - set(obj))
    if missing:
        errors.append(f"{label}: missing fields: {', '.join(missing)}")


def validate_project(path: Path) -> list[str]:
    errors: list[str] = []
    data = load_json(path)
    if not isinstance(data, dict):
        return [f"{path.name}: project state must be an object"]
    check_required(data, REQUIRED_PROJECT_FIELDS, path.name, errors)
    clip_ids = set()
    for clip in data.get("clips", []):
        if not isinstance(clip, dict):
            errors.append(f"{path.name}: clip entries must be objects")
            continue
        check_required(clip, REQUIRED_CLIP_FIELDS, f"{path.name}: clip", errors)
        cid = clip.get("clip_id")
        if cid in clip_ids:
            errors.append(f"{path.name}: duplicate clip_id {cid}")
        clip_ids.add(cid)
    if data.get("current_clip_id") and data["current_clip_id"] not in clip_ids:
        errors.append(f"{path.name}: current_clip_id missing from clips")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate optional sequence project state files.")
    parser.add_argument("json_path", nargs="?", default="")
    args = parser.parse_args()
    if not args.json_path:
        print("Provide a sequence project state JSON file.")
        return 1
    path = Path(args.json_path).resolve()
    if not path.exists():
        print(f"file not found: {path}")
        return 1
    errors = validate_project(path)
    if errors:
        print("Sequence project state errors:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Sequence project state check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
