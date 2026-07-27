"""Durable queue worker and end-to-end zero-cost acceptance fixture."""

from __future__ import annotations

import copy
import shutil
import tempfile
from pathlib import Path
from typing import Any, Mapping

from agent_runtime.provider_execution import (
    EVENTS_RELATIVE_PATH,
    QUEUE_RELATIVE_PATH,
    REAL_PROVIDER_JOB_TYPES,
    _append_event,
    _find_queue_job,
    load_queue,
    poll_provider_job,
    prepare_execution_queue,
    read_json,
    run_local_auto_edit,
    sha256_file,
    submit_provider_job,
    transition_job,
    utc_now,
    write_json,
)
from agent_runtime.simulation_provider import LocalSimulationProviderAdapter


WORKER_REPORT_VERSION = "zaomeng.provider_worker_report.v1"


def _active_run(queue: Mapping[str, Any], run_id: str | None = None) -> dict[str, Any]:
    target = str(run_id or queue.get("active_run_id") or "")
    run = next(
        (
            item
            for item in queue.get("runs", [])
            if isinstance(item, dict) and item.get("run_id") == target
        ),
        None,
    )
    if not isinstance(run, dict):
        raise ValueError(f"unknown active run: {target or 'missing'}")
    return run


def _refresh_run_status(project_dir: Path, run_id: str) -> dict[str, Any]:
    queue = load_queue(project_dir)
    run = _active_run(queue, run_id)
    jobs = [item for item in run.get("jobs", []) if isinstance(item, dict)]
    statuses = {str(item.get("status") or "") for item in jobs}
    final_human = next(
        (item for item in jobs if item.get("job_type") == "final_human_review"),
        {},
    )
    exhausted_failure = any(
        item.get("status") == "failed"
        and int(item.get("attempt") or 0) >= int(item.get("attempt_limit") or 1)
        for item in jobs
    )
    if final_human.get("status") == "waiting_human":
        status = "waiting_human"
    elif exhausted_failure:
        status = "failed"
    elif "running" in statuses or "polling" in statuses:
        status = "running"
    elif "blocked" in statuses:
        status = "blocked"
    elif jobs and all(item.get("status") == "succeeded" for item in jobs):
        status = "completed"
    elif jobs and all(item.get("status") in {"succeeded", "cancelled"} for item in jobs):
        status = "cancelled"
    else:
        status = "ready"
    run["status"] = status
    run["updated_at"] = utc_now()
    queue["updated_at"] = run["updated_at"]
    write_json(project_dir / QUEUE_RELATIVE_PATH, queue)
    return queue


def _tick_result(
    project_dir: Path,
    run_id: str,
    *,
    action: str,
    job_id: str = "",
    progressed: bool,
    note: str = "",
) -> dict[str, Any]:
    queue = _refresh_run_status(project_dir, run_id)
    run = _active_run(queue, run_id)
    return {
        "action": action,
        "job_id": job_id,
        "progressed": progressed,
        "note": note,
        "run_status": run.get("status"),
    }


def _record_recovered_submission(
    project_dir: Path,
    run_id: str,
    job_id: str,
    *,
    simulation_only: bool,
    idempotent_replay: bool,
    actor: str,
    provider_id: str,
    provider_job_id: str,
) -> None:
    queue = load_queue(project_dir)
    run, _job = _find_queue_job(queue, run_id, job_id)
    # A queue still in `running` has not reached submit_provider_job's counter
    # write. Count the recovered submission once even when the adapter confirms
    # that its own durable record is an idempotent replay.
    counter = "simulation_adapter_calls" if simulation_only else "provider_calls"
    run[counter] = int(run.get(counter) or 0) + 1
    truth = queue.setdefault("truth", {})
    truth[counter] = int(truth.get(counter) or 0) + 1
    if not simulation_only:
        truth["paid_operations_executed"] = True
    truth["publication_allowed"] = False
    truth["prepare_only"] = not bool(truth.get("paid_operations_executed"))
    run["updated_at"] = utc_now()
    queue["updated_at"] = run["updated_at"]
    write_json(project_dir / QUEUE_RELATIVE_PATH, queue)
    _append_event(
        project_dir,
        {
            "event_type": "provider_submission_recovered",
            "run_id": run_id,
            "job_id": job_id,
            "actor": actor,
            "provider_id": provider_id,
            "provider_job_id": provider_job_id,
            "simulation_only": simulation_only,
            "idempotent_replay": idempotent_replay,
        },
    )


