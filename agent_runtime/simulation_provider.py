"""Persistent zero-cost provider adapter used by managed structural simulations.

This adapter never uses the network. It behaves like a small asynchronous
provider so the queue can prove submission, polling, retry, cancellation,
download, and restart recovery without pretending that a generative model ran.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping

from agent_runtime.provider_execution import read_json, sha256_file, utc_now, write_json


STATE_RELATIVE_PATH = Path("05_runtime/local_simulation_provider_jobs.json")
STATE_VERSION = "zaomeng.local_simulation_provider.v1"


class LocalSimulationProviderAdapter:
    """A durable provider-shaped adapter backed only by local FFmpeg."""

    provider_id = "local_simulation"

    def __init__(self, project_dir: Path) -> None:
        self.project_dir = project_dir.resolve()
        self.state_path = self.project_dir / STATE_RELATIVE_PATH

    def _load(self) -> dict[str, Any]:
        value = read_json(self.state_path, {})
        if not isinstance(value, dict):
            value = {}
        jobs = value.get("jobs")
        return {
            "version": STATE_VERSION,
            "updated_at": str(value.get("updated_at") or utc_now()),
            "jobs": jobs if isinstance(jobs, dict) else {},
        }

    def _save(self, state: dict[str, Any]) -> None:
        state["updated_at"] = utc_now()
        write_json(self.state_path, state)

    @staticmethod
    def _idempotency_key(operation: Mapping[str, Any]) -> str:
        return f"{operation.get('operation_id')}:{int(operation.get('attempt') or 0)}"

    @classmethod
    def _job_id(cls, operation: Mapping[str, Any]) -> str:
        digest = hashlib.sha256(cls._idempotency_key(operation).encode("utf-8")).hexdigest()
        return f"simjob_{digest[:24]}"

    def submit(self, operation: Mapping[str, Any]) -> Mapping[str, Any]:
        if str(operation.get("provider_id") or "") != self.provider_id:
            raise ValueError("local simulation adapter received a different provider_id")
        if str(operation.get("action") or "") != "generate":
            raise ValueError("local simulation adapter only supports generate")
        if str(operation.get("media_type") or "") not in {"video", "audio"}:
            raise ValueError("local simulation adapter only supports video or audio")
        state = self._load()
        key = self._idempotency_key(operation)
        existing = next(
            (
                item
                for item in state["jobs"].values()
                if isinstance(item, dict) and item.get("idempotency_key") == key
            ),
            None,
        )
        if isinstance(existing, dict):
            return {
                "provider_job_id": existing["provider_job_id"],
                "status": existing["status"],
                "idempotent_replay": True,
            }
        provider_job_id = self._job_id(operation)
        parameters = operation.get("parameters")
        state["jobs"][provider_job_id] = {
            "provider_job_id": provider_job_id,
            "idempotency_key": key,
            "operation": dict(operation),
            "parameters": dict(parameters) if isinstance(parameters, dict) else {},
            "status": "pending",
            "poll_count": 0,
            "cancelled_at": "",
            "result_path": "",
            "result_sha256": "",
            "created_at": utc_now(),
            "updated_at": utc_now(),
        }
        self._save(state)
        return {
            "provider_job_id": provider_job_id,
            "status": "pending",
            "idempotent_replay": False,
        }

    def query_job(self, provider_job_id: str) -> Mapping[str, Any]:
        state = self._load()
        job = state["jobs"].get(provider_job_id)
        if not isinstance(job, dict):
            raise ValueError(f"unknown local simulation job: {provider_job_id}")
        if job.get("status") == "cancelled":
            return {"status": "failed", "error": "local simulation job was cancelled"}
        if job.get("status") in {"succeeded", "failed"}:
            return {
                "status": job["status"],
                "error": str(job.get("error") or ""),
            }
        job["poll_count"] = int(job.get("poll_count") or 0) + 1
        parameters = job.get("parameters") if isinstance(job.get("parameters"), dict) else {}
        failure_mode = str(parameters.get("failure_mode") or "")
        attempt = int((job.get("operation") or {}).get("attempt") or 0)
        if failure_mode == "timeout":
            status = "pending"
        elif failure_mode == "provider_failed":
            status = "failed"
        elif failure_mode == "fail_once" and attempt <= 1:
            status = "failed"
        elif job["poll_count"] < max(1, int(parameters.get("success_after_polls") or 2)):
            status = "pending"
        else:
            status = "succeeded"
        job["status"] = status
        job["updated_at"] = utc_now()
        if status == "failed":
            job["error"] = "injected zero-cost provider failure"
        self._save(state)
        return {
            "status": status,
            "error": str(job.get("error") or ""),
            "poll_count": job["poll_count"],
        }

    def cancel(self, provider_job_id: str) -> Mapping[str, Any]:
        state = self._load()
        job = state["jobs"].get(provider_job_id)
        if not isinstance(job, dict):
            raise ValueError(f"unknown local simulation job: {provider_job_id}")
        if job.get("status") == "succeeded":
            raise ValueError("completed local simulation job cannot be cancelled")
        job["status"] = "cancelled"
        job["cancelled_at"] = utc_now()
        job["updated_at"] = utc_now()
        self._save(state)
        return {"status": "cancelled", "provider_job_id": provider_job_id}

    @staticmethod
    def _run_ffmpeg(arguments: list[str]) -> None:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("FFmpeg is required for zero-cost simulation")
        completed = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *arguments],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if completed.returncode != 0:
            raise RuntimeError(f"FFmpeg simulation failed: {completed.stdout[-4000:]}")

    @classmethod
    def _render_video(cls, output_path: Path, parameters: Mapping[str, Any], seed: str) -> None:
        duration = max(0.5, int(parameters.get("duration_ms") or 1200) / 1000)
        width = max(64, int(parameters.get("width") or 360))
        height = max(64, int(parameters.get("height") or 640))
        fps = max(1, int(parameters.get("fps") or 30))
        color = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:6]
        cls._run_ffmpeg([
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x{color}:s={width}x{height}:r={fps}:d={duration:.3f}",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output_path),
        ])

    @classmethod
    def _render_audio(cls, output_path: Path, parameters: Mapping[str, Any]) -> None:
        duration = max(0.5, int(parameters.get("duration_ms") or 2100) / 1000)
        frequency = min(1200, max(80, int(parameters.get("frequency") or 220)))
        cls._run_ffmpeg([
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={frequency}:sample_rate=48000:duration={duration:.3f}",
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ])

    def download_result(self, provider_job_id: str, output_path: Path) -> Mapping[str, Any]:
        state = self._load()
        job = state["jobs"].get(provider_job_id)
        if not isinstance(job, dict):
            raise ValueError(f"unknown local simulation job: {provider_job_id}")
        if job.get("status") != "succeeded":
            raise ValueError("local simulation result is not ready for download")
        output_path = output_path.resolve()
        if not output_path.is_relative_to(self.project_dir):
            raise ValueError("local simulation output must stay inside the project")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        operation = job.get("operation") if isinstance(job.get("operation"), dict) else {}
        parameters = job.get("parameters") if isinstance(job.get("parameters"), dict) else {}
        if operation.get("media_type") == "video":
            self._render_video(output_path, parameters, provider_job_id)
        elif operation.get("media_type") == "audio":
            self._render_audio(output_path, parameters)
        else:
            raise ValueError("unsupported local simulation media type")
        if not output_path.is_file() or output_path.stat().st_size <= 0:
            raise RuntimeError("local simulation did not create a non-empty result")
        job["result_path"] = output_path.relative_to(self.project_dir).as_posix()
        job["result_sha256"] = sha256_file(output_path)
        job["updated_at"] = utc_now()
        self._save(state)
        return {
            "status": "downloaded",
            "path": job["result_path"],
            "sha256": job["result_sha256"],
            "classification": "structural_simulation",
            "real_provider_generation": False,
        }
