#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path

from prompt_lint_mvp import scan as prompt_lint_scan
from sequence_project_state_check import validate_project as validate_sequence_project
from continuity_chain_check import validate as validate_continuity_chain
from media_evidence_check import validate_project as validate_media_evidence
from review_gate_state import gate_blockers, normalize_gate


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def gate_summary(manifest: dict, gate_name: str) -> dict:
    gate = manifest.get("review_gates", {}).get(gate_name, {})
    state = normalize_gate(gate)
    return {
        "validation_pass": state["validation_pass"],
        "semantic_ai_review": state["semantic_ai_review"],
        "ai_review": gate.get("ai_review", "pending"),
        "human_review": state["human_review"],
        "semantic_source": state["semantic_source"],
        "legacy_compatibility": state["legacy_compatibility"],
    }


def check_paths(project_dir: Path, paths: list[str]) -> list[dict]:
    results = []
    for rel in paths:
        path = project_dir / rel
        results.append(
            {
                "path": rel,
                "exists": path.exists(),
            }
        )
    return results


def determine_final_ready(
    manifest: dict,
    required_files: list[dict],
    prompt_lint_issues: list[str],
    sequence_errors: list[str],
    continuity_errors: list[str],
    media_evidence_errors: list[str] | None = None,
) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if manifest.get("is_synthetic_fixture", False):
        issues.append("synthetic fixture cannot be render_ready")
    for item in required_files:
        if not item["exists"]:
            issues.append(f"required file missing: {item['path']}")
    for gate_name in ("story_packet", "asset_packet", "shot_keyframe_packet", "video_delivery_packet"):
        gate = manifest.get("review_gates", {}).get(gate_name, {})
        issues.extend(gate_blockers(gate, gate_name))
    if manifest.get("delivery", {}).get("status") != "ready_to_render":
        issues.append(f"delivery.status={manifest.get('delivery', {}).get('status', 'missing')} is not ready_to_render")
    if prompt_lint_issues:
        issues.append("prompt_lint has findings")
    if sequence_errors:
        issues.append("sequence_project_state has validation errors")
    if continuity_errors:
        issues.append("continuity_chain has validation errors")
    if media_evidence_errors:
        issues.append("media_evidence has validation errors")
    return (not issues, issues)


def derive_recommended_actions(report: dict) -> list[str]:
    actions: list[str] = []
    prompt_issues = report["prompt_lint_issues"]
    if prompt_issues:
        if all("/video_prompt_seedance.txt" in item for item in prompt_issues):
            actions.append("运行 scripts/repair_seedance_prompt_shell_mvp.py 修复旧版 Seedance prompt 壳。")
        else:
            actions.append("先处理 prompt_lint 报告里的控制词泄漏、占位符或缺栏问题。")

    video_gate = report["review_gates"].get("video_delivery_packet", {})
    if video_gate.get("validation_pass") != "passed":
        actions.append("先运行 prepare_review_request.py + run_packet_review_mvp.py 完成确定性结构验证。")
    elif video_gate.get("semantic_ai_review") != "passed":
        actions.append("由独立 reviewer 完成语义审核，再用 record_semantic_ai_review.py 登记带证据的结果。")
    elif video_gate.get("human_review") != "approved":
        actions.append("独立语义 AI 审核通过后，运行 approve_human_review.py 完成人工放行。")
    if report["delivery_status"] != "ready_to_render" and video_gate.get("human_review") == "approved":
        actions.append("确认 delivery.status 进入 ready_to_render，再执行真正渲染。")
    if report["sequence_state_errors"] or report["continuity_chain_errors"]:
        actions.append("先修复 sequence_project_state / continuity_chain 的结构或承接错误，再继续出片。")
    if report.get("media_evidence_errors"):
        actions.append("修正 manifest 状态或补齐真实媒体证据；不得把 planned/prompt-only 条目标成 generated/accepted。")
    if not actions:
        actions.append("当前项目已通过主要 QC，可进入 render gate 或人工复核。")
    return actions


