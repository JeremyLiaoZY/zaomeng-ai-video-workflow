#!/usr/bin/env python3
"""Create one no-provider, structure-only acceptance fixture end to end."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_runtime.production_orchestrator import (
    events_path,
    initialize_run,
    pause_run,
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
PROJECT_DIR = WORK_ROOT / "audit_smoke" / "production_orchestrator_no_idea_simulation_2026-07-19"


def write_text(relative: str, content: str) -> str:
    path = PROJECT_DIR / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return relative


def write_json(relative: str, payload: Any) -> str:
    return write_text(relative, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def record_approved_packet(stage_id: str, index: int) -> dict[str, Any]:
    packet = write_text(
        f"packets/{index:02d}_{stage_id}.md",
        "\n".join([
            f"# {stage_id}",
            "",
            "SIMULATION_ONLY / NO_PROVIDER_CALL / NOT_CREATIVE_QUALITY_EVIDENCE",
            "",
            "This file proves packet routing and file registration only.",
        ]) + "\n",
    )
    review = write_json(
        f"reviews/{index:02d}_{stage_id}_ai_review.json",
        {
            "simulation_only": True,
            "stage_id": stage_id,
            "reviewer": f"independent_fixture_reviewer_{index}",
            "verdict": "approved",
            "scope": "structure_and_routing_only",
            "creative_quality_evaluated": False,
        },
    )
    record_stage_output(
        PROJECT_DIR,
        WORK_ROOT,
        stage_id=stage_id,
        artifact_paths=[packet],
        producer=f"fixture_producer_{index}",
    )
    record_ai_review(
        PROJECT_DIR,
        WORK_ROOT,
        stage_id=stage_id,
        verdict="approved",
        reviewer=f"independent_fixture_reviewer_{index}",
        review_record_path=review,
        reason="Structure-only fixture passed deterministic review.",
    )
    return record_human_review(
        PROJECT_DIR,
        WORK_ROOT,
        stage_id=stage_id,
        decision="approved",
        actor="synthetic_human_gate",
        note="SIMULATION_ONLY: transition accepted for state-machine verification.",
    )


def main() -> int:
    if PROJECT_DIR.exists():
        raise SystemExit(f"refusing to overwrite existing simulation fixture: {PROJECT_DIR}")
    (PROJECT_DIR / "05_runtime").mkdir(parents=True)
    write_json(
        "05_runtime/project_manifest.json",
        {
            "schema_version": "simulation-1.0",
            "project_id": "project_0123456789abcdefabcd",
            "project_name": "无想法到 Seedance 提示词零成本调度模拟",
            "status": "synthetic_fixture",
            "current_stage": "orchestrator_simulation",
            "paid_generation_authorized": False,
            "simulation_only": True,
        },
    )
    write_json(
        ".synthetic_fixture.json",
        {
            "synthetic": True,
            "provider_calls": False,
            "generated_media": False,
            "creative_quality_evidence": False,
            "purpose": "Verify routing, review limits, pause/resume, human intervention, and trace persistence.",
        },
    )

    initialize_run(
        PROJECT_DIR,
        WORK_ROOT,
        {
            "input_type": "no_idea",
            "content_mode": "narrative",
            "execution_mode": "simulation",
            "target_image_platform": "gpt-image-2",
            "target_platform": "seedance_2_0",
            "visual_review_required": True,
        },
        actor="simulation_runner",
        allow_existing=False,
    )

    for index, stage_id in enumerate(
        ("development_packet", "literary_script_packet", "directing_packet"),
        start=1,
    ):
        record_approved_packet(stage_id, index)

    pause_run(PROJECT_DIR, WORK_ROOT, reason="Synthetic interruption after directing approval.", actor="simulation_runner")
    resume_run(PROJECT_DIR, WORK_ROOT, actor="simulation_runner")

    asset_packet = write_text(
        "packets/04_asset_generation_packet.md",
        "# asset_generation_packet\n\nSIMULATION_ONLY\n\n"
        "Registers GPT Image 2 prompt responsibilities and synthetic candidate slots; it does not generate media.\n",
    )
    asset_review = write_json(
        "reviews/04_asset_generation_packet_ai_review.json",
        {
            "simulation_only": True,
            "stage_id": "asset_generation_packet",
            "reviewer": "independent_asset_prompt_reviewer",
            "verdict": "approved",
            "scope": "prompt_structure_only",
        },
    )
    record_stage_output(
        PROJECT_DIR,
        WORK_ROOT,
        stage_id="asset_generation_packet",
        artifact_paths=[asset_packet],
        producer="asset_prompt_fixture_producer",
    )
    record_ai_review(
        PROJECT_DIR,
        WORK_ROOT,
        stage_id="asset_generation_packet",
        verdict="approved",
        reviewer="independent_asset_prompt_reviewer",
        review_record_path=asset_review,
        reason="Asset prompt structure passed; visual candidates remain required.",
    )
    register_visual_asset(
        PROJECT_DIR,
        WORK_ROOT,
        asset_id="CHAR-001",
        name="主角基础身份板",
        actor="simulation_runner",
    )
    register_visual_asset(
        PROJECT_DIR,
        WORK_ROOT,
        asset_id="SCENE-001",
        name="服务剧情的全场空间母图",
        actor="simulation_runner",
    )

    char_candidate = write_json(
        "synthetic_candidates/CHAR-001_cycle1_attempt1.json",
        {"synthetic_placeholder": True, "generated_media": False, "asset_id": "CHAR-001"},
    )
    record_visual_candidate(
        PROJECT_DIR,
        WORK_ROOT,
        asset_id="CHAR-001",
        candidate_path=char_candidate,
        producer="synthetic_image_candidate_producer",
        candidate_mode="synthetic_placeholder",
    )
    record_visual_review(
        PROJECT_DIR,
        WORK_ROOT,
        asset_id="CHAR-001",
        verdict="approved",
        reviewer="independent_vlm_fixture",
        reason="Synthetic contract fields complete; no visual quality claim.",
    )

    for attempt in range(1, 4):
        scene_candidate = write_json(
            f"synthetic_candidates/SCENE-001_cycle1_attempt{attempt}.json",
            {
                "synthetic_placeholder": True,
                "generated_media": False,
                "asset_id": "SCENE-001",
                "cycle": 1,
                "attempt": attempt,
            },
        )
        record_visual_candidate(
            PROJECT_DIR,
            WORK_ROOT,
            asset_id="SCENE-001",
            candidate_path=scene_candidate,
            producer=f"synthetic_scene_producer_{attempt}",
            candidate_mode="synthetic_placeholder",
        )
        record_visual_review(
            PROJECT_DIR,
            WORK_ROOT,
            asset_id="SCENE-001",
            verdict="rejected",
            reviewer=f"independent_scene_vlm_{attempt}",
            reason=f"Synthetic rejection {attempt}: verify bounded retry and exact asset alert.",
        )

    record_visual_human_decision(
        PROJECT_DIR,
        WORK_ROOT,
        asset_id="SCENE-001",
        decision="revise",
        actor="synthetic_human_gate",
        correction="新一轮必须强化剧情动线、出入口和人物站位的可读性。",
    )
    corrected_scene = write_json(
        "synthetic_candidates/SCENE-001_cycle2_attempt1.json",
        {
            "synthetic_placeholder": True,
            "generated_media": False,
            "asset_id": "SCENE-001",
            "cycle": 2,
            "attempt": 1,
            "applied_correction": "narrative_blocking_readability",
        },
    )
    record_visual_candidate(
        PROJECT_DIR,
        WORK_ROOT,
        asset_id="SCENE-001",
        candidate_path=corrected_scene,
        producer="synthetic_scene_producer_cycle2",
        candidate_mode="synthetic_placeholder",
    )
    record_visual_review(
        PROJECT_DIR,
        WORK_ROOT,
        asset_id="SCENE-001",
        verdict="approved",
        reviewer="independent_scene_vlm_cycle2",
        reason="Synthetic correction field is present; no visual quality claim.",
    )
    record_human_review(
        PROJECT_DIR,
        WORK_ROOT,
        stage_id="asset_generation_packet",
        decision="approved",
        actor="synthetic_human_gate",
        note="SIMULATION_ONLY: visual-loop state transitions verified.",
    )

    final_state = record_approved_packet("video_prompt_packet", 5)
    event_records = [json.loads(line) for line in events_path(PROJECT_DIR).read_text(encoding="utf-8").splitlines() if line.strip()]
    asset_stage = next(stage for stage in final_state["stages"] if stage["stage_id"] == "asset_generation_packet")
    scene_state = asset_stage["visual_assets"]["SCENE-001"]
    checks = {
        "completed_at_seedance_prompt_human_gate": final_state["status"] == "completed" and final_state["next_action"]["action"] == "stop_at_video_prompt_human_gate",
        "canonical_five_stage_route": [stage["stage_id"] for stage in final_state["stages"]] == [
            "development_packet",
            "literary_script_packet",
            "directing_packet",
            "asset_generation_packet",
            "video_prompt_packet",
        ],
        "pause_and_resume_recorded": {"production_run_paused", "production_run_resumed"}.issubset({event["event_type"] for event in event_records}),
        "three_attempt_human_stop_recorded": scene_state["cycle"] == 2 and len(scene_state["candidate_history"]) == 4,
        "exact_scene_asset_was_recovered": scene_state["asset_id"] == "SCENE-001" and scene_state["status"] == "approved",
        "event_ledger_complete": len(event_records) == final_state["event_sequence"],
        "no_external_or_paid_execution": not final_state["external_calls_allowed"] and not final_state["paid_generation_allowed"],
        "no_generated_media_claim": all(item["latest_candidate_mode"] == "synthetic_placeholder" for item in asset_stage["visual_assets"].values()),
    }
    report = {
        "schema_version": "1.0",
        "record_type": "production_orchestrator_simulation_acceptance",
        "simulation_only": True,
        "creative_quality_evidence": False,
        "provider_calls": False,
        "project_dir": str(PROJECT_DIR),
        "run_id": final_state["run_id"],
        "checks": checks,
        "passed": all(checks.values()),
        "event_count": len(event_records),
        "final_next_action": final_state["next_action"],
    }
    write_json("06_delivery/simulation_acceptance_report.json", report)
    write_text(
        "06_delivery/simulation_acceptance_report.md",
        "# 零成本自动调度模拟验收\n\n"
        "SIMULATION_ONLY / NO_PROVIDER_CALL / NOT_CREATIVE_QUALITY_EVIDENCE\n\n"
        + "\n".join(f"- {'PASS' if passed else 'FAIL'}: `{name}`" for name, passed in checks.items())
        + f"\n\n事件数：{len(event_records)}\n",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
