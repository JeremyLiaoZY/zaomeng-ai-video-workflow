#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
MIGRATE = REPO_ROOT / "scripts" / "migrate_legacy_project_package_mvp.py"
BACKFILL = REPO_ROOT / "scripts" / "backfill_review_history_mvp.py"
REPAIR_SHELL = REPO_ROOT / "scripts" / "repair_seedance_prompt_shell_mvp.py"
RUN_STORY = REPO_ROOT / "scripts" / "run_story_stage_mvp.py"
RUN_ASSET = REPO_ROOT / "scripts" / "run_asset_stage_mvp.py"
RUN_SHOT = REPO_ROOT / "scripts" / "run_shot_stage_mvp.py"
RUN_VIDEO = REPO_ROOT / "scripts" / "run_video_stage_mvp.py"
RUN_REVIEW = REPO_ROOT / "scripts" / "run_packet_review_mvp.py"
APPROVE_HUMAN = REPO_ROOT / "scripts" / "approve_human_review.py"
FINAL_QC = REPO_ROOT / "scripts" / "generate_delivery_qc_report_mvp.py"
RENDER_GATE = REPO_ROOT / "scripts" / "check_render_gate.py"


def run_capture(cmd: list[str]) -> dict:
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        check=True,
        capture_output=True,
        text=True,
    )
    text = proc.stdout.strip()
    return json.loads(text) if text else {"ok": True}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def is_legacy_manifest(data: dict) -> bool:
    return "review_gates" not in data and "script_path" in data and "shots" in data


def maybe_migrate(project_dir: Path) -> list[dict]:
    actions = []
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    if manifest_path.exists():
        manifest = read_json(manifest_path)
        if is_legacy_manifest(manifest):
            actions.append({"action": "migrate_legacy_project", "result": run_capture(["python3", str(MIGRATE), str(project_dir)])})
            actions.append({"action": "backfill_review_history", "result": run_capture(["python3", str(BACKFILL), str(project_dir)])})
    return actions


