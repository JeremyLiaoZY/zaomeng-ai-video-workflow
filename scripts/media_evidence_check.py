#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from .generation_run_check import load_records, validate as validate_generation_runs
except ImportError:
    from generation_run_check import load_records, validate as validate_generation_runs


EVIDENCE_STATUSES = {"generated", "needs_review", "reviewed", "approved", "accepted"}
ACCEPTED_STATUSES = {"approved", "accepted"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_project_path(project_dir: Path, value: object) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = Path(value)
    resolved = candidate.resolve() if candidate.is_absolute() else (project_dir / candidate).resolve()
    try:
        resolved.relative_to(project_dir.resolve())
    except ValueError as exc:
        raise ValueError(f"path escapes project directory: {value}") from exc
    return resolved


def manifest_items(data: dict) -> list[dict]:
    items = [item for item in data.get("items", []) if isinstance(item, dict)]
    for wave in data.get("waves", []):
        if isinstance(wave, dict):
            items.extend(item for item in wave.get("items", []) if isinstance(item, dict))
    return items


def validate_manifest(project_dir: Path, rel_path: str, kind: str, require_accepted: bool = False) -> list[str]:
    path = project_dir / rel_path
    if not path.exists():
        return [f"{kind}_manifest_missing:{rel_path}"]
    try:
        data = read_json(path)
    except Exception as exc:
        return [f"{kind}_manifest_unreadable:{exc}"]
    issues: list[str] = []
    items = manifest_items(data)
    # A general evidence audit validates claims that already exist. An empty
    # future-stage manifest is legitimate before that production stage starts.
    # Finished-media/accepted gates opt into non-empty enforcement below.
    if not items and require_accepted:
        issues.append(f"{kind}_manifest_has_no_items")
    for index, item in enumerate(items, start=1):
        status = str(item.get("status", "planned"))
        item_id = str(item.get("unit_id") or item.get("asset_id") or item.get("audio_id") or index)
        if status in EVIDENCE_STATUSES:
            try:
                output = resolve_project_path(project_dir, item.get("output_path"))
            except ValueError as exc:
                issues.append(f"{kind}:{item_id}:{exc}")
                output = None
            if output is None or not output.is_file() or output.stat().st_size <= 0:
                issues.append(f"{kind}:{item_id}:{status}_without_nonempty_output")
        if kind == "video" and status in ACCEPTED_STATUSES:
            if not item.get("generation_run_id"):
                issues.append(f"video:{item_id}:accepted_without_generation_run_id")
            if not item.get("accepted_take_id"):
                issues.append(f"video:{item_id}:accepted_without_take_id")
        if require_accepted and status not in ACCEPTED_STATUSES:
            issues.append(f"{kind}:{item_id}:status_{status}_not_accepted")
    return issues


def validate_project(project_dir: Path, require_assets: bool = False, require_videos: bool = False) -> list[str]:
    project_dir = project_dir.resolve()
    issues: list[str] = []
    issues.extend(validate_manifest(project_dir, "01_assets/render_manifest.json", "asset", require_assets))
    issues.extend(validate_manifest(project_dir, "03_audio/audio_manifest.json", "audio", False))
    issues.extend(validate_manifest(project_dir, "04_videos/video_manifest.json", "video", require_videos))
    ledger = project_dir / "05_runtime" / "generation_runs.jsonl"
    # Planning / render-handoff QC checks the active manifests, not every
    # historical retry ever recorded in the ledger. Archived candidates can
    # remain auditable without blocking a prompt-only package. A finished
    # media gate still validates the full ledger before delivery.
    if ledger.exists() and (require_assets or require_videos):
        try:
            issues.extend(f"generation_run:{item}" for item in validate_generation_runs(load_records(ledger), project_dir))
        except ValueError as exc:
            issues.append(f"generation_run:{exc}")
    elif require_videos:
        issues.append("generation_runs_missing_for_finished_media")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate that generated/accepted manifest states have real in-project media evidence.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--require-assets-accepted", action="store_true")
    parser.add_argument("--require-videos-accepted", action="store_true")
    args = parser.parse_args()
    issues = validate_project(args.project_dir, args.require_assets_accepted, args.require_videos_accepted)
    if issues:
        print("Media evidence errors:")
        for issue in issues:
            print(f"- {issue}")
        return 1
    print("Media evidence check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
