#!/usr/bin/env python3
"""Record an already-completed independent semantic AI packet review.

This command does not run an AI reviewer. It only verifies and registers a
structured review record produced by an independent reviewer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from review_gate_state import normalize_gate


PACKETS = {
    "story_packet",
    "asset_packet",
    "shot_keyframe_packet",
    "video_delivery_packet",
    "final_edit_packet",
    "audio_post_packet",
}
PASS_VERDICTS = {"pass", "passed", "approved"}
FAIL_VERDICTS = {"fail", "failed", "rejected", "blocked"}


def read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"JSON object required: {path}")
    return data


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def validate_record(record: dict, packet_type: str) -> tuple[str, str, str, str]:
    if record.get("review_kind") != "semantic_ai_review":
        raise ValueError("review record must declare review_kind=semantic_ai_review")
    if record.get("packet_type") != packet_type:
        raise ValueError("review record packet_type does not match the requested gate")
    if record.get("reviewer_role") != "independent_reviewer":
        raise ValueError("review record must declare reviewer_role=independent_reviewer")
    reviewer = str(record.get("reviewer") or "").strip()
    producer = str(record.get("producer") or "").strip()
    summary = str(record.get("summary") or "").strip()
    if not reviewer or not producer or not summary:
        raise ValueError("review record requires non-empty reviewer, producer, and summary")
    if reviewer == producer:
        raise ValueError("packet producer cannot register as the independent semantic reviewer")
    verdict = str(record.get("verdict") or "").strip().lower()
    if verdict in PASS_VERDICTS:
        return "passed", reviewer, producer, summary
    if verdict in FAIL_VERDICTS:
        return "failed", reviewer, producer, summary
    raise ValueError("semantic review verdict must be passed or failed")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Register an independent semantic AI review record after deterministic validation."
    )
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("packet_type", choices=sorted(PACKETS))
    parser.add_argument("--record", type=Path, required=True, help="Structured semantic review JSON inside the project.")
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    record_path = args.record.resolve()
    try:
        record_relative = record_path.relative_to(project_dir).as_posix()
    except ValueError as exc:
        raise SystemExit("Semantic review evidence must be stored inside the project directory.") from exc
    if not record_path.is_file() or record_path.stat().st_size <= 0:
        raise SystemExit(f"Semantic review record is missing or empty: {record_path}")

    record = read_json(record_path)
    semantic_status, reviewer, producer, summary = validate_record(record, args.packet_type)
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    manifest = read_json(manifest_path)
    gate = manifest.setdefault("review_gates", {}).setdefault(args.packet_type, {})
    state = normalize_gate(gate)
    if state["validation_pass"] != "passed":
        raise SystemExit(
            f"Cannot record semantic review before validation_pass=passed for {args.packet_type}."
        )

    timestamp = datetime.now(timezone.utc).isoformat()
    gate["semantic_ai_review"] = semantic_status
    gate["ai_review"] = "approved" if semantic_status == "passed" else "rework_required"
    gate["human_review"] = "pending" if semantic_status == "passed" else "blocked"
    gate["semantic_review_evidence"] = {
        "path": record_relative,
        "sha256": hashlib.sha256(record_path.read_bytes()).hexdigest(),
        "reviewer": reviewer,
        "producer": producer,
        "recorded_at": timestamp,
    }
    if semantic_status == "passed":
        gate.pop("stale_reason", None)
        manifest["status"] = "ready_for_human_review"
        manifest["current_stage"] = f"semantic_review:{args.packet_type}:pass"
        if args.packet_type in {"video_delivery_packet", "final_edit_packet"}:
            manifest.setdefault("delivery", {})["status"] = "awaiting_human_review"
    else:
        manifest["status"] = "rework_required"
        manifest["current_stage"] = f"semantic_review:{args.packet_type}:fail"
        if args.packet_type in {"video_delivery_packet", "final_edit_packet"}:
            manifest.setdefault("delivery", {})["status"] = "blocked"

    manifest.setdefault("review_history", []).append(
        {
            "event": "semantic_ai_review_recorded",
            "gate": args.packet_type,
            "status": semantic_status,
            "reviewer": reviewer,
            "producer": producer,
            "summary": summary,
            "record_path": record_relative,
            "recorded_at": timestamp,
        }
    )
    write_json(manifest_path, manifest)
    print(
        json.dumps(
            {
                "ok": semantic_status == "passed",
                "packet_type": args.packet_type,
                "semantic_ai_review": semantic_status,
                "reviewer": reviewer,
                "record": record_relative,
                "next_step": "human_review" if semantic_status == "passed" else "targeted_rework",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if semantic_status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
