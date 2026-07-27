from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from agent_runtime.cost_authorization import paid_provider_authorization_status
from agent_runtime.provider_execution import (
    QUEUE_RELATIVE_PATH,
    prepare_execution_queue,
    provider_capability_snapshot,
    public_execution_snapshot,
    poll_provider_job,
    run_zero_cost_simulation,
    run_local_auto_edit,
    submit_provider_job,
    transition_job,
    validate_provider_operation,
)


class SuccessfulFakeVideoAdapter:
    provider_id = "seedance_2_0"

    def submit(self, operation: dict) -> dict:
        return {"provider_job_id": "provider_job_test"}

    def query_job(self, provider_job_id: str) -> dict:
        return {"status": "succeeded"}

    def cancel(self, provider_job_id: str) -> dict:
        return {"status": "cancelled"}

    def download_result(self, provider_job_id: str, output_path: Path) -> dict:
        output_path.write_bytes(b"synthetic-provider-result")
        return {"status": "downloaded"}


class ProviderExecutionCenterTests(unittest.TestCase):
    def make_project(self, root: Path) -> Path:
        project = root / "work" / "demo"
        (project / "03_audio").mkdir(parents=True)
        (project / "04_videos").mkdir(parents=True)
        (project / "05_runtime").mkdir(parents=True)
        (project / "05_runtime" / "project_manifest.json").write_text(
            json.dumps({"project_id": "project_demo", "project_name": "Demo"}),
            encoding="utf-8",
        )
        (project / "04_videos" / "video_manifest.json").write_text(
            json.dumps({
                "version": "2.0",
                "project_name": "Demo",
                "items": [{
                    "unit_id": "unit_001",
                    "status": "ready_to_generate",
                    "output_path": "04_videos/unit_001.mp4",
                }],
            }),
            encoding="utf-8",
        )
        (project / "03_audio" / "audio_manifest.json").write_text(
            json.dumps({
                "version": "2.0",
                "project_name": "Demo",
                "reference_index_path": "01_assets/reference-index.md",
                "items": [{
                    "audio_id": "audio-001",
                    "layer": "voiceover",
                    "status": "planned",
                    "output_path": "03_audio/audio-001.wav",
                }],
            }),
            encoding="utf-8",
        )
        return project

    def test_capability_discovery_does_not_treat_keys_as_spend_permission(self) -> None:
        snapshot = provider_capability_snapshot(
            environ={
                "OPENAI_API_KEY": "configured-but-secret",
                "SEEDANCE_API_KEY": "configured-but-secret",
            },
            which=lambda name: f"/usr/bin/{name}" if name in {"ffmpeg", "ffprobe"} else None,
        )
        providers = {item["provider_id"]: item for item in snapshot["providers"]}
        self.assertTrue(providers["gpt_image_2"]["configured"])
        self.assertFalse(providers["gpt_image_2"]["real_execution_ready"])
        self.assertTrue(providers["seedance_2_0"]["configured"])
        self.assertFalse(providers["seedance_2_0"]["real_execution_ready"])
        self.assertFalse(providers["comfyui_local"]["configured"])
        self.assertFalse(providers["comfyui_local"]["real_execution_ready"])
        self.assertFalse(snapshot["policy"]["api_key_is_spend_permission"])
        self.assertNotIn("configured-but-secret", json.dumps(snapshot))

    def test_prepare_writes_durable_blocked_queue_without_provider_calls(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            queue = prepare_execution_queue(project, actor="test", mode="real")

            self.assertTrue((project / QUEUE_RELATIVE_PATH).is_file())
            self.assertEqual(queue["truth"]["provider_calls"], 0)
            self.assertFalse(queue["truth"]["paid_operations_executed"])
            self.assertFalse(queue["truth"]["publication_allowed"])
            run = queue["runs"][0]
            self.assertEqual(run["status"], "blocked")
            self.assertEqual(run["jobs"][0]["job_type"], "video_generation")
            self.assertEqual(run["jobs"][0]["status"], "blocked")
            self.assertTrue(run["jobs"][0]["requires_cost_authorization"])
            self.assertEqual(run["jobs"][1]["job_type"], "video_review")
            self.assertEqual(run["jobs"][1]["status"], "waiting_dependency")
            auto_edit = next(job for job in run["jobs"] if job["job_type"] == "auto_edit")
            self.assertIn(run["jobs"][1]["job_id"], auto_edit["dependencies"])
            self.assertNotIn(run["jobs"][0]["job_id"], auto_edit["dependencies"])
            self.assertEqual(run["jobs"][-1]["job_type"], "final_human_review")
            self.assertNotIn("publication", [job["job_type"] for job in run["jobs"]])

    def test_real_provider_start_requires_explicit_generic_cost_authorization(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            queue = prepare_execution_queue(project, actor="test")
            run = queue["runs"][0]
            video_job = run["jobs"][0]
            queue = transition_job(
                project,
                run_id=run["run_id"],
                job_id=video_job["job_id"],
                target_status="ready",
                actor="test",
            )
            with self.assertRaisesRegex(PermissionError, "真实供应商调用已锁定"):
                transition_job(
                    project,
                    run_id=run["run_id"],
                    job_id=video_job["job_id"],
                    target_status="running",
                    actor="test",
                )
            saved = queue["runs"][0]["jobs"][0]
            self.assertEqual(saved["status"], "ready")

    def test_generic_provider_authorization_matches_operation_provider_limits_and_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            (project / "05_runtime" / "provider_cost_authorization.json").write_text(
                json.dumps({
                    "version": "zaomeng.provider_cost_authorization.v1",
                    "authorization_id": "auth_test",
                    "status": "approved",
                    "approved_by": "human",
                    "approved_at": "2026-07-26T00:00:00Z",
                    "valid_until": "2026-07-27T00:00:00Z",
                    "grants": [{
                        "operation": "video_generation",
                        "provider_id": "seedance_2_0",
                        "max_jobs": 2,
                        "max_attempts": 2,
                    }],
                }),
                encoding="utf-8",
            )
            status = paid_provider_authorization_status(
                project,
                operation="video_generation",
                provider_id="seedance_2_0",
                authorization_id="auth_test",
                requested_jobs=2,
                requested_attempts=2,
                environ={"ZAOMENGCANG_ENABLE_PAID_PROVIDER_EXECUTION": "1"},
                now=datetime(2026, 7, 26, 12, tzinfo=timezone.utc),
            )
            self.assertTrue(status["allowed"])
            wrong = paid_provider_authorization_status(
                project,
                operation="audio_generation",
                provider_id="audio_provider",
                authorization_id="auth_test",
                environ={"ZAOMENGCANG_ENABLE_PAID_PROVIDER_EXECUTION": "1"},
                now=datetime(2026, 7, 26, 12, tzinfo=timezone.utc),
            )
            self.assertFalse(wrong["allowed"])

    def test_provider_adapter_submit_poll_download_records_real_job_and_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            (project / "05_runtime" / "provider_cost_authorization.json").write_text(
                json.dumps({
                    "version": "zaomeng.provider_cost_authorization.v1",
                    "authorization_id": "auth_adapter_test",
                    "status": "approved",
                    "approved_by": "human",
                    "approved_at": "2026-07-26T00:00:00Z",
                    "valid_until": "2099-01-01T00:00:00Z",
                    "grants": [{
                        "operation": "video_generation",
                        "provider_id": "seedance_2_0",
                        "max_jobs": 1,
                        "max_attempts": 1,
                    }],
                }),
                encoding="utf-8",
            )
            queue = prepare_execution_queue(project, actor="test")
            run = queue["runs"][0]
            video_job = run["jobs"][0]
            transition_job(
                project,
                run_id=run["run_id"],
                job_id=video_job["job_id"],
                target_status="ready",
                actor="test",
            )
            adapter = SuccessfulFakeVideoAdapter()
            with patch.dict(os.environ, {"ZAOMENGCANG_ENABLE_PAID_PROVIDER_EXECUTION": "1"}):
                submitted = submit_provider_job(
                    project,
                    run_id=run["run_id"],
                    job_id=video_job["job_id"],
                    adapter=adapter,
                    authorization_id="auth_adapter_test",
                    actor="test",
                )
                self.assertEqual(submitted["runs"][0]["jobs"][0]["status"], "polling")
                completed = poll_provider_job(
                    project,
                    run_id=run["run_id"],
                    job_id=video_job["job_id"],
                    adapter=adapter,
                    actor="test",
                )
            saved = completed["runs"][0]["jobs"][0]
            self.assertEqual(saved["status"], "succeeded")
            self.assertEqual(saved["provider_job_id"], "provider_job_test")
            self.assertEqual(len(saved["result_sha256"]), 64)
            self.assertTrue((project / saved["result_path"]).is_file())

    def test_provider_operation_requires_real_reference_identity_and_path(self) -> None:
        with self.assertRaisesRegex(ValueError, "asset_id"):
            validate_provider_operation({
                "operation_id": "op",
                "provider_id": "seedance",
                "action": "generate",
                "media_type": "video",
                "references": [{"path": "image.png"}],
            })

    def test_snapshot_separates_render_evidence_from_human_approval(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            snapshot = public_execution_snapshot(project)

            self.assertFalse(snapshot["publication_allowed"])
            self.assertFalse(snapshot["ready_for_unattended_real_run"])
            self.assertEqual(snapshot["final_evidence"]["human_review"], "pending")
            self.assertIn("Seedance 真实适配器尚未解锁", snapshot["blockers"])

    def test_zero_cost_simulation_produces_reviewable_mp4_without_provider_calls(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            report = run_zero_cost_simulation(Path(temp), cases=("commercial",))

            self.assertEqual(report["provider_calls"], 0)
            self.assertFalse(report["real_provider_generation"])
            self.assertFalse(report["publication_allowed"])
            self.assertEqual(report["final_human_review"], "pending")
            output = Path(report["cases"][0]["output_path"])
            self.assertTrue(output.is_file())
            self.assertEqual(len(report["cases"][0]["output_sha256"]), 64)

    def test_local_auto_edit_renders_versioned_candidate_then_stops_for_human_review(self) -> None:
        from scripts.auto_edit_bridge_mvp import simulate_case

        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            simulate_case("commercial", project / "fixture")
            case_dir = project / "fixture" / "commercial"
            shutil.copy2(case_dir / "edit_plan.json", project / "05_runtime" / "edit_plan.json")
            shutil.copy2(case_dir / "auto_edit_job.json", project / "05_runtime" / "auto_edit_job.json")
            video_path = (case_dir / "media" / "source_01.mp4").relative_to(project).as_posix()
            audio_path = (case_dir / "media" / "primary.wav").relative_to(project).as_posix()
            (project / "04_videos" / "video_manifest.json").write_text(
                json.dumps({
                    "version": "2.0",
                    "project_name": "Demo",
                    "items": [{
                        "unit_id": "unit_001",
                        "status": "accepted",
                        "output_path": video_path,
                    }],
                }),
                encoding="utf-8",
            )
            (project / "03_audio" / "audio_manifest.json").write_text(
                json.dumps({
                    "version": "2.0",
                    "project_name": "Demo",
                    "reference_index_path": "01_assets/reference-index.md",
                    "items": [{
                        "audio_id": "audio-001",
                        "layer": "voiceover",
                        "status": "accepted",
                        "output_path": audio_path,
                    }],
                }),
                encoding="utf-8",
            )
            queue = prepare_execution_queue(project, actor="test", mode="simulation")
            run = queue["runs"][0]
            edit_job = next(job for job in run["jobs"] if job["job_type"] == "auto_edit")
            completed = run_local_auto_edit(
                project,
                run_id=run["run_id"],
                job_id=edit_job["job_id"],
                actor="test",
            )
            saved_run = completed["runs"][0]
            saved_edit = next(job for job in saved_run["jobs"] if job["job_type"] == "auto_edit")
            saved_qc = next(job for job in saved_run["jobs"] if job["job_type"] == "technical_qc")
            saved_human = next(job for job in saved_run["jobs"] if job["job_type"] == "final_human_review")
            report = json.loads((project / "05_runtime" / "auto_edit_render_report.json").read_text())

            self.assertEqual(saved_edit["status"], "succeeded")
            self.assertEqual(saved_qc["status"], "succeeded")
            self.assertEqual(saved_human["status"], "waiting_human")
            self.assertEqual(saved_run["status"], "waiting_human")
            self.assertEqual(report["classification"], "zero-cost structural simulation render")
            self.assertFalse(report["publication_allowed"])
            self.assertTrue((project / report["output_path"]).is_file())


if __name__ == "__main__":
    unittest.main()
