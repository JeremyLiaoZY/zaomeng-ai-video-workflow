#!/usr/bin/env python3

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def duration_from_shot_brief(shot_dir: Path) -> int:
    brief_path = shot_dir / "shot_brief.md"
    if not brief_path.exists():
        return 0
    match = re.search(r"(?m)^- (?:建议时长|Duration)[：:]\s*约?(\d+)", brief_path.read_text(encoding="utf-8"))
    return int(match.group(1)) if match else 0


def brief_line(shot_dir: Path, names: list[str]) -> str:
    brief_path = shot_dir / "shot_brief.md"
    if not brief_path.exists():
        return ""
    text = brief_path.read_text(encoding="utf-8")
    for name in names:
        match = re.search(rf"(?m)^- {re.escape(name)}[：:]\s*(.*)$", text)
        if match:
            return match.group(1).strip()
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the video packet for review.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    shot_root = project_dir / "02_shots"
    export_root = project_dir / "04_exports"
    video_packet_path = export_root / "video_packet.md"
    full_prompt_pack_path = export_root / "full_prompt_pack.md"
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    sequence_state_path = project_dir / "05_runtime" / "sequence_project_state.json"
    clip_contract_path = project_dir / "05_runtime" / "clip_contract.json"
    prompt_spec_path = project_dir / "05_runtime" / "prompt_spec.json"
    take_review_path = project_dir / "05_runtime" / "take_review.json"
    composition_packet_path = project_dir / "01_assets" / "composition_keyframe_packet.md"
    video_manifest_path = project_dir / "04_videos" / "video_manifest.json"
    sequence_enabled = False
    manifest = read_json(manifest_path)
    if manifest_path.exists():
        sequence_enabled = manifest.get("pipeline", {}).get("sequence_state_enabled", False)
    sequence_state = read_json(sequence_state_path) if sequence_enabled and sequence_state_path.exists() else {}
    clip_map = {
        clip.get("clip_id"): clip
        for clip in sequence_state.get("clips", [])
        if isinstance(clip, dict) and clip.get("clip_id")
    }

    shot_dirs = sorted(
        p for p in shot_root.iterdir()
        if p.is_dir() and p.name.startswith("shot_") and (p / "video_prompt_seedance.txt").exists()
    )
    seedance_prompts = [p / "video_prompt_seedance.txt" for p in shot_dirs]
    kling_prompts = [p / "video_prompt_kling.txt" for p in shot_dirs]
    video_manifest = read_json(video_manifest_path) if video_manifest_path.exists() else {"version": "2.0", "project_name": manifest.get("project_name", ""), "items": []}
    existing_items = {item.get("unit_id"): item for item in video_manifest.get("items", []) if isinstance(item, dict) and item.get("unit_id")}

    lines = [
        "# Video Packet",
        "",
        "## Packet Scope",
        "",
        f"- generation_unit_count: {len(shot_dirs)}",
        "- target_platform: Seedance 2.0 by default, Kling optional",
        "- review_state: ready_for_ai_review",
        "- render_ready: false until AI review and human review both pass",
        "",
        "## Prompt Index",
        "",
        "| Shot | Seedance Prompt | Kling Prompt | Sequence Relation | Opening Source | State Deps | Composition Deps |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]

    manifest_items = []
    for shot_dir, seedance_path, kling_path in zip(shot_dirs, seedance_prompts, kling_prompts):
        clip_id = shot_dir.name.replace("shot_", "clip_")
        clip = clip_map.get(clip_id, {})
        shot_manifest_path = shot_dir / "shot_manifest.json"
        shot_manifest = read_json(shot_manifest_path) if shot_manifest_path.exists() else {}
        manifest_inputs = shot_manifest.get("inputs", {}) if isinstance(shot_manifest, dict) else {}
        dependency_source = clip if clip else {"state_variant_dependencies": {
            "character_state_variants": manifest_inputs.get("character_state_variants", []),
            "location_state_variants": manifest_inputs.get("location_state_variants", []),
            "prop_state_variants": manifest_inputs.get("prop_state_variants", []),
        }, "composition_keyframe_dependencies": manifest_inputs.get("composition_keyframes", [])}
        state_dep_count = sum(len(dependency_source.get("state_variant_dependencies", {}).get(key, [])) for key in ("character_state_variants", "location_state_variants", "prop_state_variants"))
        composition_dep_count = len(dependency_source.get("composition_keyframe_dependencies", []))
        lines.append(
            f"| {shot_dir.name} | {shot_dir.name}/{seedance_path.name} | {shot_dir.name}/{kling_path.name} | {clip.get('generation_mode', 'n/a') if clip else 'n/a'} / {clip.get('transition_in', 'n/a') if clip else 'n/a'} | {clip.get('observed_start_state') and 'observed_end_state' or 'planned_start_state'} | {state_dep_count} | {composition_dep_count} |"
        )
        unit_id = shot_dir.name.replace("shot_", "P")
        prompt_hash = hashlib.sha256(seedance_path.read_bytes()).hexdigest() if seedance_path.exists() else ""
        duration_seconds = duration_from_shot_brief(shot_dir)
        internal_shot_count = int(
            shot_manifest.get("internal_shot_count")
            or brief_line(shot_dir, ["内部镜头数", "Internal shot count"])
            or len(re.findall(r"(?m)^镜头\s*\d+[：:]", seedance_path.read_text(encoding="utf-8")))
            or 1
        )
        duration_source = (
            shot_manifest.get("duration_source")
            or brief_line(shot_dir, ["时长来源", "Duration source"])
            or "ai_director"
        )
        planned_item = {
                "unit_id": shot_dir.name.replace("shot_", "P"),
                "creation_mode": "all_reference" if internal_shot_count > 1 else "single_image",
                "prompt_source": f"02_shots/{shot_dir.name}/{seedance_path.name}",
                "image_refs": [],
                "audio_refs": [],
                "target_model": "seedance_2_0",
                "duration_seconds": duration_seconds,
                "duration_source": duration_source,
                "internal_shot_count": internal_shot_count,
                "output_path": f"04_videos/video-{shot_dir.name.replace('shot_', 'P')}.mp4",
                "status": "planned",
                "submit_id": "",
                "reason_if_blocked": "",
                "prompt_sha256": prompt_hash,
                "generation_run_id": None,
                "accepted_take_id": None,
                "review_route": "pending",
            }
        existing = existing_items.get(unit_id)
        if existing:
            planned_item.update(existing)
            planned_item["prompt_source"] = f"02_shots/{shot_dir.name}/{seedance_path.name}"
            if existing.get("prompt_sha256") and existing.get("prompt_sha256") != prompt_hash and existing.get("status") in {"submitted", "generated", "needs_review", "accepted", "approved"}:
                planned_item["previous_status"] = existing.get("status")
                planned_item["status"] = "stale"
                planned_item["reason_if_blocked"] = "prompt changed after generation; regenerate and review"
            planned_item["prompt_sha256"] = prompt_hash
            planned_item["duration_seconds"] = duration_seconds
            planned_item["duration_source"] = duration_source
            planned_item["internal_shot_count"] = internal_shot_count
        manifest_items.append(planned_item)

    lines.extend(
        [
            "",
        "## Delivery Notes",
        "",
        f"- merged_prompt_pack: {full_prompt_pack_path}",
        f"- video_manifest: {video_manifest_path}",
        "- ai_review_required: yes",
        "- human_review_required: yes",
        "- prompt_lint_required: yes",
        f"- sequence_runtime_checks: {'sequence_project_state_check + continuity_chain_check' if sequence_enabled else '[not enabled]'}",
        f"- sequence_state_enabled: {'yes' if sequence_enabled else 'no'}",
        f"- sequence_project_state: {sequence_state_path.name if sequence_enabled else '[not enabled]'}",
        f"- current_clip_contract: {clip_contract_path.name if sequence_enabled else '[not enabled]'}",
        f"- current_prompt_spec: {prompt_spec_path.name if sequence_enabled else '[not enabled]'}",
        f"- current_take_review: {take_review_path.name if sequence_enabled else '[not enabled]'}",
        f"- composition_keyframe_packet: {composition_packet_path.name if composition_packet_path.exists() else '[missing]'}",
        ]
    )

    video_packet_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    merged = ["# Full Prompt Pack", ""]
    for shot_dir, seedance_path in zip(shot_dirs, seedance_prompts):
        merged.append(f"## {shot_dir.name}")
        merged.append("")
        if seedance_path.exists():
            merged.append(seedance_path.read_text(encoding="utf-8").rstrip())
        else:
            merged.append("[待补 prompt]")
        merged.append("")
    full_prompt_pack_path.write_text("\n".join(merged).rstrip() + "\n", encoding="utf-8")

    video_manifest["project_name"] = manifest.get("project_name", "")
    video_manifest["version"] = "2.0"
    video_manifest["items"] = manifest_items
    write_json(video_manifest_path, video_manifest)

    manifest["current_stage"] = "video_delivery_packet_ready"
    manifest["status"] = "planning"
    write_json(manifest_path, manifest)

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Video Packet Prepared\n\n"
            f"- Video packet: {video_packet_path}\n"
            f"- Generation unit count: {len(shot_dirs)}\n"
            f"- Video manifest: {video_manifest_path}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "video_packet_path": str(video_packet_path),
                "full_prompt_pack_path": str(full_prompt_pack_path),
                "video_manifest_path": str(video_manifest_path),
                "generation_unit_count": len(shot_dirs),
                "current_stage": "video_delivery_packet_ready",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
