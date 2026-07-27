#!/usr/bin/env python3
"""Operate the additive evidence-spine sidecar for one local work project."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow direct execution from any working directory, matching other repository scripts.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_runtime.evidence_spine import (
    append_trace_event,
    create_checkpoint,
    initialize_project_context,
    inventory_projects,
    record_project_decision,
    resolve_project_dir,
    validate_checkpoint,
    validate_sidecar,
)


WORK_ROOT = REPO_ROOT / "work"


def project_argument(value: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = WORK_ROOT / candidate
    return resolve_project_dir(candidate, WORK_ROOT)


def emit(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    inventory_parser = subparsers.add_parser("inventory", help="Read project identities without changing any project package.")
    inventory_parser.add_argument("--output", type=Path, help="Optional audit output path outside the work project packages.")

    init_parser = subparsers.add_parser("init", help="Create an additive context and initial trace sidecar.")
    init_parser.add_argument("project")
    init_parser.add_argument("--actor", default="system")

    trace_parser = subparsers.add_parser("trace", help="Append a project-scoped trace event.")
    trace_parser.add_argument("project")
    trace_parser.add_argument("--event-type", required=True)
    trace_parser.add_argument("--actor", default="system")
    trace_parser.add_argument("--subject-type", required=True)
    trace_parser.add_argument("--subject-id", required=True)
    trace_parser.add_argument("--trace-id")

    checkpoint_parser = subparsers.add_parser("checkpoint", help="Record hashes for existing project files without copying or changing them.")
    checkpoint_parser.add_argument("project")
    checkpoint_parser.add_argument("--label", required=True)
    checkpoint_parser.add_argument("--path", action="append", required=True, dest="paths")
    checkpoint_parser.add_argument("--actor", default="system")

    decision_parser = subparsers.add_parser("record-decision", help="Snapshot an existing selected project decision without modifying it.")
    decision_parser.add_argument("project")
    decision_parser.add_argument("--decision-id", required=True)
    decision_parser.add_argument("--actor", default="system")

    verify_parser = subparsers.add_parser("verify", help="Validate the sidecar's project and trace identities.")
    verify_parser.add_argument("project")
    verify_parser.add_argument("--checkpoint-id")

    args = parser.parse_args()
    if args.command == "inventory":
        result = inventory_projects(WORK_ROOT)
        if args.output:
            output = args.output.resolve()
            if output.is_relative_to(WORK_ROOT.resolve()):
                parser.error("inventory output must not be written into a project package")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        emit(result)
        return 0

    project_dir = project_argument(args.project)
    if args.command == "init":
        emit(initialize_project_context(project_dir, WORK_ROOT, args.actor))
        return 0
    if args.command == "trace":
        emit(append_trace_event(
            project_dir, WORK_ROOT, event_type=args.event_type, actor=args.actor,
            subject_type=args.subject_type, subject_id=args.subject_id, trace_id=args.trace_id,
        ))
        return 0
    if args.command == "checkpoint":
        emit(create_checkpoint(project_dir, WORK_ROOT, label=args.label, protected_paths=args.paths, actor=args.actor))
        return 0
    if args.command == "record-decision":
        emit(record_project_decision(project_dir, WORK_ROOT, decision_id=args.decision_id, actor=args.actor))
        return 0
    errors = validate_sidecar(project_dir, WORK_ROOT)
    if args.checkpoint_id:
        errors.extend(validate_checkpoint(project_dir, WORK_ROOT, args.checkpoint_id))
    emit({"project": project_dir.name, "valid": not errors, "errors": errors})
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
