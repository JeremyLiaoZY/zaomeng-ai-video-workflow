#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
RUN_STORY_QUALITY_GATE = REPO_ROOT / "scripts" / "run_story_quality_gate_mvp.py"
PREPARE_STORY_STAGE = REPO_ROOT / "scripts" / "prepare_story_stage_mvp.py"
PREPARE_REVIEW_REQUEST = REPO_ROOT / "scripts" / "prepare_review_request.py"


def run_json(cmd: list[str]) -> dict:
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), check=True, capture_output=True, text=True)
    text = proc.stdout.strip()
    return json.loads(text) if text else {"ok": True}


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare story packet and send it to AI review.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    if not project_dir.exists():
        raise SystemExit(f"Project directory not found: {project_dir}")

    gate_result = run_json(["python3", str(RUN_STORY_QUALITY_GATE), str(project_dir)])
    if not gate_result.get("ready_for_assets", False):
        print(
            json.dumps(
                {
                    "ok": True,
                    "project_dir": str(project_dir),
                    "stage": "story_quality_gate",
                    "status": "blocked_by_story_quality_gate",
                    "gate_result": gate_result,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    run_json(["python3", str(PREPARE_STORY_STAGE), str(project_dir)])
    run_json(["python3", str(PREPARE_REVIEW_REQUEST), str(project_dir), "story_packet"])
    print(
        json.dumps(
            {
                "ok": True,
                "project_dir": str(project_dir),
                "stage": "story_packet",
                "status": "ready_for_ai_review",
                "gate_result": gate_result,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
