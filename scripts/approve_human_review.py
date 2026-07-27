#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from review_gate_state import normalize_gate


NEXT_PACKET = {
    "story_packet": "asset_packet",
    "asset_packet": "shot_keyframe_packet",
    "shot_keyframe_packet": "video_delivery_packet",
    "video_delivery_packet": "delivery_complete",
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def record_human_approval(manifest: dict, packet_type: str, reviewer: str, note: str) -> None:
    manifest.setdefault("review_history", []).append(
        {
            "event": "human_review_approved",
            "gate": packet_type,
            "reviewer": reviewer,
            "note": note,
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "next_packet": NEXT_PACKET[packet_type],
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Approve a packet after human review.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("packet_type", choices=sorted(NEXT_PACKET))
    parser.add_argument("--reviewer", default="user")
    parser.add_argument("--note", default="human review approved")
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    review_path = project_dir / "05_runtime" / "human_review.md"
    manifest = read_json(manifest_path)

    packet_state = manifest.setdefault("review_gates", {}).setdefault(args.packet_type, {})
    gate_state = normalize_gate(packet_state)
    if gate_state["validation_pass"] != "passed":
        raise SystemExit(f"Cannot approve human review before validation passes for {args.packet_type}.")
    if gate_state["semantic_ai_review"] != "passed":
        raise SystemExit(
            f"Cannot approve human review before independent semantic AI review passes for {args.packet_type}."
        )
    packet_state["validation_pass"] = "passed"
    packet_state["semantic_ai_review"] = "passed"
    packet_state["ai_review"] = "approved"
    packet_state["human_review"] = "approved"
    record_human_approval(manifest, args.packet_type, args.reviewer, args.note)
    if args.packet_type == "video_delivery_packet":
        manifest["status"] = "ready_to_render"
        manifest.setdefault("delivery", {})["status"] = "ready_to_render"
    else:
        manifest["status"] = "approved"
    manifest["current_stage"] = f"human_review:{args.packet_type}:approved"
    write_json(manifest_path, manifest)

    review_path.write_text(
        "# Human Review Record\n\n"
        f"## Packet\n\n- packet_type: {args.packet_type}\n- packet_path:\n\n"
        "## Human Verdict\n\n"
        "- status: approved\n"
        f"- reviewer: {args.reviewer}\n"
        f"- decision_note: {args.note}\n"
        "- blocking_note:\n\n"
        "## Next Action\n\n"
        f"- approved_next_packet: {NEXT_PACKET[args.packet_type]}\n"
        "- approved_next_skill:\n",
        encoding="utf-8",
    )

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Human Review\n\n"
            f"- Packet: {args.packet_type}\n"
            "- Status: approved\n"
            f"- Reviewer: {args.reviewer}\n"
            f"- Note: {args.note}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "packet_type": args.packet_type,
                "next_packet": NEXT_PACKET[args.packet_type],
                "human_review_record": str(review_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