def build_markdown(report: dict) -> str:
    lines = [
        "# Final QC Report",
        "",
        "## Summary",
        "",
        f"- project_name: {report['project_name']}",
        f"- current_stage: {report['current_stage']}",
        f"- delivery_status: {report['delivery_status']}",
        f"- delivery_scope: {report.get('delivery_scope', 'render_handoff')}",
        f"- render_ready: {'yes' if report['render_ready'] else 'no'}",
        "",
        "## Review Gates",
        "",
    ]
    for gate_name, gate in report["review_gates"].items():
        compatibility = " / source=legacy_ai_review" if gate.get("legacy_compatibility") else ""
        lines.append(
            f"- {gate_name}: validation={gate['validation_pass']} / "
            f"semantic_ai={gate['semantic_ai_review']} / human={gate['human_review']}{compatibility}"
        )
    lines.extend(["", "## Required Files", ""])
    for item in report["required_files"]:
        lines.append(f"- [{'x' if item['exists'] else ' '}] {item['path']}")
    lines.extend(
        [
            "",
            "## Validator Results",
            "",
            f"- prompt_lint: {'pass' if not report['prompt_lint_issues'] else 'fail'}",
            f"- sequence_project_state_check: {'pass' if not report['sequence_state_errors'] else 'fail'}",
            f"- continuity_chain_check: {'pass' if not report['continuity_chain_errors'] else 'fail'}",
            f"- media_evidence_check: {'pass' if not report.get('media_evidence_errors') else 'fail'}",
        ]
    )
    if report["prompt_lint_issues"]:
        lines.extend(["", "### Prompt Lint Issues", ""])
        lines.extend([f"- {item}" for item in report["prompt_lint_issues"]])
    if report["sequence_state_errors"]:
        lines.extend(["", "### Sequence State Errors", ""])
        lines.extend([f"- {item}" for item in report["sequence_state_errors"]])
    if report["continuity_chain_errors"]:
        lines.extend(["", "### Continuity Errors", ""])
        lines.extend([f"- {item}" for item in report["continuity_chain_errors"]])
    if report["continuity_chain_warnings"]:
        lines.extend(["", "### Continuity Warnings", ""])
        lines.extend([f"- {item}" for item in report["continuity_chain_warnings"]])
    if report.get("media_evidence_errors"):
        lines.extend(["", "### Media Evidence Errors", ""])
        lines.extend([f"- {item}" for item in report["media_evidence_errors"]])
    lines.extend(["", "## Recommended Actions", ""])
    lines.extend([f"- {item}" for item in report["recommended_actions"]])
    lines.extend(["", "## Render Gate Decision", ""])
    lines.extend([f"- {item}" for item in report["render_blockers"]] or ["- no blockers"])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a final delivery-side QC summary report.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    manifest = read_json(manifest_path)

    required_paths = [
            "04_exports/video_packet.md",
            "04_exports/full_prompt_pack.md",
            "04_videos/video_manifest.json",
            "06_delivery/delivery_checklist.md",
            "05_runtime/review_verdict.json",
            "05_runtime/human_review.md",
    ]
    required_paths.extend(
        rel for rel in manifest.get("stage_outputs", {}).values()
        if isinstance(rel, str) and rel.strip()
    )
    required_files = check_paths(project_dir, list(dict.fromkeys(required_paths)))

    prompt_lint_issues = prompt_lint_scan(project_dir)
    sequence_state_errors: list[str] = []
    continuity_chain_errors: list[str] = []
    continuity_chain_warnings: list[str] = []
    delivery_scope = manifest.get("delivery", {}).get("scope", "render_handoff")
    if manifest.get("pipeline", {}).get("sequence_state_enabled", False):
        seq_path = project_dir / "05_runtime" / "sequence_project_state.json"
        if seq_path.exists():
            sequence_state_errors = validate_sequence_project(seq_path)
            continuity_chain_errors, continuity_chain_warnings = validate_continuity_chain(seq_path)
        else:
            sequence_state_errors = ["sequence_project_state.json missing while sequence mode is enabled"]

    media_evidence_errors = validate_media_evidence(
        project_dir,
        require_assets=delivery_scope == "finished_media",
        require_videos=delivery_scope == "finished_media",
    )

    render_ready, render_blockers = determine_final_ready(
        manifest, required_files, prompt_lint_issues, sequence_state_errors, continuity_chain_errors, media_evidence_errors
    )

    report = {
        "project_name": manifest.get("project_name", ""),
        "current_stage": manifest.get("current_stage", ""),
        "delivery_status": manifest.get("delivery", {}).get("status", "draft"),
        "review_gates": {
            gate: gate_summary(manifest, gate)
            for gate in ["story_packet", "asset_packet", "shot_keyframe_packet", "video_delivery_packet"]
        },
        "required_files": required_files,
        "prompt_lint_issues": prompt_lint_issues,
        "sequence_state_errors": sequence_state_errors,
        "continuity_chain_errors": continuity_chain_errors,
        "continuity_chain_warnings": continuity_chain_warnings,
        "delivery_scope": delivery_scope,
        "media_evidence_errors": media_evidence_errors,
        "render_ready": render_ready,
        "render_blockers": render_blockers,
    }
    report["recommended_actions"] = derive_recommended_actions(report)

    qc_json_path = project_dir / "06_delivery" / "final_qc_report.json"
    qc_md_path = project_dir / "06_delivery" / "final_qc_report.md"
    write_json(qc_json_path, report)
    qc_md_path.write_text(build_markdown(report), encoding="utf-8")

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Final QC Report Generated\n\n"
            f"- render_ready: {'yes' if render_ready else 'no'}\n"
            f"- report_json: {qc_json_path}\n"
            f"- report_md: {qc_md_path}\n"
        )

    print(
        json.dumps(
            {
                "ok": render_ready,
                "report_generated": True,
                "project_dir": str(project_dir),
                "render_ready": render_ready,
                "issue_count": len(render_blockers) + len(prompt_lint_issues) + len(sequence_state_errors) + len(continuity_chain_errors) + len(media_evidence_errors),
                "report_json": str(qc_json_path),
                "report_md": str(qc_md_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if render_ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
