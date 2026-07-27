from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent_runtime.provider_execution import load_queue, transition_job, validate_provider_operation
from agent_runtime.provider_worker import (
    build_zero_cost_pipeline_fixture,
    run_until_stable,
    run_zero_cost_pipeline_acceptance,
    tick_execution_queue,
)
from agent_runtime.simulation_provider import LocalSimulationProviderAdapter


class LocalSimulationProviderTests(unittest.TestCase):
    def make_project(self, root: Path) -> Path:
        project = root / "project"
        (project / "05_runtime").mkdir(parents=True)
        return project

    def test_adapter_state_survives_reinstantiation_and_downloads_real_media(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            operation = validate_provider_operation({
                "operation_id": "video_restart",
                "provider_id": "local_simulation",
                "action": "generate",
                "media_type": "video",
                "references": [],
                "attempt": 1,
                "target_output_path": "04_videos/restart.mp4",
                "parameters": {
                    "duration_ms": 700,
                    "width": 160,
                    "height": 240,
                    "fps": 12,
                },
            })
            first = LocalSimulationProviderAdapter(project)
            submitted = first.submit(operation)
            provider_job_id = submitted["provider_job_id"]
            replay = LocalSimulationProviderAdapter(project).submit(operation)
            self.assertEqual(replay["provider_job_id"], provider_job_id)
            self.assertTrue(replay["idempotent_replay"])

            restarted = LocalSimulationProviderAdapter(project)
            self.assertEqual(restarted.query_job(provider_job_id)["status"], "pending")
            self.assertEqual(restarted.query_job(provider_job_id)["status"], "succeeded")
            output = project / "04_videos" / "restart.mp4"
            downloaded = restarted.download_result(provider_job_id, output)

            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)
            self.assertEqual(len(downloaded["sha256"]), 64)
            state = json.loads(
                (project / "05_runtime" / "local_simulation_provider_jobs.json").read_text()
            )
            self.assertEqual(state["jobs"][provider_job_id]["result_path"], "04_videos/restart.mp4")

    def test_cancel_is_persistent(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            adapter = LocalSimulationProviderAdapter(project)
            operation = validate_provider_operation({
                "operation_id": "audio_cancel",
                "provider_id": "local_simulation",
                "action": "generate",
                "media_type": "audio",
                "references": [],
                "attempt": 1,
                "target_output_path": "03_audio/cancel.wav",
                "parameters": {"duration_ms": 500},
            })
            provider_job_id = adapter.submit(operation)["provider_job_id"]
            adapter.cancel(provider_job_id)
            restarted = LocalSimulationProviderAdapter(project)
            result = restarted.query_job(provider_job_id)
            self.assertEqual(result["status"], "failed")
            self.assertIn("cancelled", result["error"])


class ZeroCostProviderWorkerTests(unittest.TestCase):
    def test_restart_continues_polling_from_persistent_queue_and_adapter_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "restart_fixture"
            queue = build_zero_cost_pipeline_fixture(project)
            run_id = queue["active_run_id"]
            first_adapter = LocalSimulationProviderAdapter(project)
            first_tick = tick_execution_queue(
                project,
                adapters={first_adapter.provider_id: first_adapter},
                actor="test",
                run_id=run_id,
            )
            self.assertEqual(first_tick["action"], "submitted")

            restarted_adapter = LocalSimulationProviderAdapter(project)
            report = run_until_stable(
                project,
                adapters={restarted_adapter.provider_id: restarted_adapter},
                actor="test_after_restart",
                run_id=run_id,
            )
            self.assertEqual(report["final_human_review"], "waiting_human")
            self.assertEqual(report["provider_calls"], 0)
            self.assertFalse(report["paid_operations_executed"])

    def test_orphaned_running_submission_is_recovered_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "orphan_fixture"
            queue = build_zero_cost_pipeline_fixture(project)
            run = queue["runs"][0]
            generation = next(
                item for item in run["jobs"] if item["job_type"] == "video_generation"
            )
            transition_job(
                project,
                run_id=run["run_id"],
                job_id=generation["job_id"],
                target_status="running",
                actor="crashed_worker",
            )
            adapter = LocalSimulationProviderAdapter(project)
            recovered = tick_execution_queue(
                project,
                adapters={adapter.provider_id: adapter},
                actor="restarted_worker",
                run_id=run["run_id"],
            )
            self.assertEqual(recovered["action"], "submission_recovered")
            saved = load_queue(project)
            saved_run = saved["runs"][0]
            saved_generation = next(
                item for item in saved_run["jobs"] if item["job_id"] == generation["job_id"]
            )
            self.assertEqual(saved_generation["status"], "polling")
            self.assertTrue(saved_generation["provider_job_id"].startswith("simjob_"))

    def test_recovery_counts_adapter_job_created_before_queue_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "checkpoint_fixture"
            queue = build_zero_cost_pipeline_fixture(project)
            run = queue["runs"][0]
            generation = next(
                item for item in run["jobs"] if item["job_type"] == "video_generation"
            )
            transition_job(
                project,
                run_id=run["run_id"],
                job_id=generation["job_id"],
                target_status="running",
                actor="crashed_worker",
            )
            adapter = LocalSimulationProviderAdapter(project)
            operation = dict(generation["operation"])
            operation["attempt"] = 1
            adapter.submit(operation)

            recovered = tick_execution_queue(
                project,
                adapters={adapter.provider_id: adapter},
                actor="restarted_worker",
                run_id=run["run_id"],
            )
            saved = load_queue(project)
            self.assertEqual(recovered["action"], "submission_recovered")
            self.assertEqual(saved["runs"][0]["simulation_adapter_calls"], 1)
            self.assertEqual(saved["truth"]["simulation_adapter_calls"], 1)

    def test_fail_once_retries_then_reaches_versioned_final_video(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "fail_once_fixture"
            report = run_zero_cost_pipeline_acceptance(project, scenario="fail_once")

            self.assertEqual(report["run_status"], "waiting_human")
            self.assertEqual(report["final_human_review"], "waiting_human")
            self.assertIn("retry_scheduled", [item["action"] for item in report["actions"]])
            self.assertEqual(report["provider_calls"], 0)
            self.assertGreater(report["simulation_adapter_calls"], 0)
            self.assertFalse(report["paid_operations_executed"])
            self.assertFalse(report["publication_allowed"])
            self.assertTrue((project / report["output_path"]).is_file())
            self.assertEqual(len(report["output_sha256"]), 64)

    def test_timeout_is_bounded_and_does_not_render_or_publish(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "timeout_fixture"
            report = run_zero_cost_pipeline_acceptance(project, scenario="timeout")

            self.assertEqual(report["run_status"], "failed")
            self.assertIn("poll_timeout", [item["action"] for item in report["actions"]])
            self.assertEqual(report["output_path"], "")
            self.assertEqual(report["provider_calls"], 0)
            self.assertFalse(report["paid_operations_executed"])
            self.assertFalse(report["publication_allowed"])
            self.assertLess(report["tick_count"], 200)

    def test_missing_edit_plan_becomes_durable_failure_instead_of_worker_crash(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "missing_plan_fixture"
            queue = build_zero_cost_pipeline_fixture(project)
            (project / "05_runtime" / "edit_plan.json").unlink()
            adapter = LocalSimulationProviderAdapter(project)
            report = run_until_stable(
                project,
                adapters={adapter.provider_id: adapter},
                actor="test",
                run_id=queue["active_run_id"],
            )

            self.assertEqual(report["run_status"], "failed")
            self.assertIn("local_auto_edit_failed", [item["action"] for item in report["actions"]])
            self.assertEqual(report["provider_calls"], 0)
            self.assertFalse(report["publication_allowed"])


if __name__ == "__main__":
    unittest.main()
