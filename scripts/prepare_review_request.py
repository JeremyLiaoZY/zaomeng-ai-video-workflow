#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


PACKET_CONFIG = {
    "story_packet": {
        "paths": ["00_script/story_packet.md"],
        "after": "story_packet",
        "before": "asset_packet",
        "focus": {
            "stage_1": "premise preservation, structure completeness, dialogue preservation",
            "stage_2": "story clarity, production followability, next-stage readiness",
            "compliance": "placeholder drift, false claims, forbidden text leakage",
        },
        "gate_key": "story_packet",
    },
    "asset_packet": {
        "paths": [
            "01_assets/asset_packet.md",
            "01_assets/reference-index.md",
            "01_assets/asset_library_manifest.json",
            "01_assets/character-prompts.md",
            "01_assets/scene-prompts.md",
            "01_assets/prop-prompts.md",
            "01_assets/palette-prompts.md",
            "01_assets/composition-prompts.md",
            "01_assets/composition_keyframe_packet.md",
        ],
        "after": "asset_packet",
        "before": "shot_packet",
        "focus": {
            "stage_1": "asset coverage, identity locking, state-variant completeness, composition anchor completeness, real asset references",
            "stage_2": "reusability, consistency, controllability in image/video, blocking/readability for first-last frames",
            "compliance": "text leakage, fake generated-media claims, unsafe asset drift",
        },
        "gate_key": "asset_packet",
    },
    "shot_keyframe_packet": {
        "paths": ["02_shots/shot_packet.md", "02_shots/keyframe_packet.md"],
        "after": "shot_keyframe_packet",
        "before": "video_packet",
        "focus": {
            "stage_1": "shot completeness, continuity handoff, keyframe linkage, declared dependency completeness",
            "stage_2": "followability, camera/performance/light/sound usability, state/composition dependency readability",
            "compliance": "forbidden text, fake generated-media claims, packet mismatch",
        },
        "gate_key": "shot_keyframe_packet",
    },
    "video_delivery_packet": {
        "paths": ["04_exports/video_packet.md", "04_exports/full_prompt_pack.md", "04_videos/video_manifest.json", "06_delivery/delivery_checklist.md"],
        "after": "video_delivery_packet",
        "before": "delivery_complete",
        "focus": {
            "stage_1": "prompt coverage, packet completeness, export linkage, manifest completeness",
            "stage_2": "generation readiness, delivery readiness, production clarity, project-level prompt QC",
            "compliance": "forbidden text, platform mismatch, fake media claims, internal-control leakage",
        },
        "gate_key": "video_delivery_packet",
    },
    "final_edit_packet": {
        "paths": [
            "05_runtime/auto_edit_job.json",
            "05_runtime/edit_plan.json",
            "05_runtime/auto_edit_render_report.json",
        ],
        "after": "final_edit_packet",
        "before": "delivery_complete",
        "focus": {
            "stage_1": "closed candidate binding, continuous timeline, source I/O validity, render evidence",
            "stage_2": "narrative rhythm, continuity, subtitle readability, sound balance, delivery fitness",
            "compliance": "invented media, fake render claims, missing provenance, license-boundary leakage",
        },
        "gate_key": "final_edit_packet",
    },
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_review_request(project_dir: Path, packet_type: str) -> str:
    config = PACKET_CONFIG[packet_type]
    manifest = read_json(project_dir / "05_runtime" / "project_manifest.json")
    task = read_json(project_dir / "05_runtime" / "task.json")

    packet_paths = ", ".join(config["paths"])
    source_script_path = manifest.get("source_script_path", "00_script/script.md")
    reference_index_path = manifest.get("reference_index_path", "01_assets/reference-index.md")
    stage_output_values = [
        manifest.get("stage_outputs", {}).get("story_packet", ""),
        manifest.get("stage_outputs", {}).get("asset_packet", ""),
        manifest.get("stage_outputs", {}).get("composition_keyframe_packet", ""),
        manifest.get("stage_outputs", {}).get("shot_packet", ""),
        manifest.get("stage_outputs", {}).get("keyframe_packet", ""),
        manifest.get("stage_outputs", {}).get("video_packet", ""),
        manifest.get("manifests", {}).get("sequence_project_state", ""),
        manifest.get("manifests", {}).get("current_clip_contract", ""),
        manifest.get("manifests", {}).get("current_prompt_spec", ""),
        manifest.get("manifests", {}).get("current_take_review", ""),
        manifest.get("manifests", {}).get("generation_runs", ""),
        manifest.get("manifests", {}).get("auto_edit_job", ""),
        manifest.get("manifests", {}).get("edit_plan", ""),
        manifest.get("manifests", {}).get("auto_edit_render_report", ""),
    ]
    stage_output_paths = ", ".join([p for p in stage_output_values if p])
    related_shots = ", ".join([shot.get("shot_dir", "") for shot in manifest.get("episodes", [{}])[0].get("shots", []) if shot.get("shot_dir")])

    constraints = task.get("constraints", {})
    models = ", ".join(task.get("target_models", []))
    sequence_state_enabled = manifest.get("pipeline", {}).get("sequence_state_enabled", False)
    sequence_state_path = manifest.get("manifests", {}).get("sequence_project_state", "")
    clip_contract_path = manifest.get("manifests", {}).get("current_clip_contract", "")
    prompt_spec_path = manifest.get("manifests", {}).get("current_prompt_spec", "")
    take_review_path = manifest.get("manifests", {}).get("current_take_review", "")

    known_risks = "sequence-state handoff / clip lineage / beat exclusions" if sequence_state_enabled else "none"

    return f"""# Review Request

## Reviewer

- reviewer_agent: `film-reviewer`
- review_mode: `independent_packet_gate`

## Packet

- packet_type: {packet_type}
- packet_path: {packet_paths}
- after_packet: {config["after"]}
- before_packet: {config["before"]}

## Upstream Evidence

- source_script_path: {source_script_path}
- reference_index_path: {reference_index_path}
- stage_output_paths: {stage_output_paths}
- related_shot_paths: {related_shots}
- sequence_state_enabled: {str(sequence_state_enabled).lower()}
- sequence_project_state_path: {sequence_state_path}
- current_clip_contract_path: {clip_contract_path}
- current_prompt_spec_path: {prompt_spec_path}
- current_take_review_path: {take_review_path}

## Review Goal

- stage_1 focus: {config["focus"]["stage_1"]}
- stage_2 focus: {config["focus"]["stage_2"]}
- compliance focus: {config["focus"]["compliance"]}

## Special User Constraints

- preserve_dialogue: true
- preserve_premise: true
- no_text_policy: true
- platform_policy: {models}
- other_redlines: aspect_ratio={constraints.get("aspect_ratio", "")}, language={constraints.get("language", "")}

## Notes To Reviewer

- known_risks: {known_risks}
- suspected_failure_points:
- preferred_route_back_if_fail:
"""


def reset_review_verdict(project_dir: Path, packet_type: str) -> None:
    config = PACKET_CONFIG[packet_type]
    verdict_path = project_dir / "05_runtime" / "review_verdict.json"
    verdict = read_json(verdict_path)
    manifest = read_json(project_dir / "05_runtime" / "project_manifest.json")
    verdict["project_name"] = manifest.get("project_name", project_dir.name)
    verdict["packet_type"] = packet_type
    verdict["packet_path"] = ", ".join(config["paths"])
    verdict["target_type"] = "packet"
    verdict["target_path"] = ", ".join(config["paths"])
    verdict["gate_position"] = {
        "after_packet": config["after"],
        "before_packet": config["before"],
    }
    verdict["verdict"]["stage_1"]["status"] = "pending"
    verdict["verdict"]["stage_2"]["status"] = "pending"
    verdict["verdict"]["compliance"]["status"] = "pending"
    verdict["verdict"]["overall"] = "pending"
    verdict["pass_to"] = {"next_skill": "", "next_packet": config["before"]}
    verdict["route_back"] = {"skill": "", "target_path": "", "reason": ""}
    verdict["blocking"] = []
    verdict["issues"] = []
    verdict["strengths"] = []
    verdict["recheck_required"] = True
    verdict["notes"] = ""
    write_json(verdict_path, verdict)


def update_manifest(project_dir: Path, packet_type: str) -> None:
    config = PACKET_CONFIG[packet_type]
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    manifest = read_json(manifest_path)
    manifest["current_stage"] = f"validation:{packet_type}:ready"
    manifest["status"] = "validation_ready"
    packet_state = manifest.setdefault("review_gates", {}).setdefault(config["gate_key"], {})
    packet_state["validation_pass"] = "pending"
    packet_state["semantic_ai_review"] = "pending"
    packet_state["ai_review"] = "ready_for_review"
    packet_state["human_review"] = "pending"
    write_json(manifest_path, manifest)


def append_run_log(project_dir: Path, packet_type: str) -> None:
    run_log = project_dir / "05_runtime" / "run_log.md"
    with run_log.open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Review Request Prepared\n\n"
            f"- Packet: {packet_type}\n"
            "- Status: ready_for_review\n"
            "- Reviewer: film-reviewer\n"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare an independent packet review request.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("packet_type", choices=sorted(PACKET_CONFIG))
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    if not project_dir.exists():
        raise SystemExit(f"Project directory not found: {project_dir}")

    review_request_path = project_dir / "05_runtime" / "review_request.md"
    review_request_path.write_text(build_review_request(project_dir, args.packet_type), encoding="utf-8")
    reset_review_verdict(project_dir, args.packet_type)
    update_manifest(project_dir, args.packet_type)
    append_run_log(project_dir, args.packet_type)

    print(
        json.dumps(
            {
                "ok": True,
                "project_dir": str(project_dir),
                "packet_type": args.packet_type,
                "review_request_path": str(review_request_path),
                "review_verdict_path": str(project_dir / "05_runtime" / "review_verdict.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
