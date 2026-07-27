from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent_runtime.evidence_spine import derived_project_id
from agent_runtime.evidence_spine_m3 import build_advisory_join_report, record_fingerprint


class EvidenceSpineM3Tests(unittest.TestCase):
    def make_fixture(self, work_root: Path) -> tuple[Path, Path, Path, Path]:
        project = work_root / "synthetic_m3"
        runtime = project / "05_runtime"
        runtime.mkdir(parents=True)
        (runtime / "project_manifest.json").write_text(
            json.dumps({"project_id": "project_001", "project_name": "synthetic_m3"}), encoding="utf-8"
        )
        (project / ".synthetic_fixture.json").write_text(json.dumps({"synthetic": True}), encoding="utf-8")
        project_id = derived_project_id(project, work_root)
        run = {"run_id": "run_1", "project_id": project_id, "trace_id": "trc_1", "output_path": "output.mp4"}
        runs = project / "runs.jsonl"
        runs.write_text(json.dumps(run) + "\n", encoding="utf-8")
        take = {"take_id": "take_1", "generation_run_id": "run_1", "project_id": project_id, "trace_id": "trc_1", "source_run_fingerprint": record_fingerprint(run)}
        takes = project / "takes.json"
        takes.write_text(json.dumps(take), encoding="utf-8")
        review = {"review_id": "review_1", "take_id": "take_1", "project_id": project_id, "trace_id": "trc_1", "source_take_fingerprint": record_fingerprint(take)}
        reviews = project / "reviews.json"
        reviews.write_text(json.dumps(review), encoding="utf-8")
        return project, runs, takes, reviews

    def test_current_synthetic_join_is_advisory_and_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_root = Path(temp_dir) / "work"
            work_root.mkdir()
            project, runs, takes, reviews = self.make_fixture(work_root)
            before = {path: path.read_bytes() for path in (runs, takes, reviews)}
            report = build_advisory_join_report(project, work_root, runs_path=runs, takes_path=takes, reviews_path=reviews)
            self.assertTrue(report["advisory_only"])
            self.assertFalse(report["promotion_permitted"])
            self.assertEqual(report["blocker_count"], 0)
            self.assertEqual(report["stale_count"], 0)
            self.assertEqual(report["joins"][0]["status"], "CURRENT")
            self.assertEqual(before, {path: path.read_bytes() for path in (runs, takes, reviews)})

    def test_stale_take_is_reported_without_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_root = Path(temp_dir) / "work"
            work_root.mkdir()
            project, runs, takes, reviews = self.make_fixture(work_root)
            take = json.loads(takes.read_text(encoding="utf-8"))
            take["source_run_fingerprint"] = "outdated"
            takes.write_text(json.dumps(take), encoding="utf-8")
            report = build_advisory_join_report(project, work_root, runs_path=runs, takes_path=takes, reviews_path=reviews)
            self.assertEqual(report["blocker_count"], 0)
            self.assertGreaterEqual(report["stale_count"], 1)
            self.assertFalse(report["promotion_permitted"])

    def test_cross_project_take_is_a_blocker(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_root = Path(temp_dir) / "work"
            work_root.mkdir()
            project, runs, takes, reviews = self.make_fixture(work_root)
            take = json.loads(takes.read_text(encoding="utf-8"))
            take["project_id"] = "project_other"
            takes.write_text(json.dumps(take), encoding="utf-8")
            report = build_advisory_join_report(project, work_root, runs_path=runs, takes_path=takes, reviews_path=reviews)
            self.assertGreaterEqual(report["blocker_count"], 1)
            self.assertIn("TAKE_PROJECT_MISMATCH", {issue["code"] for issue in report["issues"]})

    def test_non_synthetic_project_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_root = Path(temp_dir) / "work"
            work_root.mkdir()
            project, runs, takes, reviews = self.make_fixture(work_root)
            (project / ".synthetic_fixture.json").unlink()
            with self.assertRaisesRegex(ValueError, "synthetic fixtures only"):
                build_advisory_join_report(project, work_root, runs_path=runs, takes_path=takes, reviews_path=reviews)
