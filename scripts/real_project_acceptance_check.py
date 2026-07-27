#!/usr/bin/env python3
"""Verify evidence for a real, human-reviewed AIGC video project.

This command never renders media. It rejects fixture-only projects so a local
prompt or scaffold run cannot be reported as a real-project acceptance.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

try:  # Works when imported by tests as scripts.real_project_acceptance_check.
    from .generation_run_check import load_records, validate as validate_generation_runs
    from .media_evidence_check import validate_project as validate_media_evidence
    from .review_gate_state import normalize_gate
except ImportError:  # Works when executed directly from the scripts directory.
    from generation_run_check import load_records, validate as validate_generation_runs
    from media_evidence_check import validate_project as validate_media_evidence
    from review_gate_state import normalize_gate


MEDIA_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}
REQUIRED_GATES = ("story_packet", "asset_packet", "shot_keyframe_packet", "video_delivery_packet")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve_output_path(project_dir: Path, value: object) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value)
    return path if path.is_absolute() else project_dir / path


def expected_clip_ids(project_dir: Path) -> list[str]:
    state_path = project_dir / "05_runtime" / "sequence_project_state.json"
    if not state_path.exists():
        return []
    state = read_json(state_path)
    return [str(clip.get("clip_id")) for clip in state.get("clips", []) if clip.get("clip_id")]


def evaluate(project_dir: Path) -> dict:
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    if not manifest_path.exists():
        return {"ok": False, "issues": ["project_manifest_missing"]}
    manifest = read_json(manifest_path)
    issues: list[str] = []
    if manifest.get("is_synthetic_fixture", False):
        issues.append("synthetic_fixture_cannot_pass_real_acceptance")
    gate_status: dict[str, dict[str, str]] = {}
    for gate_name in REQUIRED_GATES:
        gate = manifest.get("review_gates", {}).get(gate_name, {})
        state = normalize_gate(gate)
        gate_status[gate_name] = {
            "validation_pass": state["validation_pass"],
            "semantic_ai_review": state["semantic_ai_review"],
            "ai_review": str(gate.get("ai_review", "pending")),
            "human_review": state["human_review"],
            "semantic_source": state["semantic_source"],
        }
        if not state["fully_approved"]:
            issues.append(f"review_gate_not_fully_approved:{gate_name}")

    if manifest.get("delivery", {}).get("scope") != "finished_media":
        issues.append("delivery_scope_not_finished_media")
    if manifest.get("delivery", {}).get("status") != "done":
        issues.append("delivery_status_not_done")

    issues.extend(f"media_evidence:{item}" for item in validate_media_evidence(project_dir, require_assets=True, require_videos=True))

    ledger_path = project_dir / "05_runtime" / "generation_runs.jsonl"
    records: list[dict] = []
    if not ledger_path.exists():
        issues.append("generation_runs_ledger_missing")
    else:
        try:
            records = load_records(ledger_path)
        except ValueError as exc:
            issues.append(f"generation_runs_unreadable:{exc}")
        else:
            issues.extend(f"generation_run_invalid:{item}" for item in validate_generation_runs(records, project_dir))

    accepted_by_clip: dict[str, list[dict]] = {}
    fixture_runs = 0
    for record in records:
        if record.get("is_synthetic_fixture"):
            fixture_runs += 1
            continue
        if record.get("result_status") != "accepted":
            continue
        if record.get("review_route") not in {"KEEP", "POST"}:
            issues.append(f"accepted_run_has_nonfinal_route:{record.get('run_id', 'unknown')}")
            continue
        if not isinstance(record.get("evidence"), str) or not record["evidence"].strip():
            issues.append(f"accepted_run_missing_evidence:{record.get('run_id', 'unknown')}")
            continue
        output_path = resolve_output_path(project_dir, record.get("output_path"))
        if output_path is None or not output_path.exists():
            issues.append(f"accepted_run_output_missing:{record.get('run_id', 'unknown')}")
            continue
        if output_path.suffix.lower() not in MEDIA_EXTENSIONS:
            issues.append(f"accepted_run_output_not_video:{record.get('run_id', 'unknown')}")
            continue
        accepted_by_clip.setdefault(str(record.get("clip_id", "")), []).append(
            {"run_id": record.get("run_id"), "output_path": str(output_path), "review_route": record.get("review_route")}
        )

    clips = expected_clip_ids(project_dir)
    if not clips:
        issues.append("sequence_clips_missing")
    else:
        for clip_id in clips:
            if not accepted_by_clip.get(clip_id):
                issues.append(f"accepted_real_media_missing_for:{clip_id}")

    return {
        "ok": not issues,
        "project_name": manifest.get("project_name", ""),
        "project_id": manifest.get("project_id", ""),
        "expected_clip_ids": clips,
        "review_gates": gate_status,
        "generation_run_count": len(records),
        "fixture_run_count": fixture_runs,
        "accepted_real_media_by_clip": accepted_by_clip,
        "issues": issues,
    }


def build_markdown(report: dict) -> str:
    lines = ["# Real Project Acceptance Report", "", "## Result", "", f"- accepted: {'yes' if report['ok'] else 'no'}"]
    if report.get("project_name"):
        lines.append(f"- project_name: {report['project_name']}")
    lines.extend([f"- generation_runs: {report.get('generation_run_count', 0)}", f"- fixture_runs_excluded: {report.get('fixture_run_count', 0)}", "", "## Review Gates", ""])
    for gate_name, gate in report.get("review_gates", {}).items():
        lines.append(
            f"- {gate_name}: validation={gate['validation_pass']} / "
            f"semantic_ai={gate['semantic_ai_review']} / human={gate['human_review']}"
        )
    lines.extend(["", "## Accepted Real Media", ""])
    for clip_id in report.get("expected_clip_ids", []):
        runs = report.get("accepted_real_media_by_clip", {}).get(clip_id, [])
        if not runs:
            lines.append(f"- {clip_id}: missing")
        for run in runs:
            lines.append(f"- {clip_id}: {run['run_id']} → {run['output_path']} ({run['review_route']})")
    lines.extend(["", "## Blocking Issues", ""])
    lines.extend(f"- {issue}" for issue in report.get("issues", []))
    if not report.get("issues"):
        lines.append("- none")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify that a project has real accepted media, not only prompt or fixture evidence.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()
    project_dir = args.project_dir.resolve()
    report = evaluate(project_dir)
    delivery_dir = project_dir / "06_delivery"
    delivery_dir.mkdir(parents=True, exist_ok=True)
    write_json(delivery_dir / "real_project_acceptance_report.json", report)
    (delivery_dir / "real_project_acceptance_report.md").write_text(build_markdown(report), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
