#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

IMMUTABLE_KEYS = [
    "canonical_identity_id",
    "wardrobe",
    "product_identity",
    "prop_owner",
    "location",
    "vehicle_identity",
    "persistent_environment",
    "reference_tags",
]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def state_value(state: dict | None, key: str):
    if not isinstance(state, dict):
        return None
    if key in state:
        return state.get(key)
    for value in state.values():
        if isinstance(value, dict) and key in value:
            return value.get(key)
    return None


def has_allowance(clip: dict, key: str) -> bool:
    blob = " ".join(str(item).lower() for item in (
        clip.get("transition_in", ""),
        clip.get("allowed_changes", []),
        clip.get("accepted_deviations", []),
        clip.get("continuity_breaks", []),
    ))
    return key.lower() in blob or "intentional" in blob or "axis reset" in blob


def validate(path: Path) -> tuple[list[str], list[str]]:
    data = load(path)
    clips = {clip["clip_id"]: clip for clip in data.get("clips", []) if isinstance(clip, dict) and "clip_id" in clip}
    errors: list[str] = []
    warnings: list[str] = []
    for clip in data.get("clips", []):
        parent_id = clip.get("parent_clip_id")
        if not parent_id:
            continue
        parent = clips.get(parent_id)
        if not parent:
            errors.append(f"{path.name}: clip {clip.get('clip_id')} parent {parent_id} missing")
            continue
        if parent.get("status") not in {"accepted", "accepted_with_deviation"}:
            continue
        end_state = parent.get("observed_end_state")
        start_state = clip.get("planned_start_state")
        if not end_state or not start_state:
            continue
        for key in IMMUTABLE_KEYS:
            a = state_value(end_state, key)
            b = state_value(start_state, key)
            if a is not None and b is not None and a != b and not has_allowance(clip, key):
                errors.append(f"{path.name}: immutable {key} changes from {a!r} to {b!r} without allowance")
    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Check continuity carry-over in optional sequence project state files.")
    parser.add_argument("json_path", nargs="?", default="")
    args = parser.parse_args()
    if not args.json_path:
        print("Provide a sequence project state JSON file.")
        return 1
    path = Path(args.json_path).resolve()
    if not path.exists():
        print(f"file not found: {path}")
        return 1
    errors, warnings = validate(path)
    if warnings:
        print("Continuity warnings:")
        for warning in warnings:
            print(f"- {warning}")
    if errors:
        print("Continuity errors:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Continuity chain check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
