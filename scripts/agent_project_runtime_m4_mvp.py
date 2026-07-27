#!/usr/bin/env python3
"""Inspect a synthetic M4 project-runtime sidecar without external execution."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_runtime.agent_project_runtime_m4 import summarize_project_runtime
from agent_runtime.evidence_spine import resolve_project_dir


WORK_ROOT = REPO_ROOT / "work"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", help="Synthetic fixture project below work/.")
    args = parser.parse_args()
    project = Path(args.project)
    if not project.is_absolute():
        project = WORK_ROOT / project
    project = resolve_project_dir(project, WORK_ROOT)
    print(json.dumps(summarize_project_runtime(project, WORK_ROOT), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