def main() -> None:
    parser = argparse.ArgumentParser(description="Advance a project package by one safe workflow step.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--approve-human", action="store_true", help="When the current stage is waiting for human approval, approve it.")
    parser.add_argument("--reviewer", default="user")
    parser.add_argument("--note", default="approved by advance_project_package_mvp")
    parser.add_argument("--repair-legacy-prompts", action="store_true", help="Repair legacy Seedance prompt shell before continuing if prompt lint indicates old-shell issues.")
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    if not project_dir.exists():
        raise SystemExit(f"Project directory not found: {project_dir}")

    actions: list[dict] = []
    actions.extend(maybe_migrate(project_dir))

    if args.repair_legacy_prompts:
        actions.append({"action": "repair_seedance_prompt_shell", "result": run_capture(["python3", str(REPAIR_SHELL), str(project_dir)])})

    manifest = read_json(project_dir / "05_runtime" / "project_manifest.json")
    current_stage = manifest.get("current_stage", "")
    status = manifest.get("status", "")

    if current_stage in {"project_configuration_draft_ready", "story_quality_gate_pass", "story_packet_ready"}:
        actions.append({"action": "prepare_story_stage", "result": run_capture(["python3", str(RUN_STORY), str(project_dir)])})
        last_result = actions[-1]["result"]
        if last_result.get("stage") == "story_quality_gate" and last_result.get("status") == "blocked_by_story_quality_gate":
            pass
        else:
            actions.append({"action": "deterministic_validation_story_packet", "result": run_capture(["python3", str(RUN_REVIEW), str(project_dir), "--packet-type", "story_packet"])})
    elif current_stage == "asset_packet_ready":
        actions.append({"action": "prepare_asset_stage", "result": run_capture(["python3", str(RUN_ASSET), str(project_dir)])})
        actions.append({"action": "deterministic_validation_asset_packet", "result": run_capture(["python3", str(RUN_REVIEW), str(project_dir), "--packet-type", "asset_packet"])})
    elif current_stage == "shot_keyframe_packet_ready":
        actions.append({"action": "prepare_shot_stage", "result": run_capture(["python3", str(RUN_SHOT), str(project_dir)])})
        actions.append({"action": "deterministic_validation_shot_keyframe_packet", "result": run_capture(["python3", str(RUN_REVIEW), str(project_dir), "--packet-type", "shot_keyframe_packet"])})
    elif current_stage == "video_delivery_packet_ready":
        actions.append({"action": "prepare_video_stage", "result": run_capture(["python3", str(RUN_VIDEO), str(project_dir)])})
        actions.append({"action": "deterministic_validation_video_delivery_packet", "result": run_capture(["python3", str(RUN_REVIEW), str(project_dir), "--packet-type", "video_delivery_packet"])})
    elif current_stage in {
        "validation:story_packet:pass",
        "validation:asset_packet:pass",
        "validation:shot_keyframe_packet:pass",
        "validation:video_delivery_packet:pass",
    }:
        actions.append(
            {
                "action": "await_independent_semantic_ai_review",
                "result": {
                    "ok": True,
                    "message": (
                        "deterministic validation passed; an independent reviewer must create a semantic review "
                        "record, then record_semantic_ai_review.py can register it"
                    ),
                },
            }
        )
    elif current_stage in {
        "semantic_review:story_packet:pass",
        "semantic_review:asset_packet:pass",
        "semantic_review:shot_keyframe_packet:pass",
        "semantic_review:video_delivery_packet:pass",
        # Read-only compatibility for projects advanced before review truth was split.
        "review:story_packet:pass",
        "review:asset_packet:pass",
        "review:shot_keyframe_packet:pass",
        "review:video_delivery_packet:pass",
    }:
        if args.approve_human:
            packet_type = current_stage.split(":")[1]
            actions.append(
                {
                    "action": "approve_human_review",
                    "result": run_capture(
                        [
                            "python3",
                            str(APPROVE_HUMAN),
                            str(project_dir),
                            packet_type,
                            "--reviewer",
                            args.reviewer,
                            "--note",
                            args.note,
                        ]
                    ),
                }
            )
        else:
            actions.append({"action": "await_human_review", "result": {"ok": True, "message": "current stage requires human approval; re-run with --approve-human to continue"}})
    elif current_stage == "human_review:story_packet:approved":
        actions.append({"action": "prepare_asset_stage", "result": run_capture(["python3", str(RUN_ASSET), str(project_dir)])})
        actions.append({"action": "deterministic_validation_asset_packet", "result": run_capture(["python3", str(RUN_REVIEW), str(project_dir), "--packet-type", "asset_packet"])})
    elif current_stage == "human_review:asset_packet:approved":
        actions.append({"action": "prepare_shot_stage", "result": run_capture(["python3", str(RUN_SHOT), str(project_dir)])})
        actions.append({"action": "deterministic_validation_shot_keyframe_packet", "result": run_capture(["python3", str(RUN_REVIEW), str(project_dir), "--packet-type", "shot_keyframe_packet"])})
    elif current_stage == "human_review:shot_keyframe_packet:approved":
        actions.append({"action": "prepare_video_stage", "result": run_capture(["python3", str(RUN_VIDEO), str(project_dir)])})
        actions.append({"action": "deterministic_validation_video_delivery_packet", "result": run_capture(["python3", str(RUN_REVIEW), str(project_dir), "--packet-type", "video_delivery_packet"])})
    elif status == "ready_to_render" or current_stage == "human_review:video_delivery_packet:approved":
        actions.append({"action": "final_qc_report", "result": run_capture(["python3", str(FINAL_QC), str(project_dir)])})
        actions.append({"action": "render_gate", "result": run_capture(["python3", str(RENDER_GATE), str(project_dir), "--gate", "video_delivery_packet"])})
    else:
        actions.append({"action": "no_matching_advance_rule", "result": {"ok": True, "message": f"no advance rule for current_stage={current_stage}, status={status}"}})

    refreshed = read_json(project_dir / "05_runtime" / "project_manifest.json")
    print(
        json.dumps(
            {
                "ok": True,
                "project_dir": str(project_dir),
                "actions": actions,
                "final_status": refreshed.get("status", ""),
                "final_current_stage": refreshed.get("current_stage", ""),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
