#!/usr/bin/env python3
"""Validate that approved SHOT_IR camera decisions are executable, not labels."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


APPROVED_STATUSES = {"ai_reviewed", "approved", "locked"}
CANONICAL_DECISIONS = {"SIMPLE", "COMPOSITE", "COMBINATION", "LONG_TAKE_STAGED"}
DECISION_ALIASES = {
    "SINGLE_SIMPLE": "SIMPLE",
    "SINGLE_COMPOSITE": "COMPOSITE",
    "COMPOSITE_CAMERA_MOVE": "COMPOSITE",
    "MULTI_COMBINATION": "COMBINATION",
    "COMBINATION_CAMERA_DESIGN": "COMBINATION",
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def meaningful(value: object) -> bool:
    if isinstance(value, str):
        return bool(value.strip()) and value.strip().lower() not in {"none", "null", "tbd", "待补", "待定"}
    return value is not None


def nonempty_list(value: object) -> list[object]:
    return [item for item in value if meaningful(item)] if isinstance(value, list) else []


def canonical_decision(value: object) -> str:
    decision = str(value or "").strip().upper()
    return DECISION_ALIASES.get(decision, decision)


def relative_label(path: Path, project_dir: Path) -> str:
    return str(path.relative_to(project_dir))


def require_fields(errors: list[str], shot_label: str, camera: dict, fields: tuple[str, ...], decision: str) -> None:
    missing = [field for field in fields if not meaningful(camera.get(field))]
    if missing:
        errors.append(f"{shot_label} {decision} camera decision is missing: {', '.join(missing)}")


def validate_project(project_dir: Path) -> tuple[list[str], list[str]]:
    """Return blocking errors and craft warnings for approved/locked SHOT_IR files."""
    errors: list[str] = []
    warnings: list[str] = []
    for ir_path in sorted((project_dir / "02_shots").glob("shot_*/shot_ir.json")):
        try:
            shot_ir = read_json(ir_path)
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{relative_label(ir_path, project_dir)} is unreadable: {exc}")
            continue
        if str(shot_ir.get("status", "")).strip().lower() not in APPROVED_STATUSES:
            continue
        shot_label = relative_label(ir_path, project_dir)
        camera = shot_ir.get("camera", {})
        director = shot_ir.get("director", {})
        action = shot_ir.get("action_and_vfx", {})
        if not isinstance(camera, dict):
            errors.append(f"{shot_label} approved shot IR is missing camera object")
            continue
        if not isinstance(director, dict):
            director = {}
        if not isinstance(action, dict):
            action = {}

        raw_decision = str(camera.get("camera_decision", "")).strip().upper()
        decision = canonical_decision(raw_decision)
        if decision not in CANONICAL_DECISIONS:
            errors.append(f"{shot_label} has unknown camera_decision: {raw_decision or '[missing]'}")
            continue
        if raw_decision != decision:
            warnings.append(f"{shot_label} uses legacy camera_decision '{raw_decision}'; normalize it to '{decision}'")

        auxiliary_moves = nonempty_list(camera.get("auxiliary_moves"))
        if len(auxiliary_moves) > 2:
            errors.append(f"{shot_label} has {len(auxiliary_moves)} auxiliary_moves; a continuous camera path allows at most 2")

        if decision == "SIMPLE":
            if not meaningful(camera.get("camera_reason")):
                warnings.append(f"{shot_label} SIMPLE camera has no camera_reason; record why a fixed or single-movement view serves the beat")
            if auxiliary_moves:
                errors.append(f"{shot_label} SIMPLE camera may not declare auxiliary_moves; use COMPOSITE if a second staged movement is required")
            continue

        if decision == "COMPOSITE":
            require_fields(
                errors,
                shot_label,
                camera,
                ("camera_reason", "camera_role", "physical_rig", "camera_start", "path_beats", "primary_move", "speed_curve", "camera_end", "end_composition", "complexity_budget"),
                decision,
            )
            if len(nonempty_list(camera.get("path_beats"))) < 3:
                errors.append(f"{shot_label} COMPOSITE camera requires at least 3 ordered path_beats from start to reveal/end")
            if not auxiliary_moves:
                warnings.append(f"{shot_label} COMPOSITE camera has no auxiliary move; use SIMPLE if one primary path is sufficient")
            continue

        if decision == "COMBINATION":
            if not meaningful(camera.get("camera_reason")):
                errors.append(f"{shot_label} COMBINATION camera is missing camera_reason")
            if not meaningful(director.get("editing_strategy")):
                errors.append(f"{shot_label} COMBINATION camera requires director.editing_strategy for the multi-shot camera jobs")
            if len(nonempty_list(director.get("information_order"))) < 2:
                errors.append(f"{shot_label} COMBINATION camera requires at least 2 ordered director.information_order beats")
            if not meaningful(camera.get("end_composition")):
                errors.append(f"{shot_label} COMBINATION camera is missing end_composition for the re-establish/result shot")
            continue

        require_fields(
            errors,
            shot_label,
            camera,
            ("camera_reason", "camera_role", "physical_rig", "camera_start", "path_beats", "primary_move", "speed_curve", "camera_end", "end_composition", "complexity_budget"),
            decision,
        )
        if len(nonempty_list(camera.get("path_beats"))) < 3:
            errors.append(f"{shot_label} LONG_TAKE_STAGED requires at least 3 ordered path_beats")
        if len(nonempty_list(action.get("action_stages"))) < 2:
            errors.append(f"{shot_label} LONG_TAKE_STAGED requires at least 2 action_and_vfx.action_stages")
        if not meaningful(director.get("editing_strategy")):
            warnings.append(f"{shot_label} LONG_TAKE_STAGED has no director.editing_strategy; record why it is a long take instead of a cut combination")
    return errors, warnings


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate approved SHOT_IR camera decision chains")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()
    errors, warnings = validate_project(args.project_dir.resolve())
    print(json.dumps({"errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    raise SystemExit(1 if errors else 0)


if __name__ == "__main__":
    main()
