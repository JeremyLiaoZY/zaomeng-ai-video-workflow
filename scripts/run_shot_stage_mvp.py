#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
COMPILE_SHOT_ARTIFACTS = REPO_ROOT / "scripts" / "compile_shot_artifacts_mvp.py"
PREPARE_SEQUENCE_STATE = REPO_ROOT / "scripts" / "prepare_sequence_state_mvp.py"
PREPARE_SHOT_STAGE = REPO_ROOT / "scripts" / "prepare_shot_stage_mvp.py"
PREPARE_REVIEW_REQUEST = REPO_ROOT / "scripts" / "prepare_review_request.py"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, cwd=str(REPO_ROOT), check=True, stdout=subprocess.DEVNULL, stderr=sys.stderr)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sequence_needs_initialization(project_dir: Path) -> bool:
    """Refresh planning-only state, but never overwrite accepted take observations."""
    task_path = project_dir / "05_runtime" / "task.json"
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    sequence_path = project_dir / "05_runtime" / "sequence_project_state.json"
    if not task_path.exists() or not manifest_path.exists():
        return False

    try:
        task = read_json(task_path)
        manifest = read_json(manifest_path)
    except (OSError, json.JSONDecodeError):
        return False

    mode = task.get("sequence_state_mode", "auto")
    shots = manifest.get("episodes", [{}])[0].get("shots", [])
    preserve_continuity = task.get("constraints", {}).get("preserve_continuity_between_shots", True)
    enabled = mode == "required" or (mode == "auto" and preserve_continuity and len(shots) > 1)
    if not enabled:
        return False
    if not sequence_path.exists():
        return True

    try:
        sequence = read_json(sequence_path)
    except (OSError, json.JSONDecodeError):
        return True

    clips = sequence.get("clips", [])
    if len(clips) != len(shots):
        return True
    # A real accepted take becomes sequence canon. From that point on, do not
    # rebuild the sequence from planning briefs and risk erasing observations.
    has_accepted_take = any(
        clip.get("status") in {"accepted", "accepted_with_deviation"}
        or clip.get("observed_end_state")
        for clip in clips
        if isinstance(clip, dict)
    )
    return not has_accepted_take


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare shot/keyframe stage and send it to AI review.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    if not project_dir.exists():
        raise SystemExit(f"Project directory not found: {project_dir}")

    if sequence_needs_initialization(project_dir):
        run(["python3", str(PREPARE_SEQUENCE_STATE), str(project_dir)])
    run(["python3", str(COMPILE_SHOT_ARTIFACTS), str(project_dir)])
    run(["python3", str(PREPARE_SHOT_STAGE), str(project_dir)])
    run(["python3", str(PREPARE_REVIEW_REQUEST), str(project_dir), "shot_keyframe_packet"])
    print(
        "{\n"
        f'  "ok": true,\n'
        f'  "project_dir": "{project_dir}",\n'
        '  "stage": "shot_keyframe_packet",\n'
        '  "status": "ready_for_ai_review"\n'
        "}\n"
    )


if __name__ == "__main__":
    main()
