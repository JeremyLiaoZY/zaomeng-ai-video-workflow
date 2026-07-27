from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from review_gate_state import gate_blockers, normalize_gate  # noqa: E402
from record_semantic_ai_review import validate_record  # noqa: E402


class ReviewGateTruthV2Tests(unittest.TestCase):
    def test_validation_pass_does_not_count_as_semantic_review(self) -> None:
        gate = {
            "validation_pass": "passed",
            "semantic_ai_review": "pending",
            "ai_review": "approved",
            "human_review": "pending",
        }
        state = normalize_gate(gate)
        self.assertEqual(state["validation_pass"], "passed")
        self.assertEqual(state["semantic_ai_review"], "pending")
        self.assertFalse(state["fully_approved"])
        self.assertIn("video_delivery_packet.semantic_ai_review not passed", gate_blockers(gate, "video_delivery_packet"))

    def test_explicit_three_layer_gate_can_unlock(self) -> None:
        state = normalize_gate(
            {
                "validation_pass": "passed",
                "semantic_ai_review": "passed",
                "human_review": "approved",
            }
        )
        self.assertTrue(state["fully_approved"])
        self.assertEqual(state["semantic_source"], "semantic_ai_review")

    def test_legacy_ai_approval_remains_readable_but_is_marked_legacy(self) -> None:
        state = normalize_gate({"ai_review": "approved", "human_review": "approved"})
        self.assertTrue(state["fully_approved"])
        self.assertTrue(state["legacy_compatibility"])
        self.assertEqual(state["semantic_source"], "legacy_ai_review")

    def test_packet_producer_cannot_self_declare_independent_review(self) -> None:
        record = {
            "review_kind": "semantic_ai_review",
            "packet_type": "story_packet",
            "reviewer_role": "independent_reviewer",
            "reviewer": "same-agent",
            "producer": "same-agent",
            "verdict": "passed",
            "summary": "self approval attempt",
        }
        with self.assertRaisesRegex(ValueError, "producer cannot"):
            validate_record(record, "story_packet")

    def test_semantic_review_registration_requires_evidence_and_precedes_human(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            runtime = project / "05_runtime"
            runtime.mkdir(parents=True)
            manifest_path = runtime / "project_manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "status": "ready_for_semantic_ai_review",
                        "review_gates": {
                            "story_packet": {
                                "validation_pass": "passed",
                                "semantic_ai_review": "pending",
                                "ai_review": "pending",
                                "human_review": "pending",
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            evidence = runtime / "story_semantic_review.json"
            evidence.write_text(
                json.dumps(
                    {
                        "review_kind": "semantic_ai_review",
                        "packet_type": "story_packet",
                        "reviewer_role": "independent_reviewer",
                        "reviewer": "film-reviewer:test",
                        "producer": "packet-producer:test",
                        "verdict": "passed",
                        "summary": "叙事结构、语义连贯性与生产边界通过独立审核。",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "record_semantic_ai_review.py"),
                    str(project),
                    "story_packet",
                    "--record",
                    str(evidence),
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            gate = manifest["review_gates"]["story_packet"]
            self.assertEqual(gate["validation_pass"], "passed")
            self.assertEqual(gate["semantic_ai_review"], "passed")
            self.assertEqual(gate["human_review"], "pending")
            self.assertEqual(manifest["current_stage"], "semantic_review:story_packet:pass")
            self.assertIn("sha256", gate["semantic_review_evidence"])


if __name__ == "__main__":
    unittest.main()
