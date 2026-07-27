#!/usr/bin/env python3
"""Validate generation-attempt ledgers without claiming that media was generated."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


REQUIRED_FIELDS = {
    "run_id", "project_id", "clip_id", "attempt_index", "created_at", "surface",
    "prompt_version", "input_mode", "reference_tags", "change_kind", "changed_variable",
    "attempt_budget", "good_enough_criteria", "result_status", "review_route",
    "is_synthetic_fixture",
}
ROUTES = {"pending", "KEEP", "POST", "IMAGE_EDIT", "REROLL", "REWRITE", "REBUILD"}
MEDIA_REQUIRED_STATUSES = {"generated", "reviewed", "accepted"}


def resolve_media_path(project_dir: Path, output_path: object) -> Path | None:
    if not isinstance(output_path, str) or not output_path.strip():
        return None
    candidate = Path(output_path)
    resolved = candidate.resolve() if candidate.is_absolute() else (project_dir / candidate).resolve()
    try:
        resolved.relative_to(project_dir.resolve())
    except ValueError as exc:
        raise ValueError(f"output_path escapes project directory: {output_path}") from exc
    return resolved


def load_records(path: Path) -> list[dict]:
    records: list[dict] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {number}: invalid JSON: {exc}") from exc
        if not isinstance(record, dict):
            raise ValueError(f"line {number}: record must be an object")
        records.append(record)
    return records


def validate(records: list[dict], project_dir: Path | None = None) -> list[str]:
    errors: list[str] = []
    seen_ids: set[str] = set()
    grouped: dict[tuple[str, str], list[dict]] = {}
    for index, record in enumerate(records, start=1):
        missing = sorted(REQUIRED_FIELDS - set(record))
        if missing:
            errors.append(f"record {index}: missing {', '.join(missing)}")
            continue
        run_id = record["run_id"]
        if not isinstance(run_id, str) or not run_id:
            errors.append(f"record {index}: run_id must be non-empty")
        elif run_id in seen_ids:
            errors.append(f"record {index}: duplicate run_id {run_id}")
        else:
            seen_ids.add(run_id)
        if not isinstance(record["attempt_index"], int) or record["attempt_index"] < 1:
            errors.append(f"record {index}: attempt_index must be a positive integer")
        if not isinstance(record["attempt_budget"], int) or record["attempt_budget"] < 1:
            errors.append(f"record {index}: attempt_budget must be a positive integer")
        if record["review_route"] not in ROUTES:
            errors.append(f"record {index}: unknown review_route {record['review_route']}")
        if record["result_status"] != "not_run_fixture" and record["is_synthetic_fixture"] is True:
            errors.append(f"record {index}: fixture may not claim a production result")
        if record["is_synthetic_fixture"] and record.get("output_path"):
            errors.append(f"record {index}: fixture may not claim an output_path")
        if not record["is_synthetic_fixture"] and record["result_status"] in MEDIA_REQUIRED_STATUSES:
            if project_dir is None:
                if not record.get("output_path"):
                    errors.append(f"record {index}: {record['result_status']} requires output_path")
            else:
                try:
                    media_path = resolve_media_path(project_dir, record.get("output_path"))
                except ValueError as exc:
                    errors.append(f"record {index}: {exc}")
                    media_path = None
                if media_path is None:
                    errors.append(f"record {index}: {record['result_status']} requires output_path")
                elif not media_path.is_file() or media_path.stat().st_size <= 0:
                    errors.append(f"record {index}: media evidence missing or empty: {record.get('output_path')}")
        if record["result_status"] == "accepted":
            if not record.get("take_id"):
                errors.append(f"record {index}: accepted requires take_id")
            if record.get("review_route") not in {"KEEP", "POST"}:
                errors.append(f"record {index}: accepted requires KEEP or POST route")
        if record["result_status"] in {"planned", "submitted", "generated"} and record.get("review_route") in {"KEEP", "POST"}:
            errors.append(f"record {index}: KEEP/POST requires a completed take review")
        if record["change_kind"] == "seed_only" and record.get("changed_variable") != "seed":
            errors.append(f"record {index}: seed_only requires changed_variable=seed")
        if record["review_route"] == "REROLL" and record["change_kind"] != "seed_only":
            errors.append(f"record {index}: REROLL requires a seed_only change")
        grouped.setdefault((str(record["project_id"]), str(record["clip_id"])), []).append(record)

    for key, clip_records in grouped.items():
        ordered = sorted(clip_records, key=lambda item: item.get("attempt_index", 0))
        expected = 1
        for record in ordered:
            if record.get("attempt_index") != expected:
                errors.append(f"{key[0]}/{key[1]}: attempt indexes must be consecutive from 1")
                break
            expected += 1
        budget = ordered[0].get("attempt_budget", 0) if ordered else 0
        non_fixture = [item for item in ordered if not item.get("is_synthetic_fixture")]
        if len(non_fixture) > budget:
            errors.append(f"{key[0]}/{key[1]}: attempt budget exceeded ({len(non_fixture)} > {budget})")
        signatures: dict[str, int] = {}
        for record in ordered:
            signature = str(record.get("failure_signature", "")).strip()
            if signature:
                signatures[signature] = signatures.get(signature, 0) + 1
                if signatures[signature] >= 3 and record.get("review_route") == "REROLL":
                    errors.append(f"{key[0]}/{key[1]}: repeated failure '{signature}' must escalate beyond REROLL")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a generation_runs.jsonl ledger.")
    parser.add_argument("path", type=Path, help="Ledger file, or a project directory containing 05_runtime/generation_runs.jsonl")
    args = parser.parse_args()
    path = args.path.resolve()
    if path.is_dir():
        path = path / "05_runtime" / "generation_runs.jsonl"
    if not path.exists():
        print(f"Generation run errors:\n- ledger not found: {path}")
        return 1
    try:
        records = load_records(path)
    except ValueError as exc:
        print(f"Generation run errors:\n- {exc}")
        return 1
    errors = validate(records, path.parent.parent)
    if errors:
        print("Generation run errors:")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"Generation run check passed: {len(records)} records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