def _recover_running_submission(
    project_dir: Path,
    run_id: str,
    job: Mapping[str, Any],
    *,
    adapter: Any,
    actor: str,
) -> None:
    """Recover a crash between durable running state and stored provider id."""

    operation = dict(job.get("operation") or {})
    operation["attempt"] = int(job.get("attempt") or 0)
    submitted = dict(adapter.submit(operation))
    provider_job_id = str(submitted.get("provider_job_id") or "").strip()
    if not provider_job_id:
        raise ValueError("recovered adapter submission did not return provider_job_id")
    transition_job(
        project_dir,
        run_id=run_id,
        job_id=str(job["job_id"]),
        target_status="polling",
        actor=actor,
        details={"provider_job_id": provider_job_id},
    )
    _record_recovered_submission(
        project_dir,
        run_id,
        str(job["job_id"]),
        simulation_only=bool(job.get("simulation_only")),
        idempotent_replay=bool(submitted.get("idempotent_replay")),
        actor=actor,
        provider_id=str(job.get("provider_id") or ""),
        provider_job_id=provider_job_id,
    )


def _structural_review(
    project_dir: Path,
    run_id: str,
    review_job: Mapping[str, Any],
    dependency: Mapping[str, Any],
    *,
    actor: str,
) -> None:
    from scripts.auto_edit_bridge_mvp import probe_media

    raw_path = str(dependency.get("result_path") or "")
    media_path = Path(raw_path) if Path(raw_path).is_absolute() else project_dir / raw_path
    if not media_path.is_file():
        raise ValueError("structural review dependency has no local media")
    actual_sha = sha256_file(media_path)
    if actual_sha != str(dependency.get("result_sha256") or ""):
        raise ValueError("structural review dependency hash does not match")
    probe = probe_media(media_path)
    expected = "video" if dependency.get("job_type") == "video_generation" else "audio"
    if expected == "video" and (probe.get("width", 0) <= 0 or probe.get("height", 0) <= 0):
        raise ValueError("structural video review found no video stream")
    if expected == "audio" and not probe.get("has_audio"):
        raise ValueError("structural audio review found no audio stream")
    evidence_relative = Path("05_runtime") / "structural_reviews" / f"{review_job['job_id']}.json"
    evidence = {
        "version": "zaomeng.structural_media_review.v1",
        "classification": "structural_simulation",
        "review_job_id": review_job["job_id"],
        "dependency_job_id": dependency["job_id"],
        "media_path": raw_path,
        "media_sha256": actual_sha,
        "deterministic_validation": "passed",
        "probe": probe,
        "creative_approval": "not_performed",
        "human_approval": "not_performed",
        "grants_approval": False,
        "publication_allowed": False,
        "reviewed_at": utc_now(),
    }
    write_json(project_dir / evidence_relative, evidence)
    transition_job(
        project_dir,
        run_id=run_id,
        job_id=str(review_job["job_id"]),
        target_status="ready",
        actor=actor,
        details={"blocking_reason": ""},
    )
    transition_job(
        project_dir,
        run_id=run_id,
        job_id=str(review_job["job_id"]),
        target_status="running",
        actor=actor,
    )
    transition_job(
        project_dir,
        run_id=run_id,
        job_id=str(review_job["job_id"]),
        target_status="succeeded",
        actor=actor,
        details={
            "result_path": evidence_relative.as_posix(),
            "result_sha256": sha256_file(project_dir / evidence_relative),
            "review_classification": "structural_simulation",
            "grants_approval": False,
            "blocking_reason": "",
        },
    )


