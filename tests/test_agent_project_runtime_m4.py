from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent_runtime.agent_project_runtime_m4 import (
    claim_work_item,
    create_work_item,
    handoff_work_item,
    record_independent_review,
    summarize_project_runtime,
)


class AgentProjectRuntimeM4Tests(unittest.TestCase):
    def make_project(self, root: Path, name: str) -> Path:
        project = root / name
        runtime = project / "05_runtime"
        runtime.mkdir(parents=True)
        (runtime / "project_manifest.json").write_text(
            json.dumps({"project_id": "project_001", "project_name": name}), encoding="utf-8"
        )
        (project / ".synthetic_fixture.json").write_text(json.dumps({"synthetic": True}), encoding="utf-8")
        return project

    def test_agents_can_handoff_then_receive_independent_advisory_review(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "work"
            root.mkdir()
            project = self.make_project(root, "fixture")
            item = create_work_item(
                project, root, objective="compile a synthetic story packet", risk_class="T1",
                producer_agent="codex", input_versions=["brief:v1"], stop_condition="missing project scope",
            )
            claim_work_item(project, root, work_item=item, agent="codex")
            handoff = handoff_work_item(
                project, root, work_item=item, producer_agent="codex", outcome="completed", output_versions=["packet:v1"],
            )
            review = record_independent_review(
                project, root, handoff=handoff, reviewer_agent="claude_code", verdict="advisory_pass", observations=["synthetic fixture only"],
            )
            summary = summarize_project_runtime(project, root)
            self.assertFalse(review["promotion_permitted"])
            self.assertEqual(summary["work_item_count"], 1)
            self.assertEqual(summary["independent_review_count"], 1)
            self.assertEqual(summary["project_mismatch_count"], 0)

    def test_policy_refuses_t2_and_external_effects(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "work"
            root.mkdir()
            project = self.make_project(root, "fixture")
            with self.assertRaisesRegex(ValueError, "outside the M4 policy ceiling"):
                create_work_item(
                    project, root, objective="generate video", risk_class="T2", producer_agent="codex",
                    input_versions=[], stop_condition="cost unknown",
                )
            with self.assertRaisesRegex(ValueError, "outside the M4 policy ceiling"):
                create_work_item(
                    project, root, objective="export", risk_class="T1", producer_agent="codex",
                    input_versions=[], stop_condition="external publish", external_effect=True,
                )

    def test_producer_cannot_self_review(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "work"
            root.mkdir()
            project = self.make_project(root, "fixture")
            item = create_work_item(
                project, root, objective="lint packet", risk_class="T0", producer_agent="codex",
                input_versions=["packet:v1"], stop_condition="invalid packet",
            )
            handoff = handoff_work_item(
                project, root, work_item=item, producer_agent="codex", outcome="completed", output_versions=["lint:v1"],
            )
            with self.assertRaisesRegex(ValueError, "cannot be the sole reviewer"):
                record_independent_review(
                    project, root, handoff=handoff, reviewer_agent="codex", verdict="advisory_pass", observations=[],
                )

    def test_cross_project_work_item_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "work"
            root.mkdir()
            first = self.make_project(root, "first")
            second = self.make_project(root, "second")
            item = create_work_item(
                first, root, objective="classify input", risk_class="T0", producer_agent="codex",
                input_versions=[], stop_condition="ambiguous input",
            )
            with self.assertRaisesRegex(ValueError, "does not match"):
                claim_work_item(second, root, work_item=item, agent="codex")
