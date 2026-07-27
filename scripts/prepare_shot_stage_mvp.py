#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare shot and keyframe packets for review.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    shot_root = project_dir / "02_shots"
    shot_dirs = sorted([p for p in shot_root.iterdir() if p.is_dir() and p.name.startswith("shot_")])

    shot_packet_path = shot_root / "shot_packet.md"
    keyframe_packet_path = shot_root / "keyframe_packet.md"
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    sequence_state_path = project_dir / "05_runtime" / "sequence_project_state.json"
    clip_contract_path = project_dir / "05_runtime" / "clip_contract.json"
    prompt_spec_path = project_dir / "05_runtime" / "prompt_spec.json"
    take_review_path = project_dir / "05_runtime" / "take_review.json"
    sequence_enabled = False
    aspect_ratio = ""
    if manifest_path.exists():
        project_manifest = read_json(manifest_path)
        sequence_enabled = project_manifest.get("pipeline", {}).get("sequence_state_enabled", False)
        aspect_ratio = str(project_manifest.get("targets", {}).get("aspect_ratio", "")).strip()

    shot_manifests = {}
    for shot_dir in shot_dirs:
        manifest_file = shot_dir / "shot_manifest.json"
        if manifest_file.exists():
            shot_manifests[shot_dir.name] = read_json(manifest_file)

    state_dependency_count = sum(
        1
        for manifest in shot_manifests.values()
        if manifest.get("inputs", {}).get("character_state_variants")
        or manifest.get("inputs", {}).get("location_state_variants")
        or manifest.get("inputs", {}).get("prop_state_variants")
    )
    composition_dependency_count = sum(
        1 for manifest in shot_manifests.values() if manifest.get("inputs", {}).get("composition_keyframes")
    )

    shot_lines = [
        "# Shot Packet",
        "",
        "## Shot Index",
        "",
        f"- shot_count: {len(shot_dirs)}",
        f"- aspect_ratio: {aspect_ratio or '[not specified]'}",
        "- continuity_strategy: follow continuity_state.json from previous shot",
        "- scene_axis_notes:",
        "- sound_bridge_notes:",
        f"- state_variant_dependency_strategy: {state_dependency_count} shots currently declare state-based dependencies",
        f"- composition_anchor_strategy: {composition_dependency_count} shots currently declare composition/blocking dependencies",
        f"- sequence_state_enabled: {'yes' if sequence_enabled else 'no'}",
        f"- sequence_project_state: {sequence_state_path.name if sequence_enabled else '[not enabled]'}",
        "",
        "| Shot | Brief | First Frame | Last Frame | Seedance Prompt | Continuity | State Dependencies | Composition Dependencies |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    keyframe_lines = [
        "# Keyframe Packet",
        "",
        "## Keyframe Index",
        "",
        f"- aspect_ratio: {aspect_ratio or '[not specified]'}",
        "- first_frame_strategy: each shot catches previous handoff",
        "- last_frame_strategy: each shot leaves a usable next hook",
        "- transition_nodes:",
        "- asset_dependencies:",
        f"- state_variant_dependencies: {state_dependency_count} shots depend on state variants",
        f"- composition_keyframe_dependencies: {composition_dependency_count} shots depend on composition keyframes",
        "- first_last_frame_state_lock: if a frame depends on changed damage/wetness/removed props or blocking, resolve through registered variants first",
        f"- current_clip_contract: {clip_contract_path.name if sequence_enabled else '[not enabled]'}",
        f"- current_prompt_spec: {prompt_spec_path.name if sequence_enabled else '[not enabled]'}",
        f"- current_take_review: {take_review_path.name if sequence_enabled else '[not enabled]'}",
        "",
        "| Shot | First Frame Prompt | Last Frame Prompt | Video Prompt |",
        "| --- | --- | --- | --- |",
    ]

    for shot_dir in shot_dirs:
        shot_id = shot_dir.name
        manifest = shot_manifests.get(shot_id, {})
        state_flag = "yes" if manifest.get("inputs", {}).get("character_state_variants") or manifest.get("inputs", {}).get("location_state_variants") or manifest.get("inputs", {}).get("prop_state_variants") else "no"
        composition_flag = "yes" if manifest.get("inputs", {}).get("composition_keyframes") else "no"
        shot_lines.append(
            f"| {shot_id} | {shot_id}/shot_brief.md | {shot_id}/first_frame_prompt.txt | {shot_id}/last_frame_prompt.txt | {shot_id}/video_prompt_seedance.txt | {shot_id}/continuity_state.json | {state_flag} | {composition_flag} |"
        )
        keyframe_lines.append(
            f"| {shot_id} | {shot_id}/first_frame_prompt.txt | {shot_id}/last_frame_prompt.txt | {shot_id}/video_prompt_seedance.txt |"
        )

    shot_packet_path.write_text("\n".join(shot_lines) + "\n", encoding="utf-8")
    keyframe_packet_path.write_text("\n".join(keyframe_lines) + "\n", encoding="utf-8")

    manifest = read_json(manifest_path)
    manifest["current_stage"] = "shot_keyframe_packet_ready"
    manifest["status"] = "planning"
    write_json(manifest_path, manifest)

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Shot Stage Prepared\n\n"
            f"- Shot packet: {shot_packet_path}\n"
            f"- Keyframe packet: {keyframe_packet_path}\n"
            f"- Shot count: {len(shot_dirs)}\n"
            f"- Shots with state dependencies: {state_dependency_count}\n"
            f"- Shots with composition dependencies: {composition_dependency_count}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "shot_packet_path": str(shot_packet_path),
                "keyframe_packet_path": str(keyframe_packet_path),
                "shot_count": len(shot_dirs),
                "state_dependency_count": state_dependency_count,
                "composition_dependency_count": composition_dependency_count,
                "current_stage": "shot_keyframe_packet_ready",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
