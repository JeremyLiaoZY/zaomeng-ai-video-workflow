from __future__ import annotations

import json
from pathlib import Path
from typing import Any


MAX_BLOCKING_MAP_BYTES = 1_000_000
ALLOWED_STATUSES = {"draft", "review", "approved", "locked"}
ALLOWED_HUMAN_STATUSES = {"pending", "approved", "rejected"}


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _valid_point(value: object) -> bool:
    return (
        isinstance(value, dict)
        and _is_number(value.get("x"))
        and _is_number(value.get("y"))
        and 0 <= float(value["x"]) <= 100
        and 0 <= float(value["y"]) <= 100
    )


def validate_scene_blocking_map(payload: object) -> list[str]:
    """Return deterministic structural and cross-reference issues."""
    if not isinstance(payload, dict):
        return ["ROOT_NOT_OBJECT"]

    issues: list[str] = []
    for key in (
        "blocking_map_id",
        "scene_asset_id",
        "title",
        "text_diagram",
    ):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            issues.append(f"MISSING_{key.upper()}")
    if payload.get("schema_version") != "1.0":
        issues.append("UNSUPPORTED_SCHEMA_VERSION")
    revision = payload.get("revision")
    if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
        issues.append("INVALID_REVISION")
    status = payload.get("status")
    if status not in ALLOWED_STATUSES:
        issues.append("INVALID_STATUS")

    coordinate_system = payload.get("coordinate_system")
    if not isinstance(coordinate_system, dict) or coordinate_system.get("mode") != "relative_top_down":
        issues.append("INVALID_COORDINATE_SYSTEM")

    collections: dict[str, list[dict[str, Any]]] = {}
    for key in ("zones", "anchors", "subjects", "paths", "shot_overrides"):
        raw = payload.get(key)
        if not isinstance(raw, list):
            issues.append(f"{key.upper()}_NOT_ARRAY")
            collections[key] = []
        else:
            if any(not isinstance(item, dict) for item in raw):
                issues.append(f"{key.upper()}_ITEM_NOT_OBJECT")
            collections[key] = [item for item in raw if isinstance(item, dict)]

    if not collections["zones"]:
        issues.append("ZONES_EMPTY")
    if not collections["subjects"]:
        issues.append("SUBJECTS_EMPTY")

    id_specs = (
        ("zones", "zone_id"),
        ("anchors", "anchor_id"),
        ("subjects", "subject_id"),
        ("paths", "path_id"),
    )
    ids_by_collection: dict[str, set[str]] = {}
    for collection_name, id_key in id_specs:
        ids: list[str] = [
            str(item.get(id_key) or "").strip()
            for item in collections[collection_name]
        ]
        if any(not item_id for item_id in ids):
            issues.append(f"{collection_name.upper()}_MISSING_ID")
        nonempty_ids = [item_id for item_id in ids if item_id]
        if len(nonempty_ids) != len(set(nonempty_ids)):
            issues.append(f"{collection_name.upper()}_DUPLICATE_ID")
        ids_by_collection[collection_name] = set(nonempty_ids)

    for zone in collections["zones"]:
        if not all(_is_number(zone.get(key)) for key in ("x", "y", "width", "height")):
            issues.append(f"ZONE_INVALID_GEOMETRY:{zone.get('zone_id', '')}")
            continue
        x, y = float(zone["x"]), float(zone["y"])
        width, height = float(zone["width"]), float(zone["height"])
        if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 100 or y + height > 100:
            issues.append(f"ZONE_OUT_OF_BOUNDS:{zone.get('zone_id', '')}")

    for anchor in collections["anchors"]:
        if not _valid_point(anchor):
            issues.append(f"ANCHOR_OUT_OF_BOUNDS:{anchor.get('anchor_id', '')}")

    for subject in collections["subjects"]:
        subject_id = str(subject.get("subject_id") or "")
        if not _valid_point(subject):
            issues.append(f"SUBJECT_OUT_OF_BOUNDS:{subject_id}")
        if str(subject.get("zone_id") or "") not in ids_by_collection["zones"]:
            issues.append(f"SUBJECT_UNKNOWN_ZONE:{subject_id}")
        count = subject.get("count")
        if not isinstance(count, int) or isinstance(count, bool) or count < 1:
            issues.append(f"SUBJECT_INVALID_COUNT:{subject_id}")

    for path in collections["paths"]:
        path_id = str(path.get("path_id") or "")
        subject_ids = path.get("subject_ids")
        if not isinstance(subject_ids, list) or not subject_ids:
            issues.append(f"PATH_WITHOUT_SUBJECT:{path_id}")
        else:
            for subject_id in subject_ids:
                if str(subject_id) not in ids_by_collection["subjects"]:
                    issues.append(f"PATH_UNKNOWN_SUBJECT:{path_id}:{subject_id}")
        points = path.get("points")
        if not isinstance(points, list) or len(points) < 2 or any(not _valid_point(point) for point in points):
            issues.append(f"PATH_INVALID_POINTS:{path_id}")

    no_cross_zones = payload.get("no_cross_zones")
    if not isinstance(no_cross_zones, list):
        issues.append("NO_CROSS_ZONES_NOT_ARRAY")
    else:
        for zone_id in no_cross_zones:
            if str(zone_id) not in ids_by_collection["zones"]:
                issues.append(f"NO_CROSS_UNKNOWN_ZONE:{zone_id}")

    for override in collections["shot_overrides"]:
        shot_id = str(override.get("shot_id") or "")
        if not shot_id:
            issues.append("SHOT_OVERRIDE_MISSING_ID")
        for path_id in override.get("path_ids") or []:
            if str(path_id) not in ids_by_collection["paths"]:
                issues.append(f"SHOT_OVERRIDE_UNKNOWN_PATH:{shot_id}:{path_id}")

    approval = payload.get("approval")
    if not isinstance(approval, dict):
        issues.append("APPROVAL_NOT_OBJECT")
    else:
        human_status = approval.get("human_status")
        if human_status not in ALLOWED_HUMAN_STATUSES:
            issues.append("INVALID_HUMAN_STATUS")
        reviewed_revision = approval.get("reviewed_revision")
        if status in {"approved", "locked"} and (
            human_status != "approved" or reviewed_revision != revision
        ):
            issues.append("APPROVAL_REVISION_MISMATCH")

    return sorted(set(issues))


