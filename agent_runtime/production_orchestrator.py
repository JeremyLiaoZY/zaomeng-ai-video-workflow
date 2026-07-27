"""Persistent, zero-cost production-stage orchestration.

The orchestrator is a workflow shell. It records which Skill packet should be
produced or reviewed next, but it never invokes a model/provider, writes a
creative packet, approves its own output, or mutates the legacy project
manifest. Existing projects therefore gain pause/resume and auditability via an
additive sidecar under ``05_runtime/production_orchestrator``.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_runtime.evidence_spine import (
    project_identity,
    resolve_project_dir,
    utc_now,
    write_json,
)
from agent_runtime.skill_router import build_skill_route


ORCHESTRATOR_VERSION = "production-orchestrator-v0.1"
SIDECAR_DIRNAME = "production_orchestrator"
STATE_FILENAME = "state.json"
EVENTS_FILENAME = "events.jsonl"
ASSET_STAGE_ID = "asset_generation_packet"
DEFAULT_VISUAL_REVIEW_LIMIT = 3


def orchestrator_dir(project_dir: Path) -> Path:
    return project_dir / "05_runtime" / SIDECAR_DIRNAME


def state_path(project_dir: Path) -> Path:
    return orchestrator_dir(project_dir) / STATE_FILENAME


def events_path(project_dir: Path) -> Path:
    return orchestrator_dir(project_dir) / EVENTS_FILENAME


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"production run state is missing: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid production run state: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"production run state must be an object: {path}")
    return value


def _project_relative_file(project_dir: Path, raw_path: str | Path) -> str:
    value = str(raw_path).strip()
    if not value:
        raise ValueError("artifact path is required")
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = project_dir / candidate
    candidate = candidate.resolve()
    if not candidate.is_relative_to(project_dir.resolve()):
        raise ValueError("artifact path escapes the active project")
    if not candidate.is_file():
        raise ValueError(f"artifact file does not exist: {candidate}")
    return candidate.relative_to(project_dir.resolve()).as_posix()


def _nonempty(value: object, label: str) -> str:
    result = str(value or "").strip()
    if not result:
        raise ValueError(f"{label} is required")
    return result


def _current_stage(state: Mapping[str, Any]) -> dict[str, Any] | None:
    index = int(state.get("current_stage_index", 0))
    stages = state.get("stages", [])
    if not isinstance(stages, list) or index < 0 or index >= len(stages):
        return None
    stage = stages[index]
    return stage if isinstance(stage, dict) else None


def _find_stage(state: Mapping[str, Any], stage_id: str) -> dict[str, Any]:
    stage = _current_stage(state)
    if stage is None or stage.get("stage_id") != stage_id:
        current = stage.get("stage_id") if stage else "<completed>"
        raise ValueError(f"stage is not active: requested={stage_id}, current={current}")
    return stage


def _require_not_paused(state: Mapping[str, Any]) -> None:
    if state.get("pause", {}).get("active"):
        raise ValueError("production run is paused; resume it before recording new evidence")


def _attention(
    state: dict[str, Any],
    *,
    attention_type: str,
    stage_id: str,
    reason: str,
    asset_id: str = "",
    asset_name: str = "",
    candidate_path: str = "",
) -> None:
    state["human_attention"] = {
        "required": True,
        "type": attention_type,
        "stage_id": stage_id,
        "asset_id": asset_id,
        "asset_name": asset_name,
        "candidate_path": candidate_path,
        "reason": reason,
        "raised_at": utc_now(),
    }


def _clear_attention(state: dict[str, Any]) -> None:
    state["human_attention"] = {
        "required": False,
        "type": "",
        "stage_id": "",
        "asset_id": "",
        "asset_name": "",
        "candidate_path": "",
        "reason": "",
        "raised_at": "",
    }


def _refresh_asset_stage(state: dict[str, Any], stage: dict[str, Any]) -> None:
    assets = stage.get("visual_assets", {})
    if not isinstance(assets, dict) or not assets:
        stage["status"] = "awaiting_visual_asset_registration"
        return
    needs_human = [asset for asset in assets.values() if asset.get("status") == "needs_human_attention"]
    if needs_human:
        asset = needs_human[0]
        stage["status"] = "blocked_human_attention"
        _attention(
            state,
            attention_type="visual_asset_review_limit_reached",
            stage_id=str(stage["stage_id"]),
            asset_id=str(asset.get("asset_id") or ""),
            asset_name=str(asset.get("name") or asset.get("asset_id") or "资产"),
            candidate_path=str(asset.get("latest_candidate_path") or ""),
            reason=str(asset.get("human_attention_reason") or "第三次视觉候选仍未通过"),
        )
        return
    if any(asset.get("status") == "awaiting_review" for asset in assets.values()):
        stage["status"] = "awaiting_visual_review"
        return
    if any(asset.get("status") in {"awaiting_candidate", "rework_required"} for asset in assets.values()):
        stage["status"] = "awaiting_visual_candidate"
        return
    if all(asset.get("status") == "approved" for asset in assets.values()):
        stage["status"] = "awaiting_human_review"
        _clear_attention(state)
        return
    raise ValueError("visual asset state is inconsistent")


def next_action(state: Mapping[str, Any]) -> dict[str, Any]:
    """Return one truthful next action without executing it."""
    pause = state.get("pause", {})
    if isinstance(pause, dict) and pause.get("active"):
        return {
            "action": "resume_required",
            "stage_id": str(state.get("current_stage") or ""),
            "reason": str(pause.get("reason") or "运行已暂停"),
            "external_execution": False,
        }
    if state.get("status") == "completed":
        return {
            "action": "stop_at_video_prompt_human_gate",
            "stage_id": "",
            "reason": "所有阶段已通过独立 AI 审核和人工门禁；不自动调用付费生成。",
            "external_execution": False,
        }
    attention = state.get("human_attention", {})
    if isinstance(attention, dict) and attention.get("required"):
        return {
            "action": "human_intervention_required",
            "stage_id": str(attention.get("stage_id") or ""),
            "asset_id": str(attention.get("asset_id") or ""),
            "asset_name": str(attention.get("asset_name") or ""),
            "candidate_path": str(attention.get("candidate_path") or ""),
            "reason": str(attention.get("reason") or ""),
            "external_execution": False,
        }
    stage = _current_stage(state)
    if stage is None:
        return {
            "action": "state_repair_required",
            "stage_id": "",
            "reason": "运行未完成但没有活动阶段。",
            "external_execution": False,
        }
    status = str(stage.get("status") or "")
    action_map = {
        "awaiting_output": "produce_stage_packet",
        "awaiting_ai_review": "independent_ai_review",
        "ai_rework_required": "repair_stage_packet",
        "human_rework_required": "repair_stage_packet",
        "awaiting_visual_asset_registration": "register_visual_assets",
        "awaiting_visual_candidate": "create_or_import_visual_candidate",
        "awaiting_visual_review": "independent_visual_review",
        "awaiting_human_review": "human_packet_review",
        "blocked_human_attention": "human_intervention_required",
    }
    action = action_map.get(status, "state_repair_required")
    result = {
        "action": action,
        "stage_id": str(stage.get("stage_id") or ""),
        "stage_status": status,
        "producer_skills": list(stage.get("producer_skills") or []),
        "review_skill": str(stage.get("review_skill") or ""),
        "external_execution": False,
    }
    if action == "create_or_import_visual_candidate":
        result["pending_assets"] = [
            {
                "asset_id": asset.get("asset_id"),
                "name": asset.get("name"),
                "cycle": asset.get("cycle"),
                "attempts_used": asset.get("attempts_in_cycle"),
                "attempt_limit": asset.get("attempt_limit"),
                "user_correction": asset.get("user_correction", ""),
            }
            for asset in stage.get("visual_assets", {}).values()
            if asset.get("status") in {"awaiting_candidate", "rework_required"}
        ]
    elif action == "independent_visual_review":
        result["pending_assets"] = [
            {
                "asset_id": asset.get("asset_id"),
                "name": asset.get("name"),
                "candidate_path": asset.get("latest_candidate_path"),
            }
            for asset in stage.get("visual_assets", {}).values()
            if asset.get("status") == "awaiting_review"
        ]
    return result


def _sync(state: dict[str, Any]) -> None:
    stage = _current_stage(state)
    state["current_stage"] = str(stage.get("stage_id") or "") if stage else ""
    if state.get("status") != "completed":
        if state.get("pause", {}).get("active"):
            state["status"] = "paused"
        elif state.get("human_attention", {}).get("required"):
            state["status"] = "human_attention"
        else:
            state["status"] = "active"
    state["updated_at"] = utc_now()
    state["next_action"] = next_action(state)


def _append_event(project_dir: Path, state: dict[str, Any], event_type: str, actor: str, details: Mapping[str, Any]) -> None:
    event = {
        "schema_version": "1.0",
        "sequence": int(state.get("event_sequence", 0)),
        "event_id": f"evt_{uuid.uuid4().hex}",
        "run_id": state["run_id"],
        "project_id": state["project_id"],
        "active_project_key": state["active_project_key"],
        "event_type": event_type,
        "actor": actor,
        "details": dict(details),
        "occurred_at": utc_now(),
    }
    path = events_path(project_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")


def _commit(project_dir: Path, state: dict[str, Any], event_type: str, actor: str, **details: Any) -> dict[str, Any]:
    state["event_sequence"] = int(state.get("event_sequence", 0)) + 1
    _sync(state)
    write_json(state_path(project_dir), state)
    _append_event(project_dir, state, event_type, actor, details)
    return state


def initialize_run(
    project_dir: Path,
    work_root: Path,
    request: Mapping[str, Any],
    *,
    actor: str = "system",
    allow_existing: bool = True,
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    route = build_skill_route(request)
    existing_path = state_path(resolved_project)
    if existing_path.exists():
        if allow_existing:
            existing = load_run(resolved_project, work_root)
            expected = {
                "input_type": route["input_type"],
                "content_mode": route["content_mode"],
                "execution_mode": route["execution_mode"],
                "target_image_platform": route["target_image_platform"],
                "target_platform": route["target_video_platform"],
                "approved_script": bool(request.get("approved_script", route["input_type"] == "accepted_script")),
                "visual_review_required": bool(request.get("visual_review_required", True)),
            }
            existing_request = existing.get("route_request", {})
            actual = {
                "input_type": str(existing_request.get("input_type") or ""),
                "content_mode": str(existing_request.get("content_mode") or "narrative"),
                "execution_mode": str(existing.get("execution_mode") or ""),
                "target_image_platform": str(existing.get("target_image_platform") or ""),
                "target_platform": str(existing.get("target_video_platform") or ""),
                "approved_script": bool(existing_request.get("approved_script", existing_request.get("input_type") == "accepted_script")),
                "visual_review_required": bool(existing_request.get("visual_review_required", True)),
            }
            if actual != expected:
                raise ValueError("existing production run configuration does not match the requested route")
            return existing
        raise ValueError("production run state already exists")
    identity = project_identity(resolved_project, work_root)
    visual_review_required = bool(request.get("visual_review_required", True))
    stages: list[dict[str, Any]] = []
    for source in route["stages"]:
        stage = {
            "stage_id": source["stage_id"],
            "purpose": source["purpose"],
            "producer_skills": list(source["producer_skills"]),
            "review_skill": source["review_skill"],
            "producer_may_self_approve": False,
            "ai_rework_round_limit": int(source["ai_rework_round_limit"]),
            "review_cycle": 1,
            "ai_review_round": 0,
            "production_revision": 0,
            "status": "awaiting_output",
            "latest_producer": "",
            "latest_artifact_paths": [],
            "output_history": [],
            "ai_reviews": [],
            "human_reviews": [],
        }
        if source["stage_id"] == ASSET_STAGE_ID:
            stage["visual_review_required"] = visual_review_required
            stage["visual_review_attempt_limit"] = DEFAULT_VISUAL_REVIEW_LIMIT
            stage["visual_assets"] = {}
        stages.append(stage)
    state = {
        "schema_version": "1.0",
        "orchestrator_version": ORCHESTRATOR_VERSION,
        "record_type": "production_run_state",
        "run_id": f"prun_{uuid.uuid4().hex}",
        "project_id": identity["project_id"],
        "active_project_key": identity["active_project_key"],
        "project_path": identity["project_path"],
        "project_name": identity["project_name"],
        "status": "active",
        "execution_mode": route["execution_mode"],
        "target_image_platform": route["target_image_platform"],
        "target_video_platform": route["target_video_platform"],
        "external_calls_allowed": False,
        "paid_generation_allowed": False,
        "publication_allowed": False,
        "route_request": dict(request),
        "route_invariants": route["route_invariants"],
        "current_stage_index": 0,
        "current_stage": stages[0]["stage_id"] if stages else "",
        "stages": stages,
        "pause": {"active": False, "reason": "", "paused_at": "", "paused_by": ""},
        "human_attention": {},
        "event_sequence": 0,
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "completed_at": "",
        "next_action": {},
    }
    _clear_attention(state)
    return _commit(
        resolved_project,
        state,
        "production_run_initialized",
        actor,
        input_type=route["input_type"],
        content_mode=route["content_mode"],
        stages=[stage["stage_id"] for stage in stages],
    )


def load_run(project_dir: Path, work_root: Path) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = _read_json(state_path(resolved_project))
    identity = project_identity(resolved_project, work_root)
    if state.get("project_id") != identity["project_id"]:
        raise ValueError("production run belongs to a different project")
    if state.get("active_project_key") != identity["active_project_key"]:
        raise ValueError("active_project_key does not match the project identity")
    _sync(state)
    return state


def record_stage_output(
    project_dir: Path,
    work_root: Path,
    *,
    stage_id: str,
    artifact_paths: Sequence[str | Path],
    producer: str,
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = load_run(resolved_project, work_root)
    _require_not_paused(state)
    stage = _find_stage(state, stage_id)
    if stage["status"] not in {"awaiting_output", "ai_rework_required", "human_rework_required"}:
        raise ValueError(f"stage output is not expected while status={stage['status']}")
    if not artifact_paths:
        raise ValueError("at least one stage artifact is required")
    actor = _nonempty(producer, "producer")
    relative_paths = [_project_relative_file(resolved_project, path) for path in artifact_paths]
    stage["production_revision"] += 1
    stage["latest_producer"] = actor
    stage["latest_artifact_paths"] = relative_paths
    stage["output_history"].append({
        "revision": stage["production_revision"],
        "review_cycle": stage["review_cycle"],
        "producer": actor,
        "artifact_paths": relative_paths,
        "recorded_at": utc_now(),
    })
    stage["status"] = "awaiting_ai_review"
    _clear_attention(state)
    return _commit(
        resolved_project,
        state,
        "stage_output_recorded",
        actor,
        stage_id=stage_id,
        revision=stage["production_revision"],
        artifact_paths=relative_paths,
    )


def record_ai_review(
    project_dir: Path,
    work_root: Path,
    *,
    stage_id: str,
    verdict: str,
    reviewer: str,
    review_record_path: str | Path,
    reason: str = "",
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = load_run(resolved_project, work_root)
    _require_not_paused(state)
    stage = _find_stage(state, stage_id)
    if stage["status"] != "awaiting_ai_review":
        raise ValueError(f"AI review is not expected while status={stage['status']}")
    decision = str(verdict).strip().lower()
    if decision not in {"approved", "rejected", "blocked"}:
        raise ValueError("AI verdict must be approved, rejected, or blocked")
    actor = _nonempty(reviewer, "reviewer")
    if actor == stage.get("latest_producer"):
        raise ValueError("producer may not self-approve or review its own packet")
    record_path = _project_relative_file(resolved_project, review_record_path)
    stage["ai_review_round"] += 1
    stage["ai_reviews"].append({
        "review_cycle": stage["review_cycle"],
        "round": stage["ai_review_round"],
        "reviewer": actor,
        "verdict": decision,
        "reason": str(reason).strip(),
        "record_path": record_path,
        "source_revision": stage["production_revision"],
        "recorded_at": utc_now(),
    })
    if decision == "approved":
        if stage_id == ASSET_STAGE_ID and stage.get("visual_review_required", True):
            _refresh_asset_stage(state, stage)
        else:
            stage["status"] = "awaiting_human_review"
    elif decision == "rejected" and stage["ai_review_round"] < stage["ai_rework_round_limit"]:
        stage["status"] = "ai_rework_required"
    else:
        stage["status"] = "blocked_human_attention"
        if decision == "rejected":
            reason_text = f"{stage_id} 已达 {stage['ai_rework_round_limit']} 轮 AI 审核上限"
            if str(reason).strip():
                reason_text += f"；最后理由：{str(reason).strip()}"
        else:
            reason_text = str(reason).strip() or f"{stage_id} 被 AI 审核标记为阻断"
        _attention(
            state,
            attention_type="stage_ai_review_blocked",
            stage_id=stage_id,
            reason=reason_text,
        )
    return _commit(
        resolved_project,
        state,
        "stage_ai_review_recorded",
        actor,
        stage_id=stage_id,
        verdict=decision,
        round=stage["ai_review_round"],
        record_path=record_path,
    )


def register_visual_asset(
    project_dir: Path,
    work_root: Path,
    *,
    asset_id: str,
    name: str,
    actor: str,
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = load_run(resolved_project, work_root)
    _require_not_paused(state)
    stage = _find_stage(state, ASSET_STAGE_ID)
    if stage["status"] not in {"awaiting_visual_asset_registration", "awaiting_visual_candidate"}:
        raise ValueError(f"visual asset registration is not expected while status={stage['status']}")
    key = _nonempty(asset_id, "asset_id")
    label = _nonempty(name, "asset name")
    assets = stage["visual_assets"]
    if key in assets:
        raise ValueError(f"visual asset is already registered: {key}")
    assets[key] = {
        "asset_id": key,
        "name": label,
        "status": "awaiting_candidate",
        "cycle": 1,
        "attempts_in_cycle": 0,
        "attempt_limit": int(stage.get("visual_review_attempt_limit", DEFAULT_VISUAL_REVIEW_LIMIT)),
        "latest_candidate_path": "",
        "latest_candidate_mode": "",
        "latest_producer": "",
        "user_correction": "",
        "human_attention_reason": "",
        "candidate_history": [],
        "review_history": [],
    }
    _refresh_asset_stage(state, stage)
    return _commit(
        resolved_project,
        state,
        "visual_asset_registered",
        _nonempty(actor, "actor"),
        stage_id=ASSET_STAGE_ID,
        asset_id=key,
        name=label,
    )


def record_visual_candidate(
    project_dir: Path,
    work_root: Path,
    *,
    asset_id: str,
    candidate_path: str | Path,
    producer: str,
    candidate_mode: str = "manual_import",
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = load_run(resolved_project, work_root)
    _require_not_paused(state)
    stage = _find_stage(state, ASSET_STAGE_ID)
    asset = stage.get("visual_assets", {}).get(asset_id)
    if not isinstance(asset, dict):
        raise ValueError(f"visual asset is not registered: {asset_id}")
    if asset["status"] not in {"awaiting_candidate", "rework_required"}:
        raise ValueError(f"visual candidate is not expected while status={asset['status']}")
    mode = str(candidate_mode).strip()
    if mode not in {"manual_import", "provider_generated", "synthetic_placeholder"}:
        raise ValueError("invalid candidate_mode")
    if mode == "provider_generated" and not state.get("external_calls_allowed"):
        raise ValueError("this orchestrator cannot claim or perform provider generation")
    actor = _nonempty(producer, "producer")
    relative_path = _project_relative_file(resolved_project, candidate_path)
    asset["attempts_in_cycle"] += 1
    if asset["attempts_in_cycle"] > asset["attempt_limit"]:
        raise ValueError("visual candidate attempt limit has already been reached")
    asset["latest_candidate_path"] = relative_path
    asset["latest_candidate_mode"] = mode
    asset["latest_producer"] = actor
    asset["status"] = "awaiting_review"
    asset["candidate_history"].append({
        "cycle": asset["cycle"],
        "attempt": asset["attempts_in_cycle"],
        "producer": actor,
        "candidate_path": relative_path,
        "candidate_mode": mode,
        "recorded_at": utc_now(),
    })
    _refresh_asset_stage(state, stage)
    return _commit(
        resolved_project,
        state,
        "visual_candidate_recorded",
        actor,
        stage_id=ASSET_STAGE_ID,
        asset_id=asset_id,
        cycle=asset["cycle"],
        attempt=asset["attempts_in_cycle"],
        candidate_path=relative_path,
        candidate_mode=mode,
    )


def record_visual_review(
    project_dir: Path,
    work_root: Path,
    *,
    asset_id: str,
    verdict: str,
    reviewer: str,
    reason: str = "",
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = load_run(resolved_project, work_root)
    _require_not_paused(state)
    stage = _find_stage(state, ASSET_STAGE_ID)
    asset = stage.get("visual_assets", {}).get(asset_id)
    if not isinstance(asset, dict):
        raise ValueError(f"visual asset is not registered: {asset_id}")
    if asset["status"] != "awaiting_review":
        raise ValueError(f"visual review is not expected while status={asset['status']}")
    decision = str(verdict).strip().lower()
    if decision not in {"approved", "rejected"}:
        raise ValueError("visual verdict must be approved or rejected")
    actor = _nonempty(reviewer, "reviewer")
    if actor == asset.get("latest_producer"):
        raise ValueError("visual candidate producer may not review its own candidate")
    reason_text = str(reason).strip()
    asset["review_history"].append({
        "cycle": asset["cycle"],
        "attempt": asset["attempts_in_cycle"],
        "reviewer": actor,
        "verdict": decision,
        "reason": reason_text,
        "candidate_path": asset["latest_candidate_path"],
        "recorded_at": utc_now(),
    })
    if decision == "approved":
        asset["status"] = "approved"
        asset["human_attention_reason"] = ""
    elif asset["attempts_in_cycle"] < asset["attempt_limit"]:
        asset["status"] = "rework_required"
    else:
        asset["status"] = "needs_human_attention"
        asset["human_attention_reason"] = reason_text or (
            f"{asset['name']} 在第 {asset['cycle']} 轮的第 {asset['attempt_limit']} 次候选后仍未通过"
        )
    _refresh_asset_stage(state, stage)
    return _commit(
        resolved_project,
        state,
        "visual_review_recorded",
        actor,
        stage_id=ASSET_STAGE_ID,
        asset_id=asset_id,
        cycle=asset["cycle"],
        attempt=asset["attempts_in_cycle"],
        verdict=decision,
        reason=reason_text,
    )


def record_visual_human_decision(
    project_dir: Path,
    work_root: Path,
    *,
    asset_id: str,
    decision: str,
    actor: str,
    correction: str = "",
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = load_run(resolved_project, work_root)
    _require_not_paused(state)
    stage = _find_stage(state, ASSET_STAGE_ID)
    asset = stage.get("visual_assets", {}).get(asset_id)
    if not isinstance(asset, dict):
        raise ValueError(f"visual asset is not registered: {asset_id}")
    if asset["status"] != "needs_human_attention":
        raise ValueError("this visual asset is not waiting for human intervention")
    choice = str(decision).strip().lower()
    if choice not in {"adopt", "revise"}:
        raise ValueError("human visual decision must be adopt or revise")
    user = _nonempty(actor, "actor")
    if choice == "adopt":
        asset["status"] = "approved"
        asset["human_attention_reason"] = ""
    else:
        correction_text = _nonempty(correction, "correction")
        asset["cycle"] += 1
        asset["attempts_in_cycle"] = 0
        asset["status"] = "rework_required"
        asset["user_correction"] = correction_text
        asset["human_attention_reason"] = ""
    _clear_attention(state)
    _refresh_asset_stage(state, stage)
    return _commit(
        resolved_project,
        state,
        "visual_human_decision_recorded",
        user,
        stage_id=ASSET_STAGE_ID,
        asset_id=asset_id,
        decision=choice,
        correction=str(correction).strip(),
        new_cycle=asset["cycle"],
    )


def record_human_review(
    project_dir: Path,
    work_root: Path,
    *,
    stage_id: str,
    decision: str,
    actor: str,
    note: str = "",
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = load_run(resolved_project, work_root)
    _require_not_paused(state)
    stage = _find_stage(state, stage_id)
    if stage["status"] not in {"awaiting_human_review", "blocked_human_attention"}:
        raise ValueError(f"human review is not expected while status={stage['status']}")
    if state.get("human_attention", {}).get("type") == "visual_asset_review_limit_reached":
        raise ValueError("resolve the named visual asset with record_visual_human_decision before packet approval")
    choice = str(decision).strip().lower()
    if choice not in {"approved", "revise"}:
        raise ValueError("human decision must be approved or revise")
    user = _nonempty(actor, "actor")
    stage["human_reviews"].append({
        "review_cycle": stage["review_cycle"],
        "decision": choice,
        "actor": user,
        "note": str(note).strip(),
        "recorded_at": utc_now(),
    })
    _clear_attention(state)
    if choice == "revise":
        stage["review_cycle"] += 1
        stage["ai_review_round"] = 0
        stage["status"] = "human_rework_required"
    else:
        stage["status"] = "approved"
        next_index = int(state["current_stage_index"]) + 1
        if next_index >= len(state["stages"]):
            state["current_stage_index"] = len(state["stages"])
            state["current_stage"] = ""
            state["status"] = "completed"
            state["completed_at"] = utc_now()
        else:
            state["current_stage_index"] = next_index
    return _commit(
        resolved_project,
        state,
        "human_packet_review_recorded",
        user,
        stage_id=stage_id,
        decision=choice,
        note=str(note).strip(),
    )


def pause_run(project_dir: Path, work_root: Path, *, reason: str, actor: str) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = load_run(resolved_project, work_root)
    if state.get("status") == "completed":
        raise ValueError("completed production run cannot be paused")
    if state.get("pause", {}).get("active"):
        return state
    state["pause"] = {
        "active": True,
        "reason": _nonempty(reason, "pause reason"),
        "paused_at": utc_now(),
        "paused_by": _nonempty(actor, "actor"),
    }
    return _commit(
        resolved_project,
        state,
        "production_run_paused",
        str(actor).strip(),
        reason=str(reason).strip(),
        stage_id=state.get("current_stage", ""),
    )


def resume_run(project_dir: Path, work_root: Path, *, actor: str) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    state = load_run(resolved_project, work_root)
    if not state.get("pause", {}).get("active"):
        return state
    previous_reason = str(state["pause"].get("reason") or "")
    state["pause"] = {"active": False, "reason": "", "paused_at": "", "paused_by": ""}
    return _commit(
        resolved_project,
        state,
        "production_run_resumed",
        _nonempty(actor, "actor"),
        previous_reason=previous_reason,
        stage_id=state.get("current_stage", ""),
    )


def public_status(state: Mapping[str, Any]) -> dict[str, Any]:
    """Return the compact workbench-safe status view."""
    stage = _current_stage(state)
    return {
        "available": True,
        "orchestrator_version": state.get("orchestrator_version"),
        "run_id": state.get("run_id"),
        "project_id": state.get("project_id"),
        "active_project_key": state.get("active_project_key"),
        "status": state.get("status"),
        "current_stage": state.get("current_stage"),
        "current_stage_status": stage.get("status") if stage else "completed",
        "current_stage_index": state.get("current_stage_index"),
        "stage_count": len(state.get("stages", [])),
        "pause": state.get("pause", {}),
        "human_attention": state.get("human_attention", {}),
        "next_action": state.get("next_action") or next_action(state),
        "external_calls_allowed": False,
        "paid_generation_allowed": False,
        "updated_at": state.get("updated_at"),
    }
