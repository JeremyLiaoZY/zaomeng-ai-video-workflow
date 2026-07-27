#!/usr/bin/env python3

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
HYDRATE_ASSET_PROMPTS = REPO_ROOT / "scripts" / "hydrate_asset_prompts_mvp.py"
PREPARE_ASSET_PACKET = REPO_ROOT / "scripts" / "prepare_asset_packet.py"
PREPARE_REVIEW_REQUEST = REPO_ROOT / "scripts" / "prepare_review_request.py"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, cwd=str(REPO_ROOT), check=True, stdout=subprocess.DEVNULL, stderr=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the asset stage and send it to AI review.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    if not project_dir.exists():
        raise SystemExit(f"Project directory not found: {project_dir}")

    run(["python3", str(HYDRATE_ASSET_PROMPTS), str(project_dir)])
    run(["python3", str(PREPARE_ASSET_PACKET), str(project_dir)])
    run(["python3", str(PREPARE_REVIEW_REQUEST), str(project_dir), "asset_packet"])
    print(
        "{\n"
        f'  "ok": true,\n'
        f'  "project_dir": "{project_dir}",\n'
        '  "stage": "asset_packet",\n'
        '  "status": "ready_for_ai_review"\n'
        "}\n"
    )


if __name__ == "__main__":
    main()
