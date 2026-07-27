#!/usr/bin/env python3
"""CLI for the additive, zero-cost production orchestrator sidecar."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_runtime.production_orchestrator import (
    initialize_run,
    load_run,
    pause_run,
    public_status,
    record_ai_review,
    record_human_review,
    record_stage_output,
    record_visual_candidate,
    record_visual_human_decision,
    record_visual_review,
    register_visual_asset,
    resume_run,
)


WORK_ROOT = REPO_ROOT / "work"


def project_path(value: str) -> Path:
    candidate = Path(value)
    return candidate.resolve() if candidate.is_absolute() else (WORK_ROOT / candidate).resolve()


def print_result(state: dict[str, Any], *, full: bool = False) -> None:
    payload = state if full else public_status(state)
    print(json.dumps({"ok": True, "production_runtime": payload}, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Advance or inspect one zero-cost production run.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init = subparsers.add_parser("init", help="Initialize an additive production-run sidecar.")
    init.add_argument("project")
    init.add_argument("--input-type", required=True)
    init.add_argument("--content-mode", default="narrative")
    init.add_argument("--execution-mode", choices=("simulation", "manual_render"), default="simulation")
    init.add_argument("--image-platform", default="gpt-image-2")
    init.add_argument("--video-platform", default="seedance_2_0")
    init.add_argument("--approved-script", action="store_true")
    init.add_argument("--skip-visual-review", action="store_true")
    init.add_argument("--actor", default="codex")
    init.add_argument("--fail-if-existing", action="store_true")

    status = subparsers.add_parser("status", help="Read the current sidecar without mutation.")
    status.add_argument("project")
    status.add_argument("--full", action="store_true")

    output = subparsers.add_parser("record-output", help="Record real packet files and request independent AI review.")
    output.add_argument("project")
    output.add_argument("--stage", required=True)
    output.add_argument("--artifact", action="append", required=True)
    output.add_argument("--producer", required=True)

    ai_review = subparsers.add_parser("ai-review", help="Record an independent packet review verdict.")
    ai_review.add_argument("project")
    ai_review.add_argument("--stage", required=True)
    ai_review.add_argument("--verdict", choices=("approved", "rejected", "blocked"), required=True)
    ai_review.add_argument("--reviewer", required=True)
    ai_review.add_argument("--record", required=True)
    ai_review.add_argument("--reason", default="")

    register = subparsers.add_parser("register-visual", help="Register one required visual asset for the three-attempt loop.")
    register.add_argument("project")
    register.add_argument("--asset-id", required=True)
    register.add_argument("--name", required=True)
    register.add_argument("--actor", default="codex")

    candidate = subparsers.add_parser("visual-candidate", help="Record a real imported or explicit synthetic candidate file.")
    candidate.add_argument("project")
    candidate.add_argument("--asset-id", required=True)
    candidate.add_argument("--candidate", required=True)
    candidate.add_argument("--producer", required=True)
    candidate.add_argument("--mode", choices=("manual_import", "synthetic_placeholder"), default="manual_import")

    visual_review = subparsers.add_parser("visual-review", help="Record an independent visual review.")
    visual_review.add_argument("project")
    visual_review.add_argument("--asset-id", required=True)
    visual_review.add_argument("--verdict", choices=("approved", "rejected"), required=True)
    visual_review.add_argument("--reviewer", required=True)
    visual_review.add_argument("--reason", default="")

    visual_human = subparsers.add_parser("visual-human", help="Resolve one asset after its third failed candidate.")
    visual_human.add_argument("project")
    visual_human.add_argument("--asset-id", required=True)
    visual_human.add_argument("--decision", choices=("adopt", "revise"), required=True)
    visual_human.add_argument("--actor", default="user")
    visual_human.add_argument("--correction", default="")

    human_review = subparsers.add_parser("human-review", help="Approve a packet or return it for a new review cycle.")
    human_review.add_argument("project")
    human_review.add_argument("--stage", required=True)
    human_review.add_argument("--decision", choices=("approved", "revise"), required=True)
    human_review.add_argument("--actor", default="user")
    human_review.add_argument("--note", default="")

    pause = subparsers.add_parser("pause", help="Pause without changing stage evidence.")
    pause.add_argument("project")
    pause.add_argument("--reason", required=True)
    pause.add_argument("--actor", default="user")

    resume = subparsers.add_parser("resume", help="Resume from the persisted next action.")
    resume.add_argument("project")
    resume.add_argument("--actor", default="user")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    project = project_path(args.project)
    if args.command == "init":
        state = initialize_run(
            project,
            WORK_ROOT,
            {
                "input_type": args.input_type,
                "content_mode": args.content_mode,
                "execution_mode": args.execution_mode,
                "target_image_platform": args.image_platform,
                "target_platform": args.video_platform,
                "approved_script": args.approved_script,
                "visual_review_required": not args.skip_visual_review,
            },
            actor=args.actor,
            allow_existing=not args.fail_if_existing,
        )
    elif args.command == "status":
        state = load_run(project, WORK_ROOT)
        print_result(state, full=args.full)
        return
    elif args.command == "record-output":
        state = record_stage_output(project, WORK_ROOT, stage_id=args.stage, artifact_paths=args.artifact, producer=args.producer)
    elif args.command == "ai-review":
        state = record_ai_review(
            project,
            WORK_ROOT,
            stage_id=args.stage,
            verdict=args.verdict,
            reviewer=args.reviewer,
            review_record_path=args.record,
            reason=args.reason,
        )
    elif args.command == "register-visual":
        state = register_visual_asset(project, WORK_ROOT, asset_id=args.asset_id, name=args.name, actor=args.actor)
    elif args.command == "visual-candidate":
        state = record_visual_candidate(
            project,
            WORK_ROOT,
            asset_id=args.asset_id,
            candidate_path=args.candidate,
            producer=args.producer,
            candidate_mode=args.mode,
        )
    elif args.command == "visual-review":
        state = record_visual_review(
            project,
            WORK_ROOT,
            asset_id=args.asset_id,
            verdict=args.verdict,
            reviewer=args.reviewer,
            reason=args.reason,
        )
    elif args.command == "visual-human":
        state = record_visual_human_decision(
            project,
            WORK_ROOT,
            asset_id=args.asset_id,
            decision=args.decision,
            actor=args.actor,
            correction=args.correction,
        )
    elif args.command == "human-review":
        state = record_human_review(
            project,
            WORK_ROOT,
            stage_id=args.stage,
            decision=args.decision,
            actor=args.actor,
            note=args.note,
        )
    elif args.command == "pause":
        state = pause_run(project, WORK_ROOT, reason=args.reason, actor=args.actor)
    elif args.command == "resume":
        state = resume_run(project, WORK_ROOT, actor=args.actor)
    else:  # pragma: no cover
        raise SystemExit(f"unsupported command: {args.command}")
    print_result(state)


if __name__ == "__main__":
    main()
