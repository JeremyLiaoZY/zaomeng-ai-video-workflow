"""Zero-cost contract simulations for the managed production route."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Mapping

from agent_runtime.production_orchestrator import (
    events_path,
    initialize_run,
    pause_run,
    record_ai_review,
    record_human_review,
    record_stage_output,
    record_visual_candidate,
    record_visual_review,
    register_visual_asset,
    resume_run,
)


REGRESSION_VERSION = "managed-regression-v1"
SCENARIOS: tuple[dict[str, Any], ...] = (
    {
        "scenario_id": "short_drama_no_idea",
        "label": "无想法短剧",
        "input_type": "no_idea",
        "content_mode": "narrative",
        "required_skills": ("universal-intake", "story-development", "storyboard", "motion-prompt"),
    },
    {
        "scenario_id": "commercial_product_campaign",
        "label": "产品广告",
        "input_type": "product_brand",
        "content_mode": "ecommerce_ugc",
        "required_skills": ("campaign-creative", "commerce-ugc", "storyboard", "motion-prompt"),
    },
    {
        "scenario_id": "stylized_animation",
        "label": "风格化动画",
        "input_type": "animation_concept",
        "content_mode": "animation",
        "required_skills": ("animation-direction", "storyboard", "motion-prompt"),
    },
)


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(value), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _stage_artifact(project: Path, stage_id: str, scenario: Mapping[str, Any]) -> Path:
    path = project / "05_runtime" / "managed_regression" / f"{stage_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                f"# {scenario['label']}｜{stage_id}",
                "",
                "本文件只验证托管状态机、Skill 路由、审核分离与停止条件。",
                "它不是实际创作成果，也没有经过语义创作质量审核。",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _review_record(project: Path, stage_id: str, scenario: Mapping[str, Any]) -> Path:
    path = project / "05_runtime" / "managed_regression" / f"{stage_id}.review.json"
    _write_json(
        path,
        {
            "schema_version": "1.0",
            "review_type": "contract_simulation",
            "semantic_review_performed": False,
            "scenario_id": scenario["scenario_id"],
            "stage_id": stage_id,
            "verdict": "approved_for_state_machine_simulation_only",
            "disclosure": "不得当作真实 AI 审片、人工批准或生成证据。",
        },
    )
    return path


def run_scenario(work_root: Path, scenario: Mapping[str, Any]) -> dict[str, Any]:
    project = work_root / str(scenario["scenario_id"])
    runtime = project / "05_runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    _write_json(
        runtime / "project_manifest.json",
        {
            "schema_version": "managed-regression-1.0",
            "project_name": scenario["label"],
            "is_synthetic_fixture": True,
            "simulation_only": True,
        },
    )
    state = initialize_run(
        project,
        work_root,
        {
            "input_type": scenario["input_type"],
            "content_mode": scenario["content_mode"],
            "execution_mode": "simulation",
            "target_image_platform": "gpt-image-2",
            "target_platform": "seedance_2_0",
            "visual_review_required": True,
        },
        actor="managed_regression_runner",
        allow_existing=False,
    )
    stage_ids = [str(stage["stage_id"]) for stage in state["stages"]]
    routed_skills = {
        str(skill)
        for stage in state["stages"]
        for skill in stage.get("producer_skills", [])
    }
    paused_once = False
    for stage_id in stage_ids:
        if stage_id == "directing_packet" and not paused_once:
            pause_run(project, work_root, reason="验证可恢复暂停点", actor="managed_regression_runner")
            state = resume_run(project, work_root, actor="managed_regression_runner")
            paused_once = True
        artifact = _stage_artifact(project, stage_id, scenario)
        state = record_stage_output(
            project,
            work_root,
            stage_id=stage_id,
            artifact_paths=[artifact],
            producer=f"fixture_producer:{stage_id}",
        )
        review = _review_record(project, stage_id, scenario)
        state = record_ai_review(
            project,
            work_root,
            stage_id=stage_id,
            verdict="approved",
            reviewer=f"fixture_reviewer:{stage_id}",
            review_record_path=review,
            reason="仅通过托管状态机契约模拟；未执行语义创作质量审核。",
        )
        if stage_id == "asset_generation_packet":
            asset_id = f"ASSET-{scenario['scenario_id']}"
            state = register_visual_asset(
                project,
                work_root,
                asset_id=asset_id,
                name=f"{scenario['label']}合成资产夹具",
                actor="managed_regression_runner",
            )
            candidate = project / "05_runtime" / "managed_regression" / "synthetic_candidate.json"
            _write_json(
                candidate,
                {
                    "synthetic": True,
                    "provider_called": False,
                    "disclosure": "结构夹具，不是图片。",
                },
            )
            state = record_visual_candidate(
                project,
                work_root,
                asset_id=asset_id,
                candidate_path=candidate,
                producer="fixture_image_producer",
                candidate_mode="synthetic_placeholder",
            )
            state = record_visual_review(
                project,
                work_root,
                asset_id=asset_id,
                verdict="approved",
                reviewer="fixture_visual_reviewer",
                reason="仅验证三次上限与审核分离。",
            )
        state = record_human_review(
            project,
            work_root,
            stage_id=stage_id,
            decision="approved",
            actor="delegated_simulation_gate",
            note="用户授权的零成本结构模拟；不代表人工看过创作内容。",
        )

    event_count = len([line for line in events_path(project).read_text(encoding="utf-8").splitlines() if line.strip()])
    checks = {
        "completed": state.get("status") == "completed",
        "canonical_stage_order": stage_ids
        == [
            "development_packet",
            "literary_script_packet",
            "directing_packet",
            "asset_generation_packet",
            "video_prompt_packet",
        ],
        "required_skills_routed": all(skill in routed_skills for skill in scenario["required_skills"]),
        "pause_resume_preserved": paused_once,
        "zero_external_calls": state.get("external_calls_allowed") is False,
        "zero_paid_generation": state.get("paid_generation_allowed") is False,
        "stopped_after_video_prompt": state.get("next_action", {}).get("action") == "stop_at_video_prompt_human_gate",
        "event_ledger_complete": event_count == state.get("event_sequence"),
    }
    return {
        "scenario_id": scenario["scenario_id"],
        "label": scenario["label"],
        "passed": all(checks.values()),
        "checks": checks,
        "stage_ids": stage_ids,
        "routed_skills": sorted(routed_skills),
        "event_count": event_count,
        "disclosure": "零成本结构模拟；未调用 LLM、图片模型或视频模型。",
    }


def run_managed_regressions() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="zaomengcang-managed-regression-") as temp_dir:
        work_root = Path(temp_dir) / "work"
        work_root.mkdir()
        scenarios = [run_scenario(work_root, scenario) for scenario in SCENARIOS]
    return {
        "version": REGRESSION_VERSION,
        "passed": all(scenario["passed"] for scenario in scenarios),
        "scenario_count": len(scenarios),
        "scenarios": scenarios,
        "provider_calls": 0,
        "persistent_project_files_created": 0,
        "disclosure": "全部夹具在临时目录运行并已自动清理。",
    }
