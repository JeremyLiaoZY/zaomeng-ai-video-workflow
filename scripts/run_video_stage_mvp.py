#!/usr/bin/env python3

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
COMPILE_SHOT_ARTIFACTS = REPO_ROOT / "scripts" / "compile_shot_artifacts_mvp.py"
PREPARE_VIDEO_STAGE = REPO_ROOT / "scripts" / "prepare_video_stage_mvp.py"
PREPARE_REVIEW_REQUEST = REPO_ROOT / "scripts" / "prepare_review_request.py"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, cwd=str(REPO_ROOT), check=True, stdout=subprocess.DEVNULL, stderr=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare video delivery packet and send it to AI review.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    if not project_dir.exists():
        raise SystemExit(f"Project directory not found: {project_dir}")

    run(["python3", str(COMPILE_SHOT_ARTIFACTS), str(project_dir)])
    run(["python3", str(PREPARE_VIDEO_STAGE), str(project_dir)])
    run(["python3", str(PREPARE_REVIEW_REQUEST), str(project_dir), "video_delivery_packet"])
    print(
        "{\n"
        f'  "ok": true,\n'
        f'  "project_dir": "{project_dir}",\n'
        '  "stage": "video_delivery_packet",\n'
        '  "status": "ready_for_ai_review"\n'
        "}\n"
    )


if __name__ == "__main__":
    main()
