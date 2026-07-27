#!/usr/bin/env python3
"""Create an advisory M3 join report from a synthetic local fixture only."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_runtime.evidence_spine import resolve_project_dir
from agent_runtime.evidence_spine_m3 import build_advisory_join_report


WORK_ROOT = REPO_ROOT / "work"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", help="Synthetic fixture project beneath work/.")
    parser.add_argument("--runs", required=True, type=Path)
    parser.add_argument("--takes", required=True, type=Path)
    parser.add_argument("--reviews", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path, help="Report path outside work/.")
    args = parser.parse_args()

    project = Path(args.project)
    if not project.is_absolute():
        project = WORK_ROOT / project
    project = resolve_project_dir(project, WORK_ROOT)
    output = args.output.resolve()
    if output.is_relative_to(WORK_ROOT.resolve()):
        parser.error("M3 output must be outside work/ project packages")

    report = build_advisory_join_report(
        project,
        WORK_ROOT,
        runs_path=args.runs.resolve(),
        takes_path=args.takes.resolve(),
        reviews_path=args.reviews.resolve(),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
