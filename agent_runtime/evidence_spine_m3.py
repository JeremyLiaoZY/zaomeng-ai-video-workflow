"""Advisory-only M3 joins for synthetic evidence-spine fixtures.

This module reads run, Take and review records and returns a report. It never
writes project packets, changes review state, selects a Take, or calls a tool.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from agent_runtime.evidence_spine import project_identity, resolve_project_dir


M3_VERSION = "0.1"
SYNTHETIC_MARKER = ".synthetic_fixture.json"


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"missing required fixture file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid fixture JSON: {path}") from exc


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError as exc:
        raise ValueError(f"missing required fixture file: {path}") from exc
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSONL at {path}:{line_number}") from exc
        if not isinstance(item, dict):
            raise ValueError(f"JSON object required at {path}:{line_number}")
        records.append(item)
    return records


def _as_records(value: Any, label: str) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
        return value
    raise ValueError(f"{label} must be a JSON object or array of objects")


def record_fingerprint(record: dict[str, Any]) -> str:
    """Return a stable content fingerprint for advisory dependency checks."""
    payload = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _normalize_project_id(value: object, identity: dict[str, Any]) -> str | None:
    candidate = str(value or "").strip()
    if not candidate:
        return None
    if candidate in {identity["project_id"], identity["manifest_project_id"]}:
        return identity["project_id"]
    return candidate


def _issue(code: str, severity: str, detail: str, **refs: str) -> dict[str, str]:
    return {"code": code, "severity": severity, "detail": detail, **refs}


def build_advisory_join_report(
    project_dir: Path,
    work_root: Path,
    *,
    runs_path: Path,
    takes_path: Path,
    reviews_path: Path,
) -> dict[str, Any]:
    """Join synthetic run/Take/review fixture records without mutating them."""
    resolved_project = resolve_project_dir(project_dir, work_root)
    marker = resolved_project / SYNTHETIC_MARKER
    if not marker.is_file():
        raise ValueError("M3 accepts synthetic fixtures only; marker is missing")
    identity = project_identity(resolved_project, work_root)
    runs = _read_jsonl(runs_path)
    takes = _as_records(_read_json(takes_path), "takes")
    reviews = _as_records(_read_json(reviews_path), "reviews")

    run_by_id: dict[str, dict[str, Any]] = {}
    issues: list[dict[str, str]] = []
    for run in runs:
        run_id = str(run.get("run_id") or "").strip()
        if not run_id:
            issues.append(_issue("RUN_ID_MISSING", "blocker", "A run record has no run_id."))
            continue
        if run_id in run_by_id:
            issues.append(_issue("RUN_ID_DUPLICATE", "blocker", "More than one run uses the same run_id.", run_id=run_id))
            continue
        run_by_id[run_id] = run

    joins: list[dict[str, Any]] = []
    take_by_id: dict[str, dict[str, Any]] = {}
    for take in takes:
        take_id = str(take.get("take_id") or "").strip()
        run_id = str(take.get("generation_run_id") or "").strip()
        join_issues: list[dict[str, str]] = []
        if not take_id:
            join_issues.append(_issue("TAKE_ID_MISSING", "blocker", "A Take has no take_id."))
        elif take_id in take_by_id:
            join_issues.append(_issue("TAKE_ID_DUPLICATE", "blocker", "More than one Take uses the same take_id.", take_id=take_id))
        else:
            take_by_id[take_id] = take

        normalized_project = _normalize_project_id(take.get("project_id"), identity)
        if normalized_project != identity["project_id"]:
            join_issues.append(_issue("TAKE_PROJECT_MISMATCH", "blocker", "Take is outside the resolved project.", take_id=take_id))

        run = run_by_id.get(run_id)
        if run is None:
            join_issues.append(_issue("TAKE_RUN_MISSING", "blocker", "Take references an unavailable run.", take_id=take_id, run_id=run_id))
        else:
            normalized_run_project = _normalize_project_id(run.get("project_id"), identity)
            if normalized_run_project != identity["project_id"]:
                join_issues.append(_issue("RUN_PROJECT_MISMATCH", "blocker", "Run is outside the resolved project.", run_id=run_id))
            expected = record_fingerprint(run)
            if take.get("source_run_fingerprint") != expected:
                join_issues.append(_issue("TAKE_STALE_RUN", "stale", "Take does not match the current source run version.", take_id=take_id, run_id=run_id))
            if take.get("trace_id") != run.get("trace_id"):
                join_issues.append(_issue("TAKE_TRACE_INCOMPLETE", "stale", "Take and run do not share one trace_id.", take_id=take_id, run_id=run_id))

        joins.append({
            "take_id": take_id,
            "generation_run_id": run_id,
            "status": "CURRENT" if not join_issues else "NEEDS_REVIEW",
            "issues": join_issues,
        })

    for review in reviews:
        take_id = str(review.get("take_id") or "").strip()
        take = take_by_id.get(take_id)
        if take is None:
            issues.append(_issue("REVIEW_TAKE_MISSING", "blocker", "Review references an unavailable Take.", take_id=take_id))
            continue
        run = run_by_id.get(str(take.get("generation_run_id") or "").strip())
        if run is None:
            continue
        expected_take = record_fingerprint(take)
        if review.get("source_take_fingerprint") != expected_take:
            issues.append(_issue("REVIEW_STALE_TAKE", "stale", "Review does not match the current Take version.", take_id=take_id))
        if review.get("trace_id") != take.get("trace_id"):
            issues.append(_issue("REVIEW_TRACE_INCOMPLETE", "stale", "Review and Take do not share one trace_id.", take_id=take_id))
        normalized_review_project = _normalize_project_id(review.get("project_id"), identity)
        if normalized_review_project != identity["project_id"]:
            issues.append(_issue("REVIEW_PROJECT_MISMATCH", "blocker", "Review is outside the resolved project.", take_id=take_id))

    all_issues = issues + [item for join in joins for item in join["issues"]]
    return {
        "version": M3_VERSION,
        "record_type": "m3_advisory_join_report",
        "advisory_only": True,
        "promotion_permitted": False,
        "project_id": identity["project_id"],
        "active_project_key": identity["active_project_key"],
        "fixture_marker": marker.name,
        "joins": joins,
        "review_count": len(reviews),
        "issues": all_issues,
        "blocker_count": sum(1 for item in all_issues if item["severity"] == "blocker"),
        "stale_count": sum(1 for item in all_issues if item["severity"] == "stale"),
        "next_action": "human_review_required" if all_issues else "advisory_join_complete",
    }
