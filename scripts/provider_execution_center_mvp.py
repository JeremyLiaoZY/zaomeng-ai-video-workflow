#!/usr/bin/env python3
"""Inspect and prepare Zaomeng provider execution without implicit spending."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_runtime.provider_execution import (
    prepare_execution_queue,
    provider_capability_snapshot,
    public_execution_snapshot,
    run_local_auto_edit,
    run_zero_cost_simulation,
)
from agent_runtime.provider_worker import run_zero_cost_pipeline_acceptance


def command_doctor(args: argparse.Namespace) -> None:
    project = Path(args.project).resolve() if args.project else None
    print(json.dumps(provider_capability_snapshot(project), ensure_ascii=False, indent=2))


def command_status(args: argparse.Namespace) -> None:
    project = Path(args.project).resolve()
    print(json.dumps(public_execution_snapshot(project), ensure_ascii=False, indent=2))


def command_prepare(args: argparse.Namespace) -> None:
    project = Path(args.project).resolve()
    queue = prepare_execution_queue(project, actor=args.actor, mode=args.mode)
    print(json.dumps({
        "status": "prepared",
        "provider_calls": 0,
        "paid_operations_executed": False,
        "queue": queue,
    }, ensure_ascii=False, indent=2))


def command_simulate(args: argparse.Namespace) -> None:
    cases = ("commercial", "narrative") if args.case == "both" else (args.case,)
    report = run_zero_cost_simulation(Path(args.output_dir).resolve(), cases=cases)
    print(json.dumps({"status": "passed", "report": report}, ensure_ascii=False, indent=2))


def command_simulate_worker(args: argparse.Namespace) -> None:
    report = run_zero_cost_pipeline_acceptance(
        Path(args.output_dir).resolve(),
        scenario=args.scenario,
        max_ticks=args.max_ticks,
    )
    expected_success = args.scenario in {"success", "fail_once"}
    passed = (
        report["provider_calls"] == 0
        and report["paid_operations_executed"] is False
        and report["publication_allowed"] is False
        and (
            report["final_human_review"] == "waiting_human"
            if expected_success
            else report["run_status"] == "failed"
        )
    )
    print(json.dumps({
        "status": "passed" if passed else "failed",
        "report": report,
    }, ensure_ascii=False, indent=2))
    if not passed:
        raise RuntimeError("zero-cost worker acceptance did not reach the expected terminal state")


def command_render_local(args: argparse.Namespace) -> None:
    project = Path(args.project).resolve()
    queue = run_local_auto_edit(
        project,
        run_id=args.run_id,
        job_id=args.job_id,
        actor=args.actor,
    )
    print(json.dumps({
        "status": "waiting_human_review",
        "publication_allowed": False,
        "queue": queue,
    }, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    doctor = commands.add_parser("doctor", help="show non-secret provider and renderer capability")
    doctor.add_argument("--project")
    doctor.set_defaults(func=command_doctor)

    status = commands.add_parser("status", help="show the current automatic-final pipeline state")
    status.add_argument("--project", required=True)
    status.set_defaults(func=command_status)

    prepare = commands.add_parser("prepare", help="write a durable queue without calling providers")
    prepare.add_argument("--project", required=True)
    prepare.add_argument("--mode", choices=["real", "simulation"], default="real")
    prepare.add_argument("--actor", default="codex_managed_operation")
    prepare.set_defaults(func=command_prepare)

    simulate = commands.add_parser("simulate", help="run provider-free FFmpeg structural simulations")
    simulate.add_argument("--case", choices=["commercial", "narrative", "both"], default="both")
    simulate.add_argument("--output-dir", required=True)
    simulate.set_defaults(func=command_simulate)

    simulate_worker = commands.add_parser(
        "simulate-worker",
        help="run a fresh persistent fake-provider queue through local final-video rendering",
    )
    simulate_worker.add_argument("--scenario", choices=["success", "fail_once", "timeout"], default="success")
    simulate_worker.add_argument("--output-dir", required=True)
    simulate_worker.add_argument("--max-ticks", type=int, default=200)
    simulate_worker.set_defaults(func=command_simulate_worker)

    render_local = commands.add_parser(
        "render-local",
        help="render an approved edit plan with FFmpeg and stop at final human review",
    )
    render_local.add_argument("--project", required=True)
    render_local.add_argument("--run-id", required=True)
    render_local.add_argument("--job-id", required=True)
    render_local.add_argument("--actor", default="codex_managed_operation")
    render_local.set_defaults(func=command_render_local)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        args.func(args)
    except (ValueError, OSError, RuntimeError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
