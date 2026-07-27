"""Provider execution center contracts and durable queue state.

This module is deliberately conservative:

- discovering an API key never grants permission to spend money;
- preparing a queue never calls an external provider;
- provider generation, deterministic rendering, AI review, and human approval
  remain distinct evidence classes;
- publication is outside the execution boundary.

The first implementation provides a truthful queue, capability discovery, and
zero-cost structural simulation. Real Seedance and audio adapters can implement
the same operation contract later without changing project truth.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

from agent_runtime.cost_authorization import require_paid_provider_authorization


QUEUE_VERSION = "zaomeng.provider_execution_queue.v1"
RUN_VERSION = "zaomeng.provider_execution_run.v1"
SIMULATION_REPORT_VERSION = "zaomeng.provider_execution_simulation.v1"
QUEUE_RELATIVE_PATH = Path("05_runtime/provider_execution_queue.json")
EVENTS_RELATIVE_PATH = Path("05_runtime/provider_execution_events.jsonl")
REAL_PROVIDER_JOB_TYPES = {"image_generation", "video_generation", "audio_generation"}
JOB_STATUSES = {
    "blocked",
    "ready",
    "waiting_dependency",
    "running",
    "polling",
    "succeeded",
    "failed",
    "cancelled",
    "waiting_human",
}
ALLOWED_TRANSITIONS = {
    "blocked": {"ready", "cancelled"},
    "ready": {"running", "waiting_human", "cancelled"},
    "waiting_dependency": {"ready", "waiting_human", "blocked", "cancelled"},
    "running": {"polling", "succeeded", "failed", "cancelled"},
    "polling": {"polling", "succeeded", "failed", "cancelled"},
    "failed": {"ready", "cancelled"},
    "succeeded": set(),
    "cancelled": set(),
    "waiting_human": {"succeeded", "failed", "cancelled"},
}


class ProviderAdapter(Protocol):
    """Minimal adapter surface shared by image, video, and audio providers."""

    provider_id: str

    def submit(self, operation: Mapping[str, Any]) -> Mapping[str, Any]:
        """Submit one normalized operation and return provider_job_id."""

    def query_job(self, provider_job_id: str) -> Mapping[str, Any]:
        """Return status=pending|succeeded|failed without downloading media."""

    def cancel(self, provider_job_id: str) -> Mapping[str, Any]:
        """Cancel a submitted job when the provider supports cancellation."""

    def download_result(self, provider_job_id: str, output_path: Path) -> Mapping[str, Any]:
        """Download the real provider result into output_path."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path, default: object) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        delete=False,
    ) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    temporary.replace(path)


def _append_event(project_dir: Path, payload: Mapping[str, Any]) -> None:
    path = project_dir / EVENTS_RELATIVE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "event_id": f"pexevt_{uuid.uuid4().hex}",
        "occurred_at": utc_now(),
        **dict(payload),
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _configured(env: Mapping[str, str], names: tuple[str, ...]) -> bool:
    return any(str(env.get(name) or "").strip() for name in names)


def provider_capability_snapshot(
    project_dir: Path | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] = shutil.which,
) -> dict[str, Any]:
    """Return non-secret provider and local-render capability facts."""

    env = os.environ if environ is None else environ
    image_configured = _configured(env, ("WORKFLOW_IMAGE_API_KEY", "OPENAI_API_KEY"))
    video_configured = _configured(
        env,
        ("WORKFLOW_VIDEO_API_KEY", "SEEDANCE_API_KEY", "VOLCENGINE_API_KEY", "ARK_API_KEY"),
    )
    audio_configured = _configured(env, ("WORKFLOW_AUDIO_API_KEY", "OPENAI_API_KEY"))
    comfyui_configured = _configured(
        env,
        ("COMFYUI_API_URL", "COMFYUI_BASE_URL"),
    )
    ffmpeg = which("ffmpeg")
    ffprobe = which("ffprobe")
    return {
        "version": "zaomeng.provider_capabilities.v1",
        "checked_at": utc_now(),
        "secret_values_exposed": False,
        "providers": [
            {
                "provider_id": "gpt_image_2",
                "media_type": "image",
                "configured": image_configured,
                "implementation_state": "implemented_in_workbench",
                "operations": ["generate", "edit"],
                "real_execution_ready": False,
                "reason": (
                    "已检测到配置；仍需全局费用开关和项目费用授权"
                    if image_configured
                    else "未检测到图片 API 配置"
                ),
            },
            {
                "provider_id": "seedance_2_0",
                "media_type": "video",
                "configured": video_configured,
                "implementation_state": "contract_ready_adapter_missing",
                "operations": [
                    "generate",
                    "edit",
                    "extend",
                    "combine",
                    "query_job",
                    "cancel",
                    "download_result",
                ],
                "real_execution_ready": False,
                "reason": (
                    "检测到视频 API 配置，但尚未接入经真实账号核验的 Seedance 适配器"
                    if video_configured
                    else "未检测到视频 API 配置，且真实适配器尚未接入"
                ),
            },
            {
                "provider_id": "audio_provider",
                "media_type": "audio",
                "configured": audio_configured,
                "implementation_state": "contract_ready_adapter_missing",
                "operations": ["generate", "query_job", "cancel", "download_result"],
                "real_execution_ready": False,
                "reason": (
                    "检测到音频 API 配置，但尚未锁定实际供应商与声音权利策略"
                    if audio_configured
                    else "未检测到音频 API 配置，真实适配器尚未接入"
                ),
            },
            {
                "provider_id": "comfyui_local",
                "media_type": "multimedia",
                "configured": comfyui_configured,
                "implementation_state": "contract_ready_adapter_missing",
                "operations": [
                    "generate",
                    "query_job",
                    "cancel",
                    "download_result",
                ],
                "real_execution_ready": False,
                "reason": (
                    "检测到 ComfyUI 服务地址，但尚未验证服务、工作流、模型/节点许可证和结果回填适配器"
                    if comfyui_configured
                    else "未配置 ComfyUI 服务地址，且适配器尚未接入"
                ),
            },
            {
                "provider_id": "local_simulation",
                "media_type": "multimedia",
                "configured": bool(ffmpeg and ffprobe),
                "implementation_state": "zero_cost_simulation",
                "operations": ["generate", "query_job", "cancel", "download_result"],
                "real_execution_ready": False,
                "simulation_execution_ready": bool(ffmpeg and ffprobe),
                "reason": (
                    "本地 FFmpeg 假供应商可用；只生成结构测试素材，不代表真实模型质量"
                    if ffmpeg and ffprobe
                    else "零成本模拟需要 FFmpeg 与 ffprobe"
                ),
            },
            {
                "provider_id": "ffmpeg_local",
                "media_type": "edit",
                "configured": bool(ffmpeg and ffprobe),
                "implementation_state": "implemented",
                "operations": ["validate", "render", "probe", "export_stems"],
                "real_execution_ready": bool(ffmpeg and ffprobe),
                "reason": (
                    "FFmpeg 与 ffprobe 可用"
                    if ffmpeg and ffprobe
                    else "缺少 FFmpeg 或 ffprobe"
                ),
            },
        ],
        "policy": {
            "api_key_is_spend_permission": False,
            "real_provider_calls_require_project_authorization": True,
            "publication_allowed": False,
            "terminal_output": "reviewable_final_video",
        },
        "project_bound": bool(project_dir),
    }