def tick_execution_queue(
    project_dir: Path,
    *,
    adapters: Mapping[str, Any],
    actor: str,
    run_id: str | None = None,
    authorization_ids: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Advance one durable queue unit while preserving human and cost gates."""

    project_dir = project_dir.resolve()
    queue = load_queue(project_dir)
    run = _active_run(queue, run_id)
    current_run_id = str(run["run_id"])
    jobs = [item for item in run.get("jobs", []) if isinstance(item, dict)]
    jobs_by_id = {str(item.get("job_id")): item for item in jobs}
    auth = dict(authorization_ids or {})

    for job in jobs:
        if job.get("job_type") not in REAL_PROVIDER_JOB_TYPES:
            continue
        provider_id = str(job.get("provider_id") or "")
        adapter = adapters.get(provider_id)
        if job.get("status") == "running" and not job.get("provider_job_id"):
            if adapter is None:
                return _tick_result(
                    project_dir,
                    current_run_id,
                    action="adapter_missing",
                    job_id=str(job["job_id"]),
                    progressed=False,
                    note=f"missing adapter: {provider_id}",
                )
            try:
                _recover_running_submission(
                    project_dir,
                    current_run_id,
                    job,
                    adapter=adapter,
                    actor=actor,
                )
            except Exception as exc:
                transition_job(
                    project_dir,
                    run_id=current_run_id,
                    job_id=str(job["job_id"]),
                    target_status="failed",
                    actor=actor,
                    details={"error": f"restart recovery failed: {exc}"},
                )
            return _tick_result(
                project_dir,
                current_run_id,
                action="submission_recovered",
                job_id=str(job["job_id"]),
                progressed=True,
            )

    for job in jobs:
        if job.get("job_type") not in REAL_PROVIDER_JOB_TYPES or job.get("status") != "failed":
            continue
        if int(job.get("attempt") or 0) < int(job.get("attempt_limit") or 1):
            transition_job(
                project_dir,
                run_id=current_run_id,
                job_id=str(job["job_id"]),
                target_status="ready",
                actor=actor,
                details={
                    "provider_job_id": "",
                    "result_path": "",
                    "result_sha256": "",
                    "poll_attempts": 0,
                    "error": "",
                    "blocking_reason": "",
                },
            )
            return _tick_result(
                project_dir,
                current_run_id,
                action="retry_scheduled",
                job_id=str(job["job_id"]),
                progressed=True,
            )

    for job in jobs:
        if job.get("job_type") not in REAL_PROVIDER_JOB_TYPES or job.get("status") != "ready":
            continue
        provider_id = str(job.get("provider_id") or "")
        adapter = adapters.get(provider_id)
        if adapter is None:
            return _tick_result(
                project_dir,
                current_run_id,
                action="adapter_missing",
                job_id=str(job["job_id"]),
                progressed=False,
                note=f"missing adapter: {provider_id}",
            )
        authorization_id = "" if job.get("simulation_only") else str(auth.get(provider_id) or "")
        if not job.get("simulation_only") and not authorization_id:
            return _tick_result(
                project_dir,
                current_run_id,
                action="cost_authorization_required",
                job_id=str(job["job_id"]),
                progressed=False,
                note="real provider execution remains locked",
            )
        try:
            submit_provider_job(
                project_dir,
                run_id=current_run_id,
                job_id=str(job["job_id"]),
                adapter=adapter,
                authorization_id=authorization_id,
                actor=actor,
            )
        except Exception as exc:
            return _tick_result(
                project_dir,
                current_run_id,
                action="submission_failed",
                job_id=str(job["job_id"]),
                progressed=True,
                note=str(exc),
            )
        return _tick_result(
            project_dir,
            current_run_id,
            action="submitted",
            job_id=str(job["job_id"]),
            progressed=True,
        )

    queue = load_queue(project_dir)
    run = _active_run(queue, current_run_id)
    jobs = [item for item in run.get("jobs", []) if isinstance(item, dict)]
    for job in jobs:
        if job.get("job_type") not in REAL_PROVIDER_JOB_TYPES or job.get("status") != "polling":
            continue
        if int(job.get("poll_attempts") or 0) >= int(job.get("poll_limit") or 5):
            transition_job(
                project_dir,
                run_id=current_run_id,
                job_id=str(job["job_id"]),
                target_status="failed",
                actor=actor,
                details={"error": "provider polling limit exceeded"},
            )
            return _tick_result(
                project_dir,
                current_run_id,
                action="poll_timeout",
                job_id=str(job["job_id"]),
                progressed=True,
            )
        provider_id = str(job.get("provider_id") or "")
        adapter = adapters.get(provider_id)
        if adapter is None:
            return _tick_result(
                project_dir,
                current_run_id,
                action="adapter_missing",
                job_id=str(job["job_id"]),
                progressed=False,
                note=f"missing adapter: {provider_id}",
            )
        try:
            poll_provider_job(
                project_dir,
                run_id=current_run_id,
                job_id=str(job["job_id"]),
                adapter=adapter,
                actor=actor,
            )
        except Exception as exc:
            queue_after_error = load_queue(project_dir)
            _run_after_error, saved_job = _find_queue_job(
                queue_after_error,
                current_run_id,
                str(job["job_id"]),
            )
            if saved_job.get("status") == "polling":
                transition_job(
                    project_dir,
                    run_id=current_run_id,
                    job_id=str(job["job_id"]),
                    target_status="failed",
                    actor=actor,
                    details={"error": str(exc)},
                )
            return _tick_result(
                project_dir,
                current_run_id,
                action="poll_failed",
                job_id=str(job["job_id"]),
                progressed=True,
                note=str(exc),
            )
        return _tick_result(
            project_dir,
            current_run_id,
            action="polled",
            job_id=str(job["job_id"]),
            progressed=True,
        )

    queue = load_queue(project_dir)
    run = _active_run(queue, current_run_id)
    jobs = [item for item in run.get("jobs", []) if isinstance(item, dict)]
    jobs_by_id = {str(item.get("job_id")): item for item in jobs}
    for job in jobs:
        if job.get("status") != "waiting_dependency":
            continue
        dependencies = [
            jobs_by_id.get(str(dependency), {})
            for dependency in job.get("dependencies", [])
        ]
        terminal_bad = [
            dependency
            for dependency in dependencies
            if dependency.get("status") in {"blocked", "cancelled"}
            or (
                dependency.get("status") == "failed"
                and int(dependency.get("attempt") or 0)
                >= int(dependency.get("attempt_limit") or 1)
            )
        ]
        if terminal_bad:
            transition_job(
                project_dir,
                run_id=current_run_id,
                job_id=str(job["job_id"]),
                target_status="blocked",
                actor=actor,
                details={"blocking_reason": "上游任务已终止，需要人工处理"},
            )
            return _tick_result(
                project_dir,
                current_run_id,
                action="downstream_blocked",
                job_id=str(job["job_id"]),
                progressed=True,
            )
        if not dependencies or not all(item.get("status") == "succeeded" for item in dependencies):
            continue
        if job.get("job_type") in {"video_review", "audio_review"}:
            if job.get("simulation_only"):
                try:
                    _structural_review(
                        project_dir,
                        current_run_id,
                        job,
                        dependencies[0],
                        actor=actor,
                    )
                except Exception as exc:
                    saved_queue = load_queue(project_dir)
                    _saved_run, saved_review = _find_queue_job(
                        saved_queue,
                        current_run_id,
                        str(job["job_id"]),
                    )
                    if saved_review.get("status") == "running":
                        transition_job(
                            project_dir,
                            run_id=current_run_id,
                            job_id=str(job["job_id"]),
                            target_status="failed",
                            actor=actor,
                            details={"error": f"结构验证失败：{exc}"},
                        )
                    elif saved_review.get("status") == "waiting_dependency":
                        transition_job(
                            project_dir,
                            run_id=current_run_id,
                            job_id=str(job["job_id"]),
                            target_status="blocked",
                            actor=actor,
                            details={"blocking_reason": f"结构验证失败：{exc}"},
                        )
                return _tick_result(
                    project_dir,
                    current_run_id,
                    action="structural_review",
                    job_id=str(job["job_id"]),
                    progressed=True,
                )
            transition_job(
                project_dir,
                run_id=current_run_id,
                job_id=str(job["job_id"]),
                target_status="waiting_human",
                actor=actor,
                details={"blocking_reason": "等待独立审核与人工选择；执行器不会自批"},
            )
            return _tick_result(
                project_dir,
                current_run_id,
                action="human_review_required",
                job_id=str(job["job_id"]),
                progressed=True,
            )
        if job.get("job_type") == "auto_edit":
            try:
                run_local_auto_edit(
                    project_dir,
                    run_id=current_run_id,
                    job_id=str(job["job_id"]),
                    actor=actor,
                )
            except Exception as exc:
                failed_queue = load_queue(project_dir)
                _failed_run, failed_edit = _find_queue_job(
                    failed_queue,
                    current_run_id,
                    str(job["job_id"]),
                )
                if failed_edit.get("status") == "ready":
                    transition_job(
                        project_dir,
                        run_id=current_run_id,
                        job_id=str(job["job_id"]),
                        target_status="running",
                        actor=actor,
                    )
                    transition_job(
                        project_dir,
                        run_id=current_run_id,
                        job_id=str(job["job_id"]),
                        target_status="failed",
                        actor=actor,
                        details={"error": str(exc)},
                    )
                elif failed_edit.get("status") == "running":
                    transition_job(
                        project_dir,
                        run_id=current_run_id,
                        job_id=str(job["job_id"]),
                        target_status="failed",
                        actor=actor,
                        details={"error": str(exc)},
                    )
                return _tick_result(
                    project_dir,
                    current_run_id,
                    action="local_auto_edit_failed",
                    job_id=str(job["job_id"]),
                    progressed=True,
                    note=str(exc),
                )
            return _tick_result(
                project_dir,
                current_run_id,
                action="local_auto_edit",
                job_id=str(job["job_id"]),
                progressed=True,
            )

    return _tick_result(
        project_dir,
        current_run_id,
        action="stable",
        progressed=False,
        note="queue has reached a human gate or terminal state",
    )


def run_until_stable(
    project_dir: Path,
    *,
    adapters: Mapping[str, Any],
    actor: str,
    run_id: str | None = None,
    authorization_ids: Mapping[str, str] | None = None,
    max_ticks: int = 200,
) -> dict[str, Any]:
    if max_ticks < 1:
        raise ValueError("max_ticks must be positive")
    actions: list[dict[str, Any]] = []
    for _index in range(max_ticks):
        result = tick_execution_queue(
            project_dir,
            adapters=adapters,
            actor=actor,
            run_id=run_id,
            authorization_ids=authorization_ids,
        )
        actions.append(result)
        if not result["progressed"]:
            break
    else:
        raise RuntimeError("provider worker exceeded its bounded tick limit")
    queue = load_queue(project_dir)
    run = _active_run(queue, run_id)
    return {
        "version": WORKER_REPORT_VERSION,
        "run_id": run["run_id"],
        "run_status": run.get("status"),
        "tick_count": len(actions),
        "actions": actions,
        "provider_calls": int(run.get("provider_calls") or 0),
        "simulation_adapter_calls": int(run.get("simulation_adapter_calls") or 0),
        "paid_operations_executed": bool((queue.get("truth") or {}).get("paid_operations_executed")),
        "publication_allowed": False,
        "final_human_review": next(
            (
                item.get("status")
                for item in run.get("jobs", [])
                if isinstance(item, dict) and item.get("job_type") == "final_human_review"
            ),
            "missing",
        ),
    }


def build_zero_cost_pipeline_fixture(
    project_dir: Path,
    *,
    scenario: str = "success",
) -> dict[str, Any]:
    """Build a fresh synthetic project whose media must come through the adapter."""

    if scenario not in {"success", "fail_once", "timeout"}:
        raise ValueError("scenario must be success, fail_once, or timeout")
    project_dir = project_dir.resolve()
    if project_dir.exists() and any(project_dir.iterdir()):
        raise ValueError("zero-cost fixture output directory must be empty")
    for relative in ("03_audio", "04_videos", "05_runtime", "06_delivery"):
        (project_dir / relative).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="zaomeng-zero-cost-fixture-") as temp:
        from scripts.auto_edit_bridge_mvp import simulate_case

        staging_root = Path(temp) / "fixture"
        simulate_case("commercial", staging_root)
        source = staging_root / "commercial"
        plan = copy.deepcopy(read_json(source / "edit_plan.json", {}))
        edit_job = copy.deepcopy(read_json(source / "auto_edit_job.json", {}))
        cue_sheet = copy.deepcopy(read_json(source / "audio_cue_sheet.json", {}))
        if not isinstance(plan, dict) or not isinstance(edit_job, dict) or not isinstance(cue_sheet, dict):
            raise RuntimeError("could not construct structural simulation contracts")

        selected_paths: dict[str, str] = {}
        video_items: list[dict[str, Any]] = []
        for index, clip in enumerate(plan.get("clips", []), 1):
            unit_id = f"unit_{index:03d}"
            relative = f"04_videos/{unit_id}.mp4"
            selected_paths[str(clip.get("candidate_id") or "")] = relative
            clip["path"] = relative
            clip["has_audio"] = False
            clip["use_original_audio"] = False
            clip["review_status"] = "structural_simulation"
            clip["review_evidence_path"] = "simulation_only"
            video_items.append({
                "unit_id": unit_id,
                "status": "ready_to_generate",
                "output_path": relative,
                "duration_seconds": max(1.0, int(clip["source_out_ms"]) / 1000 + 0.2),
                "simulation_failure_mode": (
                    scenario if index == 1 and scenario != "success" else ""
                ),
            })

        primary_relative = "03_audio/primary.wav"
        plan["primary_audio"]["path"] = primary_relative
        plan["source_engine"]["source_revision"] = "local_simulation_provider.v1"
        plan["audio_cue_sheet_path"] = "03_audio/audio_cue_sheet.json"
        edit_job["primary_audio"]["path"] = primary_relative
        edit_job["audio_cue_sheet_path"] = "03_audio/audio_cue_sheet.json"
        for beat in edit_job.get("visual_beats", []):
            selected = selected_paths.get(
                str((beat.get("candidates") or [{}])[0].get("candidate_id") or "")
            )
            if not selected:
                continue
            beat["candidates"] = [beat["candidates"][0]]
            beat["candidates"][0]["path"] = selected
            beat["candidates"][0]["has_audio"] = False
            beat["candidates"][0]["default_use_original_audio"] = False
            beat["candidates"][0]["review_status"] = "structural_simulation"
            beat["candidates"][0]["review_evidence_path"] = "simulation_only"

        copied_tracks: dict[str, str] = {}
        for index, track in enumerate(plan.get("audio_tracks", []), 1):
            original = str(track.get("path") or "")
            source_path = Path(original)
            relative = f"03_audio/support_{index:03d}{source_path.suffix or '.wav'}"
            if source_path.is_file():
                shutil.copy2(source_path, project_dir / relative)
            track["path"] = relative
            copied_tracks[original] = relative
        for track in edit_job.get("audio_tracks", []):
            track["path"] = copied_tracks.get(str(track.get("path") or ""), str(track.get("path") or ""))
        for track in cue_sheet.get("tracks", []):
            track["path"] = copied_tracks.get(str(track.get("path") or ""), str(track.get("path") or ""))

        write_json(project_dir / "05_runtime" / "edit_plan.json", plan)
        write_json(project_dir / "05_runtime" / "auto_edit_job.json", edit_job)
        write_json(project_dir / "03_audio" / "audio_cue_sheet.json", cue_sheet)

    write_json(
        project_dir / "05_runtime" / "project_manifest.json",
        {
            "version": "zaomeng.project_manifest.v1",
            "project_id": f"zero_cost_{scenario}",
            "project_name": f"零成本全链模拟 · {scenario}",
            "classification": "structural_simulation",
            "publication_allowed": False,
        },
    )
    write_json(
        project_dir / "04_videos" / "video_manifest.json",
        {
            "version": "2.0",
            "project_name": f"零成本全链模拟 · {scenario}",
            "items": video_items,
        },
    )
    write_json(
        project_dir / "03_audio" / "audio_manifest.json",
        {
            "version": "2.0",
            "project_name": f"零成本全链模拟 · {scenario}",
            "reference_index_path": "simulation_only",
            "items": [{
                "audio_id": "primary_audio",
                "layer": "voiceover",
                "status": "planned",
                "output_path": primary_relative,
                "duration_seconds": int(plan["timeline"]["duration_ms"]) / 1000,
            }],
        },
    )
    write_json(
        project_dir / "05_runtime" / "simulation_boundary.json",
        {
            "version": "zaomeng.simulation_boundary.v1",
            "classification": "structural_simulation",
            "real_provider_generation": False,
            "creative_quality_claimed": False,
            "human_approval_claimed": False,
            "paid_operations_allowed": False,
            "publication_allowed": False,
            "scenario": scenario,
            "created_at": utc_now(),
        },
    )
    return prepare_execution_queue(project_dir, actor="zero_cost_fixture_builder", mode="simulation")


def run_zero_cost_pipeline_acceptance(
    project_dir: Path,
    *,
    scenario: str = "success",
    max_ticks: int = 200,
) -> dict[str, Any]:
    queue = build_zero_cost_pipeline_fixture(project_dir, scenario=scenario)
    adapter = LocalSimulationProviderAdapter(project_dir)
    worker = run_until_stable(
        project_dir,
        adapters={adapter.provider_id: adapter},
        actor="zero_cost_managed_worker",
        run_id=str(queue["active_run_id"]),
        max_ticks=max_ticks,
    )
    render_report = read_json(project_dir / "05_runtime" / "auto_edit_render_report.json", {})
    output_path = ""
    output_sha256 = ""
    if isinstance(render_report, dict):
        output_path = str(render_report.get("output_path") or "")
        candidate = project_dir / output_path if output_path else Path()
        if output_path and candidate.is_file():
            output_sha256 = sha256_file(candidate)
    report = {
        **worker,
        "classification": "zero-cost structural simulation",
        "scenario": scenario,
        "real_provider_generation": False,
        "creative_approval": "not_performed",
        "human_approval": "pending" if worker["final_human_review"] == "waiting_human" else "not_reached",
        "output_path": output_path,
        "output_sha256": output_sha256,
        "events_path": EVENTS_RELATIVE_PATH.as_posix(),
        "created_at": utc_now(),
    }
    write_json(project_dir / "05_runtime" / "zero_cost_executor_report.json", report)
    return report