def _safe_project_path(project_dir: Path, raw_path: object) -> tuple[str, Path | None]:
    relative = str(raw_path or "").strip().replace("\\", "/")
    if not relative:
        return "", None
    candidate = (project_dir / relative).resolve()
    try:
        relative_path = candidate.relative_to(project_dir.resolve()).as_posix()
    except ValueError:
        return "", None
    return relative_path, candidate


def load_scene_blocking_maps(project_dir: Path, library: object) -> dict:
    """Load manifest-declared and conventional blocking maps without mutating files."""
    candidate_paths: dict[str, Path] = {}
    errors: list[dict[str, str]] = []

    if isinstance(library, dict):
        for location in library.get("locations") or []:
            if not isinstance(location, dict) or not location.get("blocking_map_path"):
                continue
            relative, candidate = _safe_project_path(project_dir, location["blocking_map_path"])
            if not candidate:
                errors.append({
                    "path": str(location["blocking_map_path"]),
                    "code": "PATH_OUTSIDE_PROJECT",
                })
            elif candidate.suffix.lower() != ".json":
                errors.append({"path": relative, "code": "BLOCKING_MAP_NOT_JSON"})
            else:
                candidate_paths[relative] = candidate

    location_dir = project_dir / "01_assets" / "locations"
    if location_dir.is_dir():
        for candidate in sorted(location_dir.glob("*_blocking_map.json")):
            relative, safe_candidate = _safe_project_path(project_dir, candidate.relative_to(project_dir))
            if safe_candidate:
                candidate_paths[relative] = safe_candidate
        nested_dir = location_dir / "blocking_maps"
        if nested_dir.is_dir():
            for candidate in sorted(nested_dir.glob("*.json")):
                relative, safe_candidate = _safe_project_path(project_dir, candidate.relative_to(project_dir))
                if safe_candidate:
                    candidate_paths[relative] = safe_candidate

    items: list[dict] = []
    seen_ids: set[str] = set()
    for relative, candidate in sorted(candidate_paths.items()):
        if not candidate.is_file():
            errors.append({"path": relative, "code": "FILE_NOT_FOUND"})
            continue
        if candidate.stat().st_size > MAX_BLOCKING_MAP_BYTES:
            errors.append({"path": relative, "code": "FILE_TOO_LARGE"})
            continue
        try:
            payload = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            errors.append({"path": relative, "code": "INVALID_JSON"})
            continue
        if not isinstance(payload, dict):
            errors.append({"path": relative, "code": "ROOT_NOT_OBJECT"})
            continue
        issues = validate_scene_blocking_map(payload)
        map_id = str(payload.get("blocking_map_id") or "")
        if map_id and map_id in seen_ids:
            issues = sorted(set([*issues, "DUPLICATE_BLOCKING_MAP_ID"]))
        if map_id:
            seen_ids.add(map_id)
        item = dict(payload)
        item["source_path"] = relative
        item["valid"] = not issues
        item["validation_issues"] = issues
        items.append(item)

    return {"items": items, "errors": errors}