def validate_provider_operation(operation: Mapping[str, Any]) -> dict[str, Any]:
    operation_id = str(operation.get("operation_id") or "").strip()
    provider_id = str(operation.get("provider_id") or "").strip()
    action = str(operation.get("action") or "").strip()
    media_type = str(operation.get("media_type") or "").strip()
    if not operation_id:
        raise ValueError("operation_id is required")
    if not provider_id:
        raise ValueError("provider_id is required")
    if action not in {
        "generate",
        "edit",
        "extend",
        "combine",
        "query_job",
        "cancel",
        "download_result",
        "validate",
        "render",
        "probe",
        "export_stems",
    }:
        raise ValueError(f"unsupported provider action: {action}")
    if media_type not in {"image", "video", "audio", "edit"}:
        raise ValueError(f"unsupported media_type: {media_type}")
    references = operation.get("references", [])
    if not isinstance(references, list):
        raise ValueError("references must be an array")
    for index, reference in enumerate(references):
        if not isinstance(reference, dict):
            raise ValueError(f"references[{index}] must be an object")
        if not str(reference.get("asset_id") or "").strip():
            raise ValueError(f"references[{index}].asset_id is required")
        if not str(reference.get("path") or "").strip():
            raise ValueError(f"references[{index}].path is required")
    return {
        "operation_id": operation_id,
        "provider_id": provider_id,
        "action": action,
        "media_type": media_type,
        "references": references,
        "provider_job_id": str(operation.get("provider_job_id") or ""),
        "result_path": str(operation.get("result_path") or ""),
        "result_sha256": str(operation.get("result_sha256") or ""),
        "authorization_id": str(operation.get("authorization_id") or ""),
        "attempt": int(operation.get("attempt") or 0),
        "target_output_path": str(operation.get("target_output_path") or ""),
        "parameters": dict(operation.get("parameters") or {}) if isinstance(operation.get("parameters"), dict) else {},
    }


def _manifest_identity(project_dir: Path) -> dict[str, str]:
    manifest = read_json(project_dir / "05_runtime" / "project_manifest.json", {})
    if not isinstance(manifest, dict):
        manifest = {}
    return {
        "project_id": str(manifest.get("project_id") or project_dir.name),
        "project_name": str(manifest.get("project_name") or project_dir.name),
    }


def _media_exists(project_dir: Path, value: object) -> bool:
    relative = str(value or "").strip()
    if not relative:
        return False
    candidate = Path(relative)
    if not candidate.is_absolute():
        candidate = project_dir / candidate
    try:
        resolved = candidate.resolve()
    except OSError:
        return False
    if candidate.is_absolute() and not resolved.is_relative_to(project_dir.resolve()):
        return resolved.is_file()
    return resolved.is_file()


def _video_inventory(project_dir: Path) -> list[dict[str, Any]]:
    manifest = read_json(project_dir / "04_videos" / "video_manifest.json", {})
    items = manifest.get("items", []) if isinstance(manifest, dict) else []
    return [item for item in items if isinstance(item, dict)]


def _audio_inventory(project_dir: Path) -> list[dict[str, Any]]:
    manifest = read_json(project_dir / "03_audio" / "audio_manifest.json", {})
    items = manifest.get("items", []) if isinstance(manifest, dict) else []
    return [item for item in items if isinstance(item, dict)]


def _final_render_evidence(project_dir: Path) -> dict[str, Any]:
    report_path = project_dir / "05_runtime" / "auto_edit_render_report.json"
    report = read_json(report_path, {})
    if not isinstance(report, dict):
        report = {}
    raw_output = report.get("output_path") or report.get("probe", {}).get("path")
    output_exists = _media_exists(project_dir, raw_output)
    return {
        "report_path": report_path.relative_to(project_dir).as_posix(),
        "report_exists": report_path.is_file(),
        "output_path": str(raw_output or ""),
        "output_exists": output_exists,
        "output_sha256": (
            sha256_file(
                Path(raw_output)
                if Path(str(raw_output or "")).is_absolute()
                else project_dir / str(raw_output or "")
            )
            if output_exists
            else ""
        ),
        "ffmpeg_render": str(report.get("ffmpeg_render") or ""),
        "ffprobe_validation": str(report.get("ffprobe_validation") or ""),
        "ai_review": str(report.get("ai_review") or "pending"),
        "human_review": str(report.get("human_review") or "pending"),
        "classification": str(report.get("classification") or ""),
    }


