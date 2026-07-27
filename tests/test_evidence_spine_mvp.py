#!/usr/bin/env python3
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent_runtime.evidence_spine import (
    append_trace_event,
    create_checkpoint,
    initialize_project_context,
    inventory_projects,
    record_project_decision,
    resolve_project_dir,
    validate_checkpoint,
    validate_sidecar,
)


class EvidenceSpineTests(unittest.TestCase):
    def make_project(self, work_root: Path, name: str, project_id: str = "project_001") -> Path:
        project = work_root / name
        runtime = project / "05_runtime"
        script = project / "00_script"
        runtime.mkdir(parents=True)
        script.mkdir()
        (runtime / "project_manifest.json").write_text(
            json.dumps({"project_id": project_id, "project_name": name}, ensure_ascii=False), encoding="utf-8"
        )
        (script / "project_decisions.json").write_text(
            json.dumps({"version": "1.0", "decisions": [{
                "decision_id": "d1", "status": "selected", "selected_option_id": "a",
            }]}, ensure_ascii=False), encoding="utf-8"
        )
        return project

    def test_inventory_is_read_only_and_flags_legacy_identity_collision(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_root = Path(temp_dir) / "work"
            work_root.mkdir()
            first = self.make_project(work_root, "first")
            second = self.make_project(work_root, "second")
            inventory = inventory_projects(work_root)
            self.assertEqual(inventory["project_count"], 2)
            self.assertEqual(inventory["legacy_project_count"], 2)
            self.assertEqual(inventory["duplicate_manifest_project_ids"], {"project_001": ["first", "second"]})
            self.assertFalse((first / "05_runtime" / "evidence_spine").exists())
            self.assertFalse((second / "05_runtime" / "evidence_spine").exists())

    def test_sidecars_assign_distinct_identity_and_trace_each_project(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_root = Path(temp_dir) / "work"
            work_root.mkdir()
            first = self.make_project(work_root, "first")
            second = self.make_project(work_root, "second")
            first_context = initialize_project_context(first, work_root, "test")
            second_context = initialize_project_context(second, work_root, "test")
            self.assertNotEqual(first_context["project_id"], second_context["project_id"])
            event = append_trace_event(
                first, work_root, event_type="draft_compiled", actor="test",
                subject_type="packet", subject_id="story_packet",
            )
            self.assertEqual(event["project_id"], first_context["project_id"])
            self.assertEqual(validate_sidecar(first, work_root), [])
            self.assertEqual(validate_sidecar(second, work_root), [])

    def test_checkpoint_rejects_project_escape_and_records_file_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_root = Path(temp_dir) / "work"
            work_root.mkdir()
            project = self.make_project(work_root, "project")
            protected = project / "00_script" / "story.md"
            protected.write_text("story", encoding="utf-8")
            initialize_project_context(project, work_root, "test")
            checkpoint = create_checkpoint(
                project, work_root, label="before_review", protected_paths=["00_script/story.md"], actor="test"
            )
            self.assertEqual(checkpoint["protected_files"][0]["path"], "00_script/story.md")
            self.assertEqual(validate_checkpoint(project, work_root, checkpoint["checkpoint_id"]), [])
            protected.write_text("changed story", encoding="utf-8")
            self.assertEqual(
                validate_checkpoint(project, work_root, checkpoint["checkpoint_id"]),
                ["checkpoint hash mismatch: 00_script/story.md"],
            )
            with self.assertRaisesRegex(ValueError, "escapes"):
                create_checkpoint(project, work_root, label="bad", protected_paths=["../../outside"], actor="test")

    def test_decision_record_is_append_only_and_does_not_change_source(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_root = Path(temp_dir) / "work"
            work_root.mkdir()
            project = self.make_project(work_root, "project")
            decisions_path = project / "00_script" / "project_decisions.json"
            before = decisions_path.read_bytes()
            initialize_project_context(project, work_root, "test")
            record = record_project_decision(project, work_root, decision_id="d1", actor="test")
            self.assertEqual(record["selected_option_id"], "a")
            self.assertEqual(before, decisions_path.read_bytes())
            self.assertTrue((project / "05_runtime" / "evidence_spine" / "decision_records.jsonl").is_file())

    def test_project_resolution_rejects_outside_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_root = Path(temp_dir) / "work"
            work_root.mkdir()
            outside = Path(temp_dir) / "outside"
            outside.mkdir()
            with self.assertRaisesRegex(ValueError, "inside the configured work root"):
                resolve_project_dir(outside, work_root)


if __name__ == "__main__":
    unittest.main()
