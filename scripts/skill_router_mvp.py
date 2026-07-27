#!/usr/bin/env python3
"""Print a zero-cost, non-executing Skill route for a synthetic/user input class."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_runtime.skill_router import CONTENT_MODES, INPUT_TYPES, TARGET_PLATFORMS, build_skill_route


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-type", required=True, choices=sorted(INPUT_TYPES))
    parser.add_argument("--content-mode", default="narrative", choices=sorted(CONTENT_MODES))
    parser.add_argument("--execution-mode", default="simulation", choices=("simulation", "manual_render"))
    parser.add_argument("--target-platform", default="seedance_2_0", choices=sorted(TARGET_PLATFORMS))
    parser.add_argument("--image-platform", default="gpt-image-2")
    parser.add_argument("--approved-script", action="store_true")
    args = parser.parse_args()
    route = build_skill_route(
        {
            "input_type": args.input_type,
            "content_mode": args.content_mode,
            "execution_mode": args.execution_mode,
            "target_platform": args.target_platform,
            "target_image_platform": args.image_platform,
            "approved_script": args.approved_script,
        }
    )
    print(json.dumps(route, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