def _pipeline_snapshot(project_dir: Path) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    videos = _video_inventory(project_dir)
    audio = _audio_inventory(project_dir)
    video_files = [item for item in videos if _media_exists(project_dir, item.get("output_path"))]
    accepted_videos = [
        item
        for item in videos
        if item.get("status") in {"accepted", "approved"}
        and _media_exists(project_dir, item.get("output_path"))
    ]
    required_audio = [
        item
        for item in audio
        if item.get("layer") in {"dialogue", "voiceover"}
    ]
    accepted_audio = [
        item
        for item in required_audio
        if item.get("status") == "accepted"
        and _media_exists(project_dir, item.get("output_path"))
    ]
    auto_edit_job = project_dir / "05_runtime" / "auto_edit_job.json"
    edit_plan = project_dir / "05_runtime" / "edit_plan.json"
    final = _final_render_evidence(project_dir)
    render_passed = (
        final["output_exists"]
        and final["ffmpeg_render"] == "passed"
        and final["ffprobe_validation"] == "passed"
    )
    stages = [
        {
            "stage_id": "video_generation",
            "label": "视频生成与下载",
            "status": (
                "completed"
                if videos and len(video_files) == len(videos)
                else "blocked"
                if not videos
                else "pending"
            ),
            "evidence": f"{len(video_files)}/{len(videos)} 个任务有真实文件",
        },
        {
            "stage_id": "video_review",
            "label": "视频独立审核与选 Take",
            "status": (
                "completed"
                if videos and len(accepted_videos) == len(videos)
                else "waiting_dependency"
            ),
            "evidence": f"{len(accepted_videos)}/{len(videos)} 个任务已接受",
        },
        {
            "stage_id": "audio_generation",
            "label": "对白、配音与声音资产",
            "status": (
                "optional"
                if not required_audio
                else "completed"
                if len(accepted_audio) == len(required_audio)
                else "pending"
            ),
            "evidence": (
                "当前项目没有必需对白/旁白"
                if not required_audio
                else f"{len(accepted_audio)}/{len(required_audio)} 条必需声音已接受"
            ),
        },
        {
            "stage_id": "auto_edit_contract",
            "label": "自动剪辑任务与时间线",
            "status": "completed" if auto_edit_job.is_file() and edit_plan.is_file() else "waiting_dependency",
            "evidence": (
                "auto_edit_job 与 edit_plan 已存在"
                if auto_edit_job.is_file() and edit_plan.is_file()
                else "等待已审核真实 Take 与主音轨"
            ),
        },
        {
            "stage_id": "local_render_qc",
            "label": "FFmpeg 成片与技术质检",
            "status": "completed" if render_passed else "waiting_dependency",
            "evidence": (
                f"成片存在，sha256={final['output_sha256'][:12]}…"
                if render_passed
                else "等待合法时间线；成片后检查画幅、时长与音轨"
            ),
        },
        {
            "stage_id": "final_human_review",
            "label": "最终成片人工验收",
            "status": "completed" if final["human_review"] == "approved" else "waiting_human" if render_passed else "waiting_dependency",
            "evidence": (
                "最终成片已人工批准"
                if final["human_review"] == "approved"
                else "技术成片后仍需人工看完整片"
            ),
        },
    ]
    blockers: list[str] = []
    if not videos:
        blockers.append("视频任务清单为空")
    elif len(video_files) != len(videos):
        blockers.append(f"仍缺 {len(videos) - len(video_files)} 个真实视频文件")
    if videos and len(accepted_videos) != len(videos):
        blockers.append(f"仍有 {len(videos) - len(accepted_videos)} 个视频任务未通过独立审核与人工选片")
    if required_audio and len(accepted_audio) != len(required_audio):
        blockers.append(f"仍有 {len(required_audio) - len(accepted_audio)} 条必需声音未形成已接受真实文件")
    if not auto_edit_job.is_file() or not edit_plan.is_file():
        blockers.append("自动剪辑任务或时间线尚未建立")
    if not render_passed:
        blockers.append("尚无通过 ffprobe 的真实本地成片")
    return stages, blockers, final


def load_queue(project_dir: Path) -> dict[str, Any]:
    value = read_json(project_dir / QUEUE_RELATIVE_PATH, {})
    if not isinstance(value, dict):
        raise ValueError("provider execution queue must be a JSON object")
    return value


def _job(
    *,
    job_type: str,
    label: str,
    status: str,
    dependencies: list[str] | None = None,
    provider_id: str = "",
    operation: dict[str, Any] | None = None,
    blocking_reason: str = "",
    simulation_only: bool = False,
) -> dict[str, Any]:
    if status not in JOB_STATUSES:
        raise ValueError(f"invalid job status: {status}")
    job_id = f"pexjob_{uuid.uuid4().hex}"
    return {
        "job_id": job_id,
        "job_type": job_type,
        "label": label,
        "provider_id": provider_id,
        "status": status,
        "dependencies": dependencies or [],
        "attempt": 0,
        "attempt_limit": 3 if job_type in REAL_PROVIDER_JOB_TYPES else 1,
        "requires_cost_authorization": job_type in REAL_PROVIDER_JOB_TYPES and not simulation_only,
        "simulation_only": simulation_only,
        "evidence_classification": "structural_simulation" if simulation_only else "",
        "authorization_id": "",
        "provider_job_id": "",
        "poll_attempts": 0,
        "poll_limit": 5,
        "operation": operation or {},
        "result_path": "",
        "result_sha256": "",
        "blocking_reason": blocking_reason,
        "error": "",
        "created_at": utc_now(),
        "updated_at": utc_now(),
    }


