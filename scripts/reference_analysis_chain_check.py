#!/usr/bin/env python3
"""Validate approved reference-analysis transfer into a style or shot decision."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


CURRENT_ANALYSIS_CONTRACT = "1.1"
REVIEWABLE_STATUSES = {"ready_for_review", "ready_for_human_review", "approved", "locked"}
BLOCKED_TRANSFER_DIMENSIONS = {
    "identity",
    "source_identity",
    "incidental_people",
    "unlicensed_brand_assets",
    "named_director_style",
    "named_style",
}
OBSERVABLE_FIELDS = {
    "subject_facts",
    "composition",
    "scale_cues",
    "spatial_layers",
    "camera",
    "lighting",
    "palette",
    "materials",
    "atmosphere",
    "temporal_path",
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def approved(record: dict) -> bool:
    approval = record.get("approval", {})
    return (
        str(record.get("status", "")).strip().lower() in {"approved", "locked"}
        and isinstance(approval, dict)
        and str(approval.get("human_review", "")).strip().lower() == "approved"
    )


def string_list(value: object) -> list[str]:
    return [str(item).strip() for item in value if str(item).strip()] if isinstance(value, list) else []


def has_content(value: object) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return value is not None


def validate_analysis_contract(record: dict, inherited_version: str = "") -> list[str]:
    version = str(record.get("analysis_contract_version") or inherited_version).strip()
    status = str(record.get("status", "")).strip().lower()
    if version != CURRENT_ANALYSIS_CONTRACT or status not in REVIEWABLE_STATUSES:
        return []

    analysis_id = str(record.get("reference_analysis_id", "<missing-id>")).strip() or "<missing-id>"
    issues: list[str] = []

    source = record.get("source", {})
    if not isinstance(source, dict):
        issues.append("source must be an object")
        source = {}
    source_type = str(source.get("source_type", "")).strip().lower()
    if source_type not in {"image", "video"}:
        issues.append("source.source_type must be image or video")
    for field in ("source_file", "rights_status"):
        if not str(source.get(field, "")).strip():
            issues.append(f"source.{field} is required")

    intent = record.get("user_intent", {})
    if not isinstance(intent, dict):
        issues.append("user_intent must be an object")
        intent = {}
    intent_items: list[str] = []
    for field in ("preserve", "change", "prohibit"):
        value = intent.get(field)
        if not isinstance(value, list):
            issues.append(f"user_intent.{field} must be a list")
        else:
            intent_items.extend(string_list(value))
    if not intent_items:
        issues.append("user_intent must declare at least one preserve/change/prohibit item")

    observable = record.get("observable_analysis", {})
    if not isinstance(observable, dict):
        issues.append("observable_analysis must be an object")
        observable = {}
    observable_count = sum(1 for field in OBSERVABLE_FIELDS if has_content(observable.get(field)))
    if observable_count < 3:
        issues.append("observable_analysis needs at least three grounded visual dimensions")
    if source_type == "video" and not has_content(observable.get("temporal_path")):
        issues.append("video reference analysis requires observable_analysis.temporal_path")

    transferable_dimensions = string_list(record.get("transferable_dimensions"))
    transferable_rules = string_list(record.get("transferable_rules"))
    non_transferable = string_list(record.get("non_transferable_dimensions"))
    if not transferable_dimensions:
        issues.append("transferable_dimensions must not be empty")
    if not transferable_rules:
        issues.append("transferable_rules must not be empty")
    if not non_transferable:
        issues.append("non_transferable_dimensions must not be empty")

    normalized_transferable = {item.casefold() for item in transferable_dimensions}
    normalized_non_transferable = {item.casefold() for item in non_transferable}
    overlap = sorted(normalized_transferable & normalized_non_transferable)
    if overlap:
        issues.append(f"transferable and non-transferable dimensions overlap: {', '.join(overlap)}")
    blocked = sorted(normalized_transferable & BLOCKED_TRANSFER_DIMENSIONS)
    if blocked:
        issues.append(f"prohibited reference dimensions cannot be transferred: {', '.join(blocked)}")

    target = record.get("target_application", {})
    if not isinstance(target, dict):
        issues.append("target_application must be an object")
        target = {}
    for field in ("owner_skill", "target_artifact"):
        if not str(target.get(field, "")).strip():
            issues.append(f"target_application.{field} is required")
    if not isinstance(record.get("failure_risks"), list) or not string_list(record.get("failure_risks")):
        issues.append("failure_risks must contain at least one concrete risk")

    return [f"reference analysis {analysis_id}: {issue}" for issue in issues]


def validate_project(project_dir: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    registry_path = project_dir / "01_assets" / "references" / "reference_analysis_registry.json"
    analyses: dict[str, dict] = {}
    if registry_path.exists():
        try:
            data = read_json(registry_path)
            records = data.get("analyses", []) if isinstance(data, dict) else []
            inherited_version = str(data.get("analysis_contract_version", "")).strip() if isinstance(data, dict) else ""
            if not isinstance(records, list):
                errors.append("reference analysis registry analyses must be a list")
                records = []
            for record in records:
                if isinstance(record, dict) and str(record.get("reference_analysis_id", "")).strip():
                    analysis_id = str(record["reference_analysis_id"]).strip()
                    if analysis_id in analyses:
                        errors.append(f"duplicate reference_analysis_id: {analysis_id}")
                        continue
                    analyses[analysis_id] = record
                    errors.extend(validate_analysis_contract(record, inherited_version))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"reference analysis registry is unreadable: {exc}")

    def require_approved(ids: list[str], label: str) -> None:
        if ids and not registry_path.exists():
            errors.append(f"{label} cites reference analysis but reference_analysis_registry.json is missing")
        for analysis_id in ids:
            record = analyses.get(analysis_id)
            if record is None:
                errors.append(f"{label} cites unknown reference_analysis_id: {analysis_id}")
            elif not approved(record):
                errors.append(f"{label} cites reference_analysis_id not human-approved: {analysis_id}")

    style_path = project_dir / "00_script" / "style_look_sound_bible.json"
    if style_path.exists():
        try:
            style = read_json(style_path)
            require_approved(string_list(style.get("approved_reference_analysis_ids")), "style_look_sound_bible.json")
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"style_look_sound_bible.json is unreadable: {exc}")
    for ir_path in sorted((project_dir / "02_shots").glob("shot_*/shot_ir.json")):
        try:
            ir = read_json(ir_path)
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{ir_path.relative_to(project_dir)} is unreadable: {exc}")
            continue
        camera = ir.get("camera", {})
        if isinstance(camera, dict):
            require_approved(string_list(camera.get("reference_analysis_ids")), str(ir_path.relative_to(project_dir)))
    if analyses and not any(approved(record) for record in analyses.values()):
        warnings.append("reference analysis registry has no human-approved analysis")
    return errors, warnings


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate reference analysis approval links")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()
    errors, warnings = validate_project(args.project_dir)
    print(json.dumps({"errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    raise SystemExit(1 if errors else 0)


if __name__ == "__main__":
    main()
