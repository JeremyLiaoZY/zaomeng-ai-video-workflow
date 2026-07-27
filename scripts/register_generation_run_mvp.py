#!/usr/bin/env python3
"""Register one generation attempt with one-variable and budget guardrails."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from generation_run_check import validate


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_ledger(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_ledger(path: Path, records: list[dict]) -> None:
    path.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records), encoding="utf-8")


def parse_tags(value: str) -> list[str]:
    return [item.strip() for item in value.replace("，", ",").split(",") if item.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Register a generation attempt; this command never generates or invents media.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--clip-id", default="")
    parser.add_argument("--prompt-version", default="v1")
    parser.add_argument("--input-mode", default="text_to_video")
    parser.add_argument("--surface", default="seedance_2_0")
    parser.add_argument("--reference-tags", default="")
    parser.add_argument("--take-id", default="")
    parser.add_argument("--variation-id", default="")
    parser.add_argument("--selection-criterion", default="")
    parser.add_argument("--change-kind", choices=["baseline", "seed_only", "prompt_clause", "reference", "mode", "decomposition", "post_only"], default="baseline")
    parser.add_argument("--changed-variable", required=True)
    parser.add_argument("--failure-signature", default="")
    parser.add_argument("--attempt-budget", type=int, default=5)
    parser.add_argument("--good-enough", required=True)
    parser.add_argument("--result-status", choices=["planned", "submitted", "generated", "reviewed", "accepted", "rejected", "not_run_fixture"], default="planned")
    parser.add_argument("--review-route", choices=["pending", "KEEP", "POST", "IMAGE_EDIT", "REROLL", "REWRITE", "REBUILD"], default="pending")
    parser.add_argument("--evidence", default="仅记录生成计划；未由本命令生成媒体。")
    parser.add_argument("--output-path", default="")
    parser.add_argument("--fixture", action="store_true")
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    runtime = project_dir / "05_runtime"
    manifest_path = runtime / "project_manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"project manifest not found: {manifest_path}")
    if args.attempt_budget < 1:
        raise SystemExit("--attempt-budget must be at least 1")
    if args.change_kind == "seed_only" and args.changed_variable != "seed":
        raise SystemExit("seed_only requires --changed-variable seed")
    if args.review_route == "REROLL" and args.change_kind != "seed_only":
        raise SystemExit("REROLL requires --change-kind seed_only")
    if args.result_status == "not_run_fixture" and not args.fixture:
        raise SystemExit("not_run_fixture requires --fixture")
    if args.fixture and args.result_status != "not_run_fixture":
        raise SystemExit("fixtures may only use result_status=not_run_fixture")

    manifest = read_json(manifest_path)
    sequence_path = runtime / "sequence_project_state.json"
    sequence = read_json(sequence_path) if sequence_path.exists() else None
    clip_id = args.clip_id or (sequence or {}).get("current_clip_id", "")
    if not clip_id:
        raise SystemExit("--clip-id is required when no active sequence clip exists")
    project_id = manifest.get("project_id") or (sequence or {}).get("project_id") or manifest.get("project_name", "")
    if not project_id:
        raise SystemExit("project_id is missing from project_manifest.json")

    ledger_path = runtime / "generation_runs.jsonl"
    records = load_ledger(ledger_path)
    if any(record.get("run_id") == args.run_id for record in records):
        raise SystemExit(f"run_id already exists: {args.run_id}")
    clip_records = [record for record in records if record.get("project_id") == project_id and record.get("clip_id") == clip_id]
    if not args.fixture and sum(not record.get("is_synthetic_fixture") for record in clip_records) >= args.attempt_budget:
        raise SystemExit(f"attempt budget reached for {clip_id}")
    if clip_records and args.change_kind == "baseline":
        raise SystemExit("a later attempt must declare exactly one changed variable")
    repeated = sum(1 for record in clip_records if args.failure_signature and record.get("failure_signature") == args.failure_signature)
    if repeated >= 2 and args.review_route == "REROLL":
        raise SystemExit("same failure occurred twice; escalate to REWRITE or REBUILD")

    record = {
        "run_id": args.run_id, "project_id": project_id, "clip_id": clip_id,
        "attempt_index": len(clip_records) + 1, "created_at": datetime.now(timezone.utc).isoformat(),
        "surface": args.surface, "prompt_version": args.prompt_version, "input_mode": args.input_mode,
        "reference_tags": parse_tags(args.reference_tags),
        "previous_run_id": clip_records[-1].get("run_id") if clip_records else None,
        "take_id": args.take_id or None, "variation_id": args.variation_id or None,
        "selection_criterion": args.selection_criterion,
        "change_kind": args.change_kind,
        "changed_variable": args.changed_variable, "failure_signature": args.failure_signature,
        "attempt_budget": args.attempt_budget, "good_enough_criteria": args.good_enough,
        "result_status": args.result_status, "review_route": args.review_route,
        "evidence": args.evidence, "is_synthetic_fixture": args.fixture,
        "output_path": args.output_path or None,
    }
    errors = validate([*records, record], project_dir)
    if errors:
        raise SystemExit("record rejected:\n- " + "\n- ".join(errors))
    write_ledger(ledger_path, [*records, record])

    manifest.setdefault("manifests", {})["generation_runs"] = "05_runtime/generation_runs.jsonl"
    manifest["last_updated"] = record["created_at"]
    write_json(manifest_path, manifest)
    if sequence is not None:
        sequence.setdefault("generation_runs", []).append({
            "run_id": record["run_id"], "clip_id": clip_id, "attempt_index": record["attempt_index"],
            "result_status": record["result_status"], "review_route": record["review_route"],
        })
        sequence["updated_at"] = record["created_at"]
        write_json(sequence_path, sequence)
    with (runtime / "run_log.md").open("a", encoding="utf-8") as log:
        log.write(f"\n## Generation Run Registered\n\n- run_id: {args.run_id}\n- clip_id: {clip_id}\n- changed_variable: {args.changed_variable}\n- result_status: {args.result_status}\n")
    print(json.dumps({"ok": True, "run_id": args.run_id, "ledger": str(ledger_path)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
