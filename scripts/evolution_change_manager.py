#!/usr/bin/env python3
"""CLI for explicit evolution decisions, change application, and rollback."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_runtime.evolution_governance import (  # noqa: E402
    apply_change_set,
    governance_snapshot,
    record_decision,
    record_test_evidence,
    register_candidate,
    rollback_version,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("status")

    register = subparsers.add_parser("register")
    register.add_argument("candidate_json", type=Path)

    decide = subparsers.add_parser("decide")
    decide.add_argument("candidate_id")
    decide.add_argument("decision", choices=["approved", "rejected", "changes_requested"])
    decide.add_argument("--actor", required=True)
    decide.add_argument("--note", required=True)
    decide.add_argument("--evidence", default="")
    decide.add_argument("--candidate-revision", default="")
    decide.add_argument("--evidence-bundle", default="")

    evidence = subparsers.add_parser("evidence")
    evidence.add_argument("candidate_id")
    evidence.add_argument("layer", choices=["structural", "semantic", "real_project"])
    evidence.add_argument("status", choices=["passed", "failed", "not_applicable"])
    evidence.add_argument("--evidence", required=True)
    evidence.add_argument("--test-command", default="")

    apply_parser = subparsers.add_parser("apply")
    apply_parser.add_argument("change_set_json", type=Path)

    rollback = subparsers.add_parser("rollback")
    rollback.add_argument("version_id")
    rollback.add_argument("--actor", required=True)
    rollback.add_argument("--note", required=True)

    args = parser.parse_args()
    repo_root = args.repo_root.resolve()
    if args.command == "status":
        result = governance_snapshot(repo_root)
    elif args.command == "register":
        result = register_candidate(repo_root, json.loads(args.candidate_json.read_text(encoding="utf-8")))
    elif args.command == "decide":
        result = record_decision(
            repo_root,
            args.candidate_id,
            args.decision,
            actor=args.actor,
            note=args.note,
            evidence=args.evidence,
            candidate_revision=args.candidate_revision,
            evidence_bundle=args.evidence_bundle,
        )
    elif args.command == "evidence":
        result = record_test_evidence(
            repo_root,
            args.candidate_id,
            args.layer,
            args.status,
            evidence=args.evidence,
            command=args.test_command,
        )
    elif args.command == "apply":
        result = apply_change_set(repo_root, args.change_set_json.resolve())
    else:
        result = rollback_version(repo_root, args.version_id, actor=args.actor, note=args.note)
    print(json.dumps({"ok": True, "result": result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
