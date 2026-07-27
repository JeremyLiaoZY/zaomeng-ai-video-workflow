#!/usr/bin/env python3
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.real_project_acceptance_check import evaluate


class RealProjectAcceptanceTests(unittest.TestCase):
    def make_project(self, root: Path) -> Path:
        project = root / "project"
        runtime = project / "05_runtime"
        runtime.mkdir(parents=True)
        (project / "06_delivery").mkdir()
        gates = {name: {"ai_review": "approved", "human_review": "approved"} for name in ("story_packet", "asset_packet", "shot_keyframe_packet", "video_delivery_packet")}
        (runtime / "project_manifest.json").write_text(json.dumps({"project_name": "验收项目", "project_id": "project-001", "is_synthetic_fixture": False, "delivery": {"scope": "finished_media", "status": "done"}, "review_gates": gates}, ensure_ascii=False), encoding="utf-8")
        (runtime / "sequence_project_state.json").write_text(json.dumps({"clips": [{"clip_id": "clip_001"}]}, ensure_ascii=False), encoding="utf-8")
        return project

    def test_fixture_cannot_pass_real_acceptance(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            fixture = {"run_id": "fixture-001", "project_id": "project-001", "clip_id": "clip_001", "attempt_index": 1, "created_at": "now", "surface": "seedance", "prompt_version": "v1", "input_mode": "i2v", "reference_tags": [], "change_kind": "baseline", "changed_variable": "initial", "attempt_budget": 1, "good_enough_criteria": "x", "result_status": "not_run_fixture", "review_route": "pending", "is_synthetic_fixture": True, "evidence": "fixture", "output_path": None}
            (project / "05_runtime" / "generation_runs.jsonl").write_text(json.dumps(fixture) + "\n", encoding="utf-8")
            report = evaluate(project)
            self.assertFalse(report["ok"])
            self.assertIn("accepted_real_media_missing_for:clip_001", report["issues"])

    def test_accepted_real_media_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            media = project / "04_videos" / "clip_001.mp4"
            media.parent.mkdir()
            media.write_bytes(b"test video evidence")
            asset = project / "01_assets" / "char-001.png"
            asset.parent.mkdir()
            asset.write_bytes(b"image evidence")
            audio_dir = project / "03_audio"
            audio_dir.mkdir()
            record = {"run_id": "real-001", "project_id": "project-001", "clip_id": "clip_001", "attempt_index": 1, "created_at": "now", "surface": "seedance", "prompt_version": "v1", "input_mode": "i2v", "reference_tags": [], "take_id": "take-001", "change_kind": "baseline", "changed_variable": "initial", "attempt_budget": 1, "good_enough_criteria": "x", "result_status": "accepted", "review_route": "KEEP", "is_synthetic_fixture": False, "evidence": "Seedance 网页任务记录与下载文件已人工复核", "output_path": "04_videos/clip_001.mp4"}
            (project / "05_runtime" / "generation_runs.jsonl").write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
            (project / "01_assets" / "render_manifest.json").write_text(json.dumps({"items": [{"asset_id": "char-001", "status": "approved", "output_path": "01_assets/char-001.png"}]}), encoding="utf-8")
            (audio_dir / "audio_manifest.json").write_text(json.dumps({"items": [{"audio_id": "audio-001", "status": "pending"}]}), encoding="utf-8")
            (project / "04_videos" / "video_manifest.json").write_text(json.dumps({"items": [{"unit_id": "P001", "status": "accepted", "output_path": "04_videos/clip_001.mp4", "generation_run_id": "real-001", "accepted_take_id": "take-001"}]}), encoding="utf-8")
            report = evaluate(project)
            self.assertTrue(report["ok"], report)


if __name__ == "__main__":
    unittest.main()
