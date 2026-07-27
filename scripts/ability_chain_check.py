#!/usr/bin/env python3
"""Validate ABILITY_REGISTRY → Loadout/Budget → approved SHOT_IR usage."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


ACTIVE_STATUSES = {"current", "approved", "locked"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def approved(record: dict) -> bool:
    approval = record.get("approval", {})
    return (
        text(record.get("status")).lower() in ACTIVE_STATUSES
        and isinstance(approval, dict)
        and text(approval.get("human_review")).lower() == "approved"
    )


def load_records(path: Path, key: str) -> tuple[list[dict], list[str]]:
    if not path.exists():
        return [], []
    try:
        data = read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return [], [f"{path.name} is unreadable: {exc}"]
    records = data.get(key, []) if isinstance(data, dict) else []
    if not isinstance(records, list):
        return [], [f"{path.name} {key} must be a list"]
    return [record for record in records if isinstance(record, dict)], []


def normalize_loadout(item: object) -> tuple[str, int]:
    if isinstance(item, str):
        return item.strip(), 1
    if isinstance(item, dict):
        try:
            use_count = int(item.get("use_count", 1) or 1)
        except (TypeError, ValueError):
            use_count = 0
        return text(item.get("ability_id")), use_count
    return "", 0


def validate_project(project_dir: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    skill_dir = project_dir / "01_assets" / "skills"
    registry_records, registry_errors = load_records(skill_dir / "ability_registry.json", "abilities")
    loadout_records, loadout_errors = load_records(skill_dir / "episode_loadout.json", "episodes")
    budget_records, budget_errors = load_records(skill_dir / "scene_ability_budget.json", "scenes")
    errors.extend(registry_errors + loadout_errors + budget_errors)
    registry = {text(record.get("ability_id")): record for record in registry_records if text(record.get("ability_id"))}
    episodes = {text(record.get("episode_id")): record for record in loadout_records if text(record.get("episode_id"))}
    budgets = {text(record.get("scene_id")): record for record in budget_records if text(record.get("scene_id"))}
    uses_by_scene: dict[str, Counter[str]] = defaultdict(Counter)
    used_any = False

    for ir_path in sorted((project_dir / "02_shots").glob("shot_*/shot_ir.json")):
        try:
            ir = read_json(ir_path)
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{ir_path.relative_to(project_dir)} is unreadable: {exc}")
            continue
        if text(ir.get("status")).lower() not in ACTIVE_STATUSES:
            continue
        action = ir.get("action_and_vfx", {})
        if not isinstance(action, dict):
            continue
        raw_loadout = action.get("ability_loadout", [])
        if not isinstance(raw_loadout, list) or not raw_loadout:
            continue
        used_any = True
        label = str(ir_path.relative_to(project_dir))
        episode_id = text(action.get("episode_id"))
        scene_id = text(action.get("scene_id"))
        if not episode_id:
            errors.append(f"{label} uses abilities but action_and_vfx.episode_id is missing")
        if not scene_id:
            errors.append(f"{label} uses abilities but action_and_vfx.scene_id is missing")
        combat_state = action.get("combat_state")
        if not isinstance(combat_state, dict) or not combat_state:
            errors.append(f"{label} uses abilities but action_and_vfx.combat_state is missing")
        loadout = episodes.get(episode_id)
        if episode_id and loadout is None:
            errors.append(f"{label} references unknown episode loadout: {episode_id}")
        for raw in raw_loadout:
            ability_id, use_count = normalize_loadout(raw)
            if not ability_id:
                errors.append(f"{label} has invalid ability_loadout item")
                continue
            ability = registry.get(ability_id)
            if ability is None:
                errors.append(f"{label} references unregistered ability_id: {ability_id}")
                continue
            if not approved(ability):
                errors.append(f"{label} references ability not human-approved/current: {ability_id}")
            if loadout is not None:
                unlocked = set(loadout.get("unlocked_abilities", []))
                disabled = set(loadout.get("disabled_abilities", []))
                if ability_id not in unlocked:
                    errors.append(f"{label} uses ability not unlocked in {episode_id}: {ability_id}")
                if ability_id in disabled:
                    errors.append(f"{label} uses ability disabled in {episode_id}: {ability_id}")
            if scene_id:
                uses_by_scene[scene_id][ability_id] += max(use_count, 1)

    if used_any and not registry_records:
        errors.append("abilities are used but ability_registry.json has no records")
    for scene_id, counts in uses_by_scene.items():
        budget = budgets.get(scene_id)
        if budget is None:
            errors.append(f"scene {scene_id} uses abilities but has no scene ability budget")
            continue
        allowed = set(budget.get("allowed_abilities", []))
        forbidden = set(budget.get("forbidden_abilities", []))
        max_distinct = budget.get("max_distinct_abilities")
        if isinstance(max_distinct, int) and max_distinct >= 0 and len(counts) > max_distinct:
            errors.append(f"scene {scene_id} exceeds max_distinct_abilities")
        limits = budget.get("max_uses_per_ability", {})
        limits = limits if isinstance(limits, dict) else {}
        for ability_id, count in counts.items():
            if allowed and ability_id not in allowed:
                errors.append(f"scene {scene_id} uses ability outside budget: {ability_id}")
            if ability_id in forbidden:
                errors.append(f"scene {scene_id} uses forbidden ability: {ability_id}")
            limit = limits.get(ability_id)
            if isinstance(limit, int) and count > limit:
                errors.append(f"scene {scene_id} exceeds use budget for {ability_id}: {count}>{limit}")
    if registry_records and not any(approved(record) for record in registry_records):
        warnings.append("ability registry has no human-approved current ability")
    return errors, warnings


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate ABILITY_REGISTRY → loadout/budget → SHOT_IR")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()
    errors, warnings = validate_project(args.project_dir)
    print(json.dumps({"errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    raise SystemExit(1 if errors else 0)


if __name__ == "__main__":
    main()
