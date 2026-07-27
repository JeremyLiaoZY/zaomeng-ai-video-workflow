#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def has_story_packet(project_dir: Path) -> bool:
    return (project_dir / "00_script" / "script.md").exists() and (
        (project_dir / "00_script" / "beat_breakdown.md").exists()
        or (project_dir / "00_script" / "story_packet.md").exists()
    )


def has_asset_packet(project_dir: Path) -> bool:
    required = [
        project_dir / "01_assets" / "asset_library_manifest.json",
        project_dir / "01_assets" / "reference-index.md",
        project_dir / "01_assets" / "character-prompts.md",
        project_dir / "01_assets" / "scene-prompts.md",
        project_dir / "01_assets" / "prop-prompts.md",
        project_dir / "01_assets" / "palette-prompts.md",
    ]
    return all(path.exists() for path in required)


def has_shot_keyframe_packet(project_dir: Path) -> bool:
    shot_packet = project_dir / "02_shots" / "shot_packet.md"
    keyframe_packet = project_dir / "02_shots" / "keyframe_packet.md"
    if not (shot_packet.exists() and keyframe_packet.exists()):
        return False
    shot_dirs = sorted(p for p in (project_dir / "02_shots").glob("shot_*") if p.is_dir())
    if not shot_dirs:
        return False
    for shot_dir in shot_dirs:
        required = [
            shot_dir / "shot_brief.md",
            shot_dir / "first_frame_prompt.txt",
            shot_dir / "last_frame_prompt.txt",
            shot_dir / "video_prompt_seedance.txt",
            shot_dir / "voice_direction.md",
            shot_dir / "continuity_state.json",
        ]
        if not all(path.exists() for path in required):
            return False
    return True


def has_video_delivery_packet(project_dir: Path) -> bool:
    required = [
        project_dir / "04_exports" / "video_packet.md",
        project_dir / "04_exports" / "full_prompt_pack.md",
        project_dir / "04_videos" / "video_manifest.json",
        project_dir / "06_delivery" / "delivery_checklist.md",
    ]
    return all(path.exists() for path in required)


def backfill_gate(gate: dict, should_mark: bool) -> None:
    if not should_mark:
        return
    if gate.get("ai_review", "pending") == "pending":
        gate["ai_review"] = "backfilled"
    if gate.get("human_review", "pending") == "pending":
        gate["human_review"] = "backfilled"


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill historical packet progress for migrated legacy project packages.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    manifest = read_json(manifest_path)

    review_gates = manifest.setdefault("review_gates", {})
    review_gates.setdefault("story_packet", {"ai_review": "pending", "human_review": "pending"})
    review_gates.setdefault("asset_packet", {"ai_review": "pending", "human_review": "pending"})
    review_gates.setdefault("shot_keyframe_packet", {"ai_review": "pending", "human_review": "pending"})
    review_gates.setdefault("video_delivery_packet", {"ai_review": "pending", "human_review": "pending"})

    story_ready = has_story_packet(project_dir)
    asset_ready = has_asset_packet(project_dir)
    shot_ready = has_shot_keyframe_packet(project_dir)
    video_ready = has_video_delivery_packet(project_dir)

    backfill_gate(review_gates["story_packet"], story_ready)
    backfill_gate(review_gates["asset_packet"], asset_ready)
    backfill_gate(review_gates["shot_keyframe_packet"], shot_ready)
    # Do not backfill video_delivery_packet approval, because final gate should still be explicitly reviewed.
    if video_ready and review_gates["video_delivery_packet"].get("ai_review", "pending") == "pending":
        review_gates["video_delivery_packet"]["ai_review"] = "pending"

    write_json(manifest_path, manifest)

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Review History Backfilled\n\n"
            f"- story_packet: {'yes' if story_ready else 'no'}\n"
            f"- asset_packet: {'yes' if asset_ready else 'no'}\n"
            f"- shot_keyframe_packet: {'yes' if shot_ready else 'no'}\n"
            f"- video_delivery_packet_artifacts_present: {'yes' if video_ready else 'no'}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "project_dir": str(project_dir),
                "story_ready": story_ready,
                "asset_ready": asset_ready,
                "shot_keyframe_ready": shot_ready,
                "video_delivery_artifacts_present": video_ready,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
