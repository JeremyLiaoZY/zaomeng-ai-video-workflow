#!/usr/bin/env python3
"""Register and review real image assets without inventing media evidence."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

try:
    from .generation_run_check import load_records
    from .review_gate_state import gate_blockers
except ImportError:
    from generation_run_check import load_records
    from review_gate_state import gate_blockers


EVIDENCE_READY = {"generated", "needs_review", "approved"}
RENDERABLE_FROM = {"planned", "rejected", "stale"}


class AssetRenderError(ValueError):
    pass


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve_project_path(project_dir: Path, value: object) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise AssetRenderError("manifest output path is empty")
    candidate = Path(value)
    resolved = candidate.resolve() if candidate.is_absolute() else (project_dir / candidate).resolve()
    try:
        resolved.relative_to(project_dir.resolve())
    except ValueError as exc:
        raise AssetRenderError(f"path escapes project directory: {value}") from exc
    return resolved


def flatten_items(manifest: dict) -> list[dict]:
    return [item for wave in manifest.get("waves", []) for item in wave.get("items", []) if isinstance(item, dict)]


def find_item(manifest: dict, asset_id: str) -> dict:
    matches = [item for item in flatten_items(manifest) if item.get("asset_id") == asset_id]
    if len(matches) != 1:
        raise AssetRenderError(f"asset_id must match exactly one render item: {asset_id}")
    return matches[0]


def ensure_asset_gate(project_dir: Path) -> dict:
    project_manifest = read_json(project_dir / "05_runtime" / "project_manifest.json")
    gate = project_manifest.get("review_gates", {}).get("asset_packet", {})
    blockers = gate_blockers(gate, "asset_packet")
    if blockers:
        raise AssetRenderError(
            "asset_packet requires current validation, independent semantic AI review, and human approval "
            f"before render registration: {', '.join(blockers)}"
        )
    return project_manifest


def find_generation_run(project_dir: Path, run_id: str, asset_id: str, output_path: Path) -> dict:
    ledger = project_dir / "05_runtime" / "generation_runs.jsonl"
    if not ledger.exists():
        raise AssetRenderError("generation_runs.jsonl is missing")
    records = [record for record in load_records(ledger) if record.get("run_id") == run_id]
    if len(records) != 1:
        raise AssetRenderError(f"generation run must resolve exactly once: {run_id}")
    record = records[0]
    if record.get("is_synthetic_fixture"):
        raise AssetRenderError("synthetic generation run cannot register a real asset")
    if record.get("result_status") not in {"generated", "reviewed", "accepted"}:
        raise AssetRenderError("generation run has no generated media result")
    if str(record.get("clip_id")) not in {asset_id, f"asset:{asset_id}"}:
        raise AssetRenderError(f"generation run is bound to a different unit: {record.get('clip_id')}")
    record_output = resolve_project_path(project_dir, record.get("output_path"))
    if record_output != output_path:
        raise AssetRenderError("generation run output does not match render manifest output")
    return record


def update_manifest_status(manifest: dict) -> None:
    statuses = [item.get("status", "planned") for item in flatten_items(manifest)]
    if statuses and all(status == "approved" for status in statuses):
        manifest["status"] = "complete"
    elif any(status == "needs_review" for status in statuses):
        manifest["status"] = "reviewing"
    elif any(status == "generated" for status in statuses):
        manifest["status"] = "running"
    elif any(status == "blocked" for status in statuses):
        manifest["status"] = "blocked"
    else:
        manifest["status"] = "planned"


def register_asset(project_dir: Path, asset_id: str, run_id: str) -> dict:
    project_dir = project_dir.resolve()
    ensure_asset_gate(project_dir)
    render_path = project_dir / "01_assets" / "render_manifest.json"
    manifest = read_json(render_path)
    item = find_item(manifest, asset_id)
    if item.get("status", "planned") not in RENDERABLE_FROM:
        raise AssetRenderError(f"asset cannot be registered from status {item.get('status')}")

    item_map = {candidate.get("asset_id"): candidate for candidate in flatten_items(manifest)}
    for dependency in item.get("references", []):
        dependency_item = item_map.get(dependency)
        if dependency_item is None:
            raise AssetRenderError(f"unknown render dependency: {dependency}")
        if dependency_item.get("status") not in EVIDENCE_READY:
            raise AssetRenderError(f"dependency has no generated evidence yet: {dependency}")

    prompt_path = resolve_project_path(project_dir, item.get("prompt_source"))
    if not prompt_path.is_file() or prompt_path.stat().st_size <= 0:
        raise AssetRenderError(f"prompt source missing or empty: {item.get('prompt_source')}")
    output_path = resolve_project_path(project_dir, item.get("output_path"))
    if not output_path.is_file() or output_path.stat().st_size <= 0:
        raise AssetRenderError(f"real non-empty asset output is required: {item.get('output_path')}")
    find_generation_run(project_dir, run_id, asset_id, output_path)

    timestamp = datetime.now(timezone.utc).isoformat()
    item["status"] = "needs_review"
    item["generation_run_id"] = run_id
    item["generated_at"] = timestamp
    item["reviewed_by"] = ""
    item["reason_if_blocked"] = ""
    update_manifest_status(manifest)
    write_json(render_path, manifest)
    append_log(project_dir, "Asset Render Registered", asset_id, f"run_id: {run_id}\n- status: needs_review")
    return {"ok": True, "asset_id": asset_id, "status": "needs_review", "output_path": str(output_path)}


def review_asset(project_dir: Path, asset_id: str, verdict: str, reviewer: str, note: str) -> dict:
    project_dir = project_dir.resolve()
    ensure_asset_gate(project_dir)
    if not reviewer.strip():
        raise AssetRenderError("reviewer is required")
    if verdict == "reject" and not note.strip():
        raise AssetRenderError("a rejection note is required")
    render_path = project_dir / "01_assets" / "render_manifest.json"
    manifest = read_json(render_path)
    item = find_item(manifest, asset_id)
    if item.get("status") != "needs_review":
        raise AssetRenderError(f"asset review requires needs_review status, got {item.get('status')}")
    output_path = resolve_project_path(project_dir, item.get("output_path"))
    if not output_path.is_file() or output_path.stat().st_size <= 0:
        raise AssetRenderError("asset review requires real non-empty media evidence")

    timestamp = datetime.now(timezone.utc).isoformat()
    item["status"] = "approved" if verdict == "approve" else "rejected"
    item["reviewed_by"] = reviewer
    item["reviewed_at"] = timestamp
    item["review_note"] = note
    item["reason_if_blocked"] = "" if verdict == "approve" else note
    update_manifest_status(manifest)
    write_json(render_path, manifest)
    append_log(project_dir, "Asset Review", asset_id, f"verdict: {verdict}\n- reviewer: {reviewer}\n- note: {note}")
    return {"ok": True, "asset_id": asset_id, "status": item["status"], "manifest_status": manifest["status"]}


def append_log(project_dir: Path, heading: str, asset_id: str, detail: str) -> None:
    log_path = project_dir / "05_runtime" / "run_log.md"
    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"\n## {heading}\n\n- asset_id: {asset_id}\n- {detail}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Register or review a real rendered image asset.")
    parser.add_argument("project_dir", type=Path)
    subparsers = parser.add_subparsers(dest="command", required=True)
    register = subparsers.add_parser("register")
    register.add_argument("--asset-id", required=True)
    register.add_argument("--run-id", required=True)
    review = subparsers.add_parser("review")
    review.add_argument("--asset-id", required=True)
    review.add_argument("--verdict", choices=["approve", "reject"], required=True)
    review.add_argument("--reviewer", required=True)
    review.add_argument("--note", default="")
    args = parser.parse_args()
    try:
        if args.command == "register":
            result = register_asset(args.project_dir, args.asset_id, args.run_id)
        else:
            result = review_asset(args.project_dir, args.asset_id, args.verdict, args.reviewer, args.note)
    except (AssetRenderError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
