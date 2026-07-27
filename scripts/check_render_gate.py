#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path

from prompt_lint_mvp import scan as prompt_lint_scan
from sequence_project_state_check import validate_project as validate_sequence_project
from continuity_chain_check import validate as validate_continuity_chain
from voice_chain_check import validate_project as validate_voice_chain
from review_gate_state import gate_blockers, normalize_gate


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Check whether rendering is allowed for the current project state.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument(
        "--gate",
        choices=["asset_packet", "shot_keyframe_packet", "video_delivery_packet"],
        default="video_delivery_packet",
    )
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    manifest = read_json(project_dir / "05_runtime" / "project_manifest.json")
    gate = manifest.get("review_gates", {}).get(args.gate, {})
    review_state = normalize_gate(gate)

    issues = gate_blockers(gate, args.gate)
    if issues:
        issues.append("ai_and_human_review_not_both_approved")

    if args.gate == "video_delivery_packet":
        delivery_status = manifest.get("delivery", {}).get("status", "draft")
        if delivery_status != "ready_to_render":
            issues.append(f"delivery_status_not_ready_to_render:{delivery_status}")

        full_prompt_pack = project_dir / "04_exports" / "full_prompt_pack.md"
        video_manifest = project_dir / "04_videos" / "video_manifest.json"
        if not full_prompt_pack.exists():
            issues.append("full_prompt_pack_missing")
        if not video_manifest.exists():
            issues.append("video_manifest_missing")
        else:
            try:
                video_manifest_data = read_json(video_manifest)
                if not video_manifest_data.get("items"):
                    issues.append("video_manifest_has_no_items")
            except Exception as exc:
                issues.append(f"video_manifest_unreadable:{exc}")

        prompt_lint_issues = prompt_lint_scan(project_dir)
        if prompt_lint_issues:
            issues.extend([f"prompt_lint:{item}" for item in prompt_lint_issues])

        voice_errors, _voice_warnings = validate_voice_chain(project_dir, require_human_approval=True)
        issues.extend([f"voice_chain:{item}" for item in voice_errors])

        if manifest.get("pipeline", {}).get("sequence_state_enabled", False):
            seq_path = project_dir / "05_runtime" / "sequence_project_state.json"
            if not seq_path.exists():
                issues.append("sequence_state_missing")
            else:
                issues.extend([f"sequence_state:{item}" for item in validate_sequence_project(seq_path)])
                chain_errors, chain_warnings = validate_continuity_chain(seq_path)
                issues.extend([f"continuity_chain:{item}" for item in chain_errors])
                issues.extend([f"continuity_warning:{item}" for item in chain_warnings])

    ok = not issues
    result = {
        "ok": ok,
        "gate": args.gate,
        "validation_pass": review_state["validation_pass"],
        "semantic_ai_review": review_state["semantic_ai_review"],
        "human_review": review_state["human_review"],
        "ai_review": gate.get("ai_review", "pending"),
        "review_state_source": review_state["semantic_source"],
        "issues": issues,
        "message": "render_allowed" if ok else "render_blocked_until_final_gate_and_qc_pass",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))

    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