def prepare_execution_queue(
    project_dir: Path,
    *,
    actor: str,
    mode: str = "real",
) -> dict[str, Any]:
    """Prepare a durable run without invoking providers or FFmpeg."""

    if mode not in {"real", "simulation"}:
        raise ValueError("mode must be real or simulation")
    actor_text = str(actor or "").strip()
    if not actor_text:
        raise ValueError("actor is required")
    identity = _manifest_identity(project_dir)
    capabilities = provider_capability_snapshot(project_dir)
    provider_map = {item["provider_id"]: item for item in capabilities["providers"]}
    videos = _video_inventory(project_dir)
    audio = _audio_inventory(project_dir)
    jobs: list[dict[str, Any]] = []
    simulation_mode = mode == "simulation"
    video_job_ids: list[str] = []
    video_review_job_ids: list[str] = []
    for item in videos:
        unit_id = str(item.get("unit_id") or f"unit_{len(video_job_ids) + 1:03d}")
        output_path = str(item.get("output_path") or "")
        has_file = _media_exists(project_dir, output_path)
        status = "succeeded" if has_file else "blocked"
        reason = ""
        if not has_file:
            if item.get("status") != "ready_to_generate":
                reason = f"video_manifest 状态为 {item.get('status') or 'missing'}，尚未到可提交状态"
            elif simulation_mode:
                status = "ready"
                reason = ""
            elif not provider_map["seedance_2_0"]["real_execution_ready"]:
                reason = provider_map["seedance_2_0"]["reason"]
            else:
                status = "ready"
        provider_id = "local_simulation" if simulation_mode else "seedance_2_0"
        operation = validate_provider_operation({
            "operation_id": f"video_{unit_id}",
            "provider_id": provider_id,
            "action": "generate",
            "media_type": "video",
            "references": [],
            "target_output_path": output_path,
            "parameters": {
                "duration_ms": max(1000, int(float(item.get("duration_seconds") or 1.2) * 1000)),
                "width": int(item.get("simulation_width") or 360),
                "height": int(item.get("simulation_height") or 640),
                "fps": int(item.get("simulation_fps") or 30),
                "failure_mode": str(item.get("simulation_failure_mode") or ""),
            },
        })
        job = _job(
            job_type="video_generation",
            label=f"生成并下载视频 · {unit_id}",
            status=status,
            provider_id=provider_id,
            operation=operation,
            blocking_reason=reason,
            simulation_only=simulation_mode,
        )
        if has_file:
            job["result_path"] = output_path
            resolved = Path(output_path) if Path(output_path).is_absolute() else project_dir / output_path
            job["result_sha256"] = sha256_file(resolved)
        jobs.append(job)
        video_job_ids.append(job["job_id"])
        accepted = item.get("status") in {"accepted", "approved"} and has_file
        review_job = _job(
            job_type="video_review",
            label=(
                f"结构模拟审核 · {unit_id}"
                if simulation_mode
                else f"独立审核并选 Take · {unit_id}"
            ),
            status=(
                "succeeded"
                if accepted
                else "waiting_dependency"
                if simulation_mode
                else "waiting_human"
                if has_file
                else "waiting_dependency"
            ),
            dependencies=[job["job_id"]],
            blocking_reason=(
                ""
                if accepted
                else "等待本地结构验证，不授予创意或人工批准"
                if simulation_mode
                else "真实视频已到达，等待独立审核与人工选片"
                if has_file
                else "等待真实视频下载完成"
            ),
            simulation_only=simulation_mode,
        )
        jobs.append(review_job)
        video_review_job_ids.append(review_job["job_id"])
    audio_job_ids: list[str] = []
    audio_review_job_ids: list[str] = []
    for item in audio:
        if item.get("status") not in {"pending", "planned", "generated", "accepted"}:
            continue
        audio_id = str(item.get("audio_id") or f"audio_{len(audio_job_ids) + 1:03d}")
        output_path = str(item.get("output_path") or "")
        has_file = _media_exists(project_dir, output_path)
        status = "succeeded" if has_file else "ready" if simulation_mode else "blocked"
        reason = "" if has_file or simulation_mode else provider_map["audio_provider"]["reason"]
        provider_id = "local_simulation" if simulation_mode else "audio_provider"
        operation = validate_provider_operation({
            "operation_id": f"audio_{audio_id}",
            "provider_id": provider_id,
            "action": "generate",
            "media_type": "audio",
            "references": [],
            "target_output_path": output_path,
            "parameters": {
                "duration_ms": max(500, int(float(item.get("duration_seconds") or 2.1) * 1000)),
                "frequency": int(item.get("simulation_frequency") or 220),
                "failure_mode": str(item.get("simulation_failure_mode") or ""),
            },
        })
        job = _job(
            job_type="audio_generation",
            label=f"生成并下载声音 · {audio_id}",
            status=status,
            provider_id=provider_id,
            operation=operation,
            blocking_reason=reason,
            simulation_only=simulation_mode,
        )
        if has_file:
            job["result_path"] = output_path
            resolved = Path(output_path) if Path(output_path).is_absolute() else project_dir / output_path
            job["result_sha256"] = sha256_file(resolved)
        jobs.append(job)
        audio_job_ids.append(job["job_id"])
        accepted = item.get("status") == "accepted" and has_file
        review_job = _job(
            job_type="audio_review",
            label=(
                f"声音结构模拟审核 · {audio_id}"
                if simulation_mode
                else f"试听并接受声音 · {audio_id}"
            ),
            status=(
                "succeeded"
                if accepted
                else "waiting_dependency"
                if simulation_mode
                else "waiting_human"
                if has_file
                else "waiting_dependency"
            ),
            dependencies=[job["job_id"]],
            blocking_reason=(
                ""
                if accepted
                else "等待本地结构验证，不授予声音权利或人工批准"
                if simulation_mode
                else "真实声音已到达，等待试听、权利与人工确认"
                if has_file
                else "等待真实声音下载完成"
            ),
            simulation_only=simulation_mode,
        )
        jobs.append(review_job)
        audio_review_job_ids.append(review_job["job_id"])
    edit_job = _job(
        job_type="auto_edit",
        label="编译时间线并执行本地自动剪辑",
        status="waiting_dependency",
        dependencies=video_review_job_ids + audio_review_job_ids,
        provider_id="ffmpeg_local",
        blocking_reason="等待所有必需视频、声音与审核证据",
    )
    jobs.append(edit_job)
    qc_job = _job(
        job_type="technical_qc",
        label="ffprobe 技术质检与哈希登记",
        status="waiting_dependency",
        dependencies=[edit_job["job_id"]],
        provider_id="ffmpeg_local",
        blocking_reason="等待本地成片",
    )
    jobs.append(qc_job)
    human_job = _job(
        job_type="final_human_review",
        label="最终成片人工验收",
        status="waiting_dependency",
        dependencies=[qc_job["job_id"]],
        blocking_reason="等待通过技术质检的成片",
    )
    jobs.append(human_job)
    run = {
        "version": RUN_VERSION,
        "run_id": f"pexrun_{uuid.uuid4().hex}",
        "project_id": identity["project_id"],
        "project_name": identity["project_name"],
        "mode": mode,
        "terminal_output": "reviewable_final_video",
        "publication_allowed": False,
        "provider_calls": 0,
        "simulation_adapter_calls": 0,
        "status": "blocked" if any(job["status"] == "blocked" for job in jobs) else "ready",
        "created_by": actor_text,
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "jobs": jobs,
    }
    current = load_queue(project_dir)
    runs = current.get("runs", []) if isinstance(current.get("runs"), list) else []
    queue = {
        "version": QUEUE_VERSION,
        "project_id": identity["project_id"],
        "active_run_id": run["run_id"],
        "updated_at": utc_now(),
        "runs": [*runs[-9:], run],
        "truth": {
            "provider_calls": int((current.get("truth") or {}).get("provider_calls") or 0),
            "simulation_adapter_calls": int((current.get("truth") or {}).get("simulation_adapter_calls") or 0),
            "paid_operations_executed": bool((current.get("truth") or {}).get("paid_operations_executed")),
            "publication_allowed": False,
            "prepare_only": not bool((current.get("truth") or {}).get("paid_operations_executed")),
        },
    }
    write_json(project_dir / QUEUE_RELATIVE_PATH, queue)
    _append_event(
        project_dir,
        {
            "event_type": "execution_queue_prepared",
            "run_id": run["run_id"],
            "actor": actor_text,
            "mode": mode,
            "job_count": len(jobs),
            "provider_calls": 0,
        },
    )
    return queue


