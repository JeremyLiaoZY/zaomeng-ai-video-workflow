#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from prompt_lint_mvp import scan as prompt_lint_scan


REPO_ROOT = Path(__file__).resolve().parents[1]
COMPILE = REPO_ROOT / "scripts" / "compile_shot_artifacts_mvp.py"
PREPARE_VIDEO = REPO_ROOT / "scripts" / "prepare_video_stage_mvp.py"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, cwd=str(REPO_ROOT), check=True, stdout=subprocess.DEVNULL, stderr=sys.stderr)


def extract_shot_ids(lint_issues: list[str]) -> list[str]:
    shot_ids: list[str] = []
    for issue in lint_issues:
        match = re.search(r"02_shots/(shot_\d+)/video_prompt_seedance\.txt", issue)
        if match:
            shot_id = match.group(1)
            if shot_id not in shot_ids:
                shot_ids.append(shot_id)
    return shot_ids


def main() -> None:
    parser = argparse.ArgumentParser(description="Repair legacy Seedance prompt shells by recompiling affected shots.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    initial_issues = prompt_lint_scan(project_dir)
    target_shots = extract_shot_ids(initial_issues)

    if not target_shots:
        print(json.dumps({"ok": True, "message": "no shot-level Seedance prompt shell issues detected", "repaired_shots": []}, ensure_ascii=False, indent=2))
        return

    for shot_id in target_shots:
        run(["python3", str(COMPILE), str(project_dir), "--shot-id", shot_id])
    run(["python3", str(PREPARE_VIDEO), str(project_dir)])

    remaining_issues = prompt_lint_scan(project_dir)
    unresolved_shots = extract_shot_ids(remaining_issues)

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Seedance Prompt Shell Repair\n\n"
            f"- repaired_shots: {', '.join(target_shots)}\n"
            f"- remaining_prompt_lint_issues: {len(remaining_issues)}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "project_dir": str(project_dir),
                "repaired_shots": target_shots,
                "remaining_issue_count": len(remaining_issues),
                "remaining_shot_ids": unresolved_shots,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