def transition_job(
    project_dir: Path,
    *,
    run_id: str,
    job_id: str,
    target_status: str,
    actor: str,
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Advance one durable job after an adapter or reviewer supplies evidence."""

    if target_status not in JOB_STATUSES:
        raise ValueError(f"invalid target status: {target_status}")
    queue = load_queue(project_dir)
    runs = queue.get("runs", [])
    run = next((item for item in runs if item.get("run_id") == run_id), None)
    if not isinstance(run, dict):
        raise ValueError(f"unknown run_id: {run_id}")
    job = next((item for item in run.get("jobs", []) if item.get("job_id") == job_id), None)
    if not isinstance(job, dict):
        raise ValueError(f"unknown job_id: {job_id}")
    current = str(job.get("status") or "")
    if target_status not in ALLOWED_TRANSITIONS.get(current, set()):
        raise ValueError(f"illegal job transition: {current} -> {target_status}")
    evidence = dict(details or {})
    paid_provider_job = job.get("job_type") in REAL_PROVIDER_JOB_TYPES and not job.get("simulation_only")
    if target_status == "running" and paid_provider_job:
        authorization_id = str(evidence.get("authorization_id") or job.get("authorization_id") or "").strip()
        require_paid_provider_authorization(
            project_dir,
            operation=str(job.get("job_type") or ""),
            provider_id=str(job.get("provider_id") or ""),
            authorization_id=authorization_id,
            requested_jobs=1,
            requested_attempts=int(job.get("attempt") or 0) + 1,
        )
        evidence["authorization_id"] = authorization_id
    if target_status == "succeeded" and job.get("job_type") in REAL_PROVIDER_JOB_TYPES:
        if not str(evidence.get("provider_job_id") or job.get("provider_job_id") or "").strip():
            raise ValueError("generation success requires provider_job_id")
        result_path = str(evidence.get("result_path") or job.get("result_path") or "").strip()
        if not result_path or not _media_exists(project_dir, result_path):
            raise ValueError("generation success requires an existing result_path")
        resolved = Path(result_path) if Path(result_path).is_absolute() else project_dir / result_path
        evidence["result_sha256"] = sha256_file(resolved)
    job["status"] = target_status
    job["updated_at"] = utc_now()
    for key in (
        "provider_job_id",
        "result_path",
        "result_sha256",
        "authorization_id",
        "error",
        "blocking_reason",
        "poll_attempts",
        "review_classification",
        "grants_approval",
    ):
        if key in evidence:
            job[key] = evidence[key]
    if target_status == "running":
        job["attempt"] = int(job.get("attempt") or 0) + 1
        if job["attempt"] > int(job.get("attempt_limit") or 1):
            raise ValueError("job attempt limit exceeded")
    run["updated_at"] = utc_now()
    queue["updated_at"] = run["updated_at"]
    write_json(project_dir / QUEUE_RELATIVE_PATH, queue)
    _append_event(
        project_dir,
        {
            "event_type": "execution_job_transitioned",
            "run_id": run_id,
            "job_id": job_id,
            "actor": str(actor or "").strip() or "system",
            "from_status": current,
            "to_status": target_status,
        },
    )
    return queue


def _find_queue_job(queue: Mapping[str, Any], run_id: str, job_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    run = next(
        (item for item in queue.get("runs", []) if isinstance(item, dict) and item.get("run_id") == run_id),
        None,
    )
    if not isinstance(run, dict):
        raise ValueError(f"unknown run_id: {run_id}")
    job = next(
        (item for item in run.get("jobs", []) if isinstance(item, dict) and item.get("job_id") == job_id),
        None,
    )
    if not isinstance(job, dict):
        raise ValueError(f"unknown job_id: {job_id}")
    return run, job


def _provider_output_path(project_dir: Path, job: Mapping[str, Any]) -> Path:
    operation = job.get("operation") if isinstance(job.get("operation"), dict) else {}
    raw = str(operation.get("target_output_path") or "").strip()
    if not raw:
        raise ValueError("provider job is missing target_output_path")
    candidate = Path(raw)
    resolved = candidate.resolve() if candidate.is_absolute() else (project_dir / candidate).resolve()
    if not resolved.is_relative_to(project_dir.resolve()):
        raise ValueError("provider output path must stay inside the active project")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    return resolved


def submit_provider_job(
    project_dir: Path,
    *,
    run_id: str,
    job_id: str,
    adapter: ProviderAdapter,
    authorization_id: str,
    actor: str,
) -> dict[str, Any]:
    """Submit one ready provider-shaped job; later ticks poll it durably."""

    queue = load_queue(project_dir)
    _run, job = _find_queue_job(queue, run_id, job_id)
    if job.get("job_type") not in REAL_PROVIDER_JOB_TYPES:
        raise ValueError("submit_provider_job only accepts generation jobs")
    if job.get("status") != "ready":
        raise ValueError(f"provider job is not ready: {job.get('status')}")
    if str(job.get("provider_id") or "") != str(adapter.provider_id or ""):
        raise ValueError("adapter provider_id does not match the queued job")
    operation = validate_provider_operation({
        **dict(job.get("operation") or {}),
        "attempt": int(job.get("attempt") or 0) + 1,
    })
    transition_job(
        project_dir,
        run_id=run_id,
        job_id=job_id,
        target_status="running",
        actor=actor,
        details={"authorization_id": authorization_id},
    )
    try:
        submitted = dict(adapter.submit(operation))
        provider_job_id = str(submitted.get("provider_job_id") or "").strip()
        if not provider_job_id:
            raise ValueError("provider adapter submit did not return provider_job_id")
    except Exception as exc:
        transition_job(
            project_dir,
            run_id=run_id,
            job_id=job_id,
            target_status="failed",
            actor=actor,
            details={"error": str(exc)},
        )
        raise
    transitioned = transition_job(
        project_dir,
        run_id=run_id,
        job_id=job_id,
        target_status="polling",
        actor=actor,
        details={"provider_job_id": provider_job_id},
    )
    transitioned_run, _transitioned_job = _find_queue_job(transitioned, run_id, job_id)
    simulation_only = bool(_transitioned_job.get("simulation_only"))
    counter = "simulation_adapter_calls" if simulation_only else "provider_calls"
    idempotent_replay = bool(submitted.get("idempotent_replay"))
    if not idempotent_replay:
        transitioned_run[counter] = int(transitioned_run.get(counter) or 0) + 1
    transitioned_run["updated_at"] = utc_now()
    truth = transitioned.setdefault("truth", {})
    if not idempotent_replay:
        truth[counter] = int(truth.get(counter) or 0) + 1
    if not simulation_only and not idempotent_replay:
        truth["paid_operations_executed"] = True
    truth["publication_allowed"] = False
    truth["prepare_only"] = not bool(truth.get("paid_operations_executed"))
    transitioned["updated_at"] = transitioned_run["updated_at"]
    write_json(project_dir / QUEUE_RELATIVE_PATH, transitioned)
    _append_event(
        project_dir,
        {
            "event_type": "provider_call_submitted",
            "run_id": run_id,
            "job_id": job_id,
            "actor": actor,
            "provider_id": adapter.provider_id,
            "provider_job_id": provider_job_id,
            "simulation_only": simulation_only,
            "idempotent_replay": idempotent_replay,
        },
    )
    return transitioned


def poll_provider_job(
    project_dir: Path,
    *,
    run_id: str,
    job_id: str,
    adapter: ProviderAdapter,
    actor: str,
) -> dict[str, Any]:
    """Poll once, downloading and hashing only when the provider reports success."""

    queue = load_queue(project_dir)
    _run, job = _find_queue_job(queue, run_id, job_id)
    if job.get("status") != "polling":
        raise ValueError(f"provider job is not polling: {job.get('status')}")
    if str(job.get("provider_id") or "") != str(adapter.provider_id or ""):
        raise ValueError("adapter provider_id does not match the queued job")
    provider_job_id = str(job.get("provider_job_id") or "").strip()
    if not provider_job_id:
        raise ValueError("polling job is missing provider_job_id")
    result = dict(adapter.query_job(provider_job_id))
    status = str(result.get("status") or "").strip().lower()
    if status in {"queued", "submitted", "running", "pending", "processing"}:
        return transition_job(
            project_dir,
            run_id=run_id,
            job_id=job_id,
            target_status="polling",
            actor=actor,
            details={"poll_attempts": int(job.get("poll_attempts") or 0) + 1},
        )
    if status == "failed":
        return transition_job(
            project_dir,
            run_id=run_id,
            job_id=job_id,
            target_status="failed",
            actor=actor,
            details={"error": str(result.get("error") or "provider job failed")},
        )
    if status != "succeeded":
        raise ValueError(f"provider adapter returned unsupported job status: {status or 'missing'}")
    output_path = _provider_output_path(project_dir, job)
    adapter.download_result(provider_job_id, output_path)
    if not output_path.is_file() or output_path.stat().st_size <= 0:
        raise ValueError("provider adapter did not create a non-empty result file")
    return transition_job(
        project_dir,
        run_id=run_id,
        job_id=job_id,
        target_status="succeeded",
        actor=actor,
        details={
            "provider_job_id": provider_job_id,
            "result_path": output_path.relative_to(project_dir.resolve()).as_posix(),
            "result_sha256": sha256_file(output_path),
            "error": "",
        },
    )


def cancel_provider_job(
    project_dir: Path,
    *,
    run_id: str,
    job_id: str,
    adapter: ProviderAdapter,
    actor: str,
) -> dict[str, Any]:
    queue = load_queue(project_dir)
    _run, job = _find_queue_job(queue, run_id, job_id)
    if job.get("status") not in {"ready", "running", "polling", "failed", "blocked", "waiting_dependency"}:
        raise ValueError(f"provider job cannot be cancelled from {job.get('status')}")
    if str(job.get("provider_id") or "") != str(adapter.provider_id or ""):
        raise ValueError("adapter provider_id does not match the queued job")
    provider_job_id = str(job.get("provider_job_id") or "").strip()
    if provider_job_id:
        adapter.cancel(provider_job_id)
    return transition_job(
        project_dir,
        run_id=run_id,
        job_id=job_id,
        target_status="cancelled",
        actor=actor,
    )


def run_local_auto_edit(
    project_dir: Path,
    *,
    run_id: str,
    job_id: str,
    actor: str,
) -> dict[str, Any]:
    """Render one accepted edit plan and advance QC to the final human gate."""

    from scripts.auto_edit_bridge_mvp import (
        render_plan,
        validate_plan,
    )

    queue = load_queue(project_dir)
    run, job = _find_queue_job(queue, run_id, job_id)
    if job.get("job_type") != "auto_edit":
        raise ValueError("run_local_auto_edit requires an auto_edit job")
    jobs_by_id = {
        item.get("job_id"): item
        for item in run.get("jobs", [])
        if isinstance(item, dict)
    }
    incomplete = [
        dependency
        for dependency in job.get("dependencies", [])
        if jobs_by_id.get(dependency, {}).get("status") != "succeeded"
    ]
    if incomplete:
        raise ValueError(f"auto edit dependencies are not approved: {', '.join(incomplete)}")
    if job.get("status") == "waiting_dependency":
        queue = transition_job(
            project_dir,
            run_id=run_id,
            job_id=job_id,
            target_status="ready",
            actor=actor,
            details={"blocking_reason": ""},
        )
        run, job = _find_queue_job(queue, run_id, job_id)
    if job.get("status") != "ready":
        raise ValueError(f"auto edit job is not ready: {job.get('status')}")
    plan_path = project_dir / "05_runtime" / "edit_plan.json"
    plan = read_json(plan_path, {})
    if not isinstance(plan, dict) or not plan:
        raise ValueError("05_runtime/edit_plan.json is required")
    validate_plan(plan, project_dir, check_files=True)
    transition_job(
        project_dir,
        run_id=run_id,
        job_id=job_id,
        target_status="running",
        actor=actor,
    )
    output_relative = Path("06_delivery") / "candidates" / f"{run_id}.mp4"
    output_path = project_dir / output_relative
    versioned_report_relative = Path("05_runtime") / "auto_edit_render_reports" / f"{run_id}.json"
    report_relative = Path("05_runtime") / "auto_edit_render_report.json"
    try:
        with tempfile.TemporaryDirectory(prefix="zaomeng-provider-auto-edit-") as temp:
            probe = render_plan(
                plan,
                output_path,
                Path(temp),
                project_dir,
                stem_dir=project_dir / "06_delivery" / "stems" / run_id,
            )
        structural_simulation = (plan.get("source_engine") or {}).get("mode") == "structural_simulation"
        report = {
            "report_version": "zaomeng.auto_edit_render_report.v1",
            "classification": (
                "zero-cost structural simulation render"
                if structural_simulation
                else "real local deterministic render"
            ),
            "run_id": run_id,
            "plan_path": plan_path.relative_to(project_dir).as_posix(),
            "plan_sha256": sha256_file(plan_path),
            "output_path": output_relative.as_posix(),
            "output_sha256": sha256_file(output_path),
            "versioned_report_path": versioned_report_relative.as_posix(),
            "real_provider_generation": not structural_simulation and any(
                item.get("job_type") in REAL_PROVIDER_JOB_TYPES
                and item.get("status") == "succeeded"
                and bool(item.get("provider_job_id"))
                for item in run.get("jobs", [])
                if isinstance(item, dict)
            ),
            "deterministic_validation": "passed",
            "ffmpeg_render": "passed",
            "ffprobe_validation": "passed",
            "probe": probe,
            "ai_review": "pending",
            "human_review": "pending",
            "publication_allowed": False,
        }
        write_json(project_dir / versioned_report_relative, report)
        write_json(project_dir / report_relative, report)
    except Exception as exc:
        transition_job(
            project_dir,
            run_id=run_id,
            job_id=job_id,
            target_status="failed",
            actor=actor,
            details={"error": str(exc)},
        )
        raise
    queue = transition_job(
        project_dir,
        run_id=run_id,
        job_id=job_id,
        target_status="succeeded",
        actor=actor,
        details={
            "result_path": output_relative.as_posix(),
            "result_sha256": report["output_sha256"],
            "error": "",
        },
    )
    run, _job = _find_queue_job(queue, run_id, job_id)
    qc_job = next(
        (
            item
            for item in run.get("jobs", [])
            if isinstance(item, dict)
            and item.get("job_type") == "technical_qc"
            and job_id in item.get("dependencies", [])
        ),
        None,
    )
    if not isinstance(qc_job, dict):
        raise ValueError("technical_qc job is missing")
    if qc_job.get("status") == "waiting_dependency":
        transition_job(
            project_dir,
            run_id=run_id,
            job_id=qc_job["job_id"],
            target_status="ready",
            actor=actor,
            details={"blocking_reason": ""},
        )
    transition_job(
        project_dir,
        run_id=run_id,
        job_id=qc_job["job_id"],
        target_status="running",
        actor=actor,
    )
    queue = transition_job(
        project_dir,
        run_id=run_id,
        job_id=qc_job["job_id"],
        target_status="succeeded",
        actor=actor,
        details={
            "result_path": report_relative.as_posix(),
            "result_sha256": sha256_file(project_dir / report_relative),
        },
    )
    run, _qc = _find_queue_job(queue, run_id, qc_job["job_id"])
    human_job = next(
        (
            item
            for item in run.get("jobs", [])
            if isinstance(item, dict)
            and item.get("job_type") == "final_human_review"
            and qc_job["job_id"] in item.get("dependencies", [])
        ),
        None,
    )
    if not isinstance(human_job, dict):
        raise ValueError("final_human_review job is missing")
    queue = transition_job(
        project_dir,
        run_id=run_id,
        job_id=human_job["job_id"],
        target_status="waiting_human",
        actor=actor,
        details={"blocking_reason": "请完整观看真实成片后批准或退回"},
    )
    active_run, _human = _find_queue_job(queue, run_id, human_job["job_id"])
    active_run["status"] = "waiting_human"
    active_run["updated_at"] = utc_now()
    queue["updated_at"] = active_run["updated_at"]
    write_json(project_dir / QUEUE_RELATIVE_PATH, queue)
    return queue


def public_execution_snapshot(project_dir: Path) -> dict[str, Any]:
    stages, blockers, final = _pipeline_snapshot(project_dir)
    queue = load_queue(project_dir)
    active_run = None
    active_run_id = str(queue.get("active_run_id") or "")
    if active_run_id:
        active_run = next(
            (item for item in queue.get("runs", []) if item.get("run_id") == active_run_id),
            None,
        )
    capabilities = provider_capability_snapshot(project_dir)
    real_ready = {
        item["provider_id"]: item["real_execution_ready"]
        for item in capabilities["providers"]
    }
    if not real_ready.get("seedance_2_0"):
        blockers.append("Seedance 真实适配器尚未解锁")
    if not real_ready.get("audio_provider") and any(
        item["stage_id"] == "audio_generation" and item["status"] != "optional"
        for item in stages
    ):
        blockers.append("声音真实适配器尚未解锁")
    if not real_ready.get("ffmpeg_local"):
        blockers.append("本机 FFmpeg/ffprobe 不可用")
    unique_blockers = list(dict.fromkeys(blockers))
    return {
        "version": "zaomeng.provider_execution_snapshot.v1",
        "terminal_output": "reviewable_final_video",
        "publication_allowed": False,
        "provider_calls_on_snapshot": 0,
        "capabilities": capabilities,
        "pipeline": stages,
        "blockers": unique_blockers,
        "ready_for_unattended_real_run": not unique_blockers,
        "final_evidence": final,
        "queue": {
            "available": bool(queue),
            "path": QUEUE_RELATIVE_PATH.as_posix(),
            "active_run": active_run,
            "run_count": len(queue.get("runs", [])) if isinstance(queue.get("runs"), list) else 0,
        },
        "next_action": (
            "final_human_review"
            if final["output_exists"] and final["human_review"] != "approved"
            else "prepare_or_refresh_execution_plan"
            if not active_run
            else "resolve_blockers"
            if unique_blockers
            else "start_authorized_execution"
        ),
    }


def run_zero_cost_simulation(output_dir: Path, *, cases: tuple[str, ...] = ("commercial", "narrative")) -> dict[str, Any]:
    """Run deterministic provider-free simulations and persist their evidence."""

    from scripts.auto_edit_bridge_mvp import simulate_case

    output_dir.mkdir(parents=True, exist_ok=True)
    reports = [simulate_case(case_name, output_dir) for case_name in cases]
    evidence = []
    for report in reports:
        output_path = Path(report["output"]["path"])
        evidence.append({
            "case": report["case"],
            "classification": report["classification"],
            "output_path": str(output_path),
            "output_sha256": sha256_file(output_path),
            "duration_ms": report["output"]["duration_ms"],
            "width": report["output"]["width"],
            "height": report["output"]["height"],
            "has_audio": report["output"]["has_audio"],
            "has_subtitles": report["output"]["has_subtitles"],
            "ffmpeg_render": report["ffmpeg_render"],
            "ffprobe_validation": report["ffprobe_validation"],
            "human_review": report["human_creative_approval"],
        })
    result = {
        "version": SIMULATION_REPORT_VERSION,
        "classification": "zero-cost structural simulation",
        "provider_calls": 0,
        "real_provider_generation": False,
        "paid_operations_executed": False,
        "publication_allowed": False,
        "terminal_output": "synthetic_reviewable_video",
        "cases": evidence,
        "final_human_review": "pending",
        "created_at": utc_now(),
    }
    write_json(output_dir / "provider_execution_simulation_report.json", result)
    return result
