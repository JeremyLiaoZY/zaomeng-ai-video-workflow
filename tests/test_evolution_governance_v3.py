from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_runtime.evolution_governance import (
    apply_change_set,
    governance_snapshot,
    record_decision,
    record_test_evidence,
    register_candidate,
    rollback_version,
    score_candidate,
)
from scripts.evolution_change_manager import main as change_manager_main


class EvolutionGovernanceV3Tests(unittest.TestCase):
    def candidate(self, candidate_id: str = "EVC-test") -> dict:
        return {
            "candidate_id": candidate_id,
            "title": "Test governed change",
            "domain": "system_evolution",
            "hypothesis": "A bounded change can improve the workflow.",
            "proposed_home": "skill",
            "target_files": [".agents/skills/sample/SKILL.md"],
            "source_refs": [{"kind": "official", "source_id": "SRC-test"}],
            "sample_refs": [{"kind": "fixture", "path": "tests/sample.json"}],
            "alternatives": [{"id": "A"}, {"id": "B"}],
            "tests": [
                {"layer": "structural", "status": "planned"},
                {"layer": "semantic", "status": "planned"},
                {"layer": "real_project", "status": "planned"},
            ],
            "score_dimensions": {
                "frequency": 3,
                "impact": 5,
                "reuse": 4,
                "authority": 4,
                "real_samples": 3,
                "confidence": 4,
                "risk": 4,
            },
        }

    def record_ready_evidence(self, root: Path, candidate_id: str = "EVC-test") -> None:
        for layer in ("structural", "semantic", "real_project"):
            record_test_evidence(
                root,
                candidate_id,
                layer,
                "passed",
                evidence=f"{layer} evidence passed.",
                command=f"test {layer}",
            )

    def test_score_prioritizes_but_never_approves(self) -> None:
        result = score_candidate(self.candidate()["score_dimensions"])
        self.assertGreaterEqual(result["total"], 50)
        self.assertEqual(result["approval_effect"], "none")
        self.assertEqual(result["risk_gate"], "strict")
        self.assertEqual(set(result["parts"]), {"frequency", "impact", "reuse"})

    def test_candidate_requires_alternatives_and_three_test_layers(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bad = self.candidate()
            bad["alternatives"] = [{"id": "only"}]
            with self.assertRaisesRegex(ValueError, "two alternatives"):
                register_candidate(root, bad)
            bad = self.candidate()
            bad["tests"] = [{"layer": "structural"}]
            with self.assertRaisesRegex(ValueError, "structural, semantic, and real_project"):
                register_candidate(root, bad)

    def test_decision_is_append_only_and_does_not_apply_rules(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            register_candidate(root, self.candidate())
            with self.assertRaisesRegex(ValueError, "not ready for approval"):
                record_decision(
                    root,
                    "EVC-test",
                    "approved",
                    actor="user",
                    note="Premature approval must be blocked.",
                )
            self.record_ready_evidence(root)
            decision = record_decision(
                root,
                "EVC-test",
                "approved",
                actor="user",
                note="Explicit approval for the bounded change.",
            )
            self.assertFalse(decision["applies_rules"])
            snapshot = governance_snapshot(root)
            self.assertEqual(snapshot["summary"]["approved_count"], 1)
            self.assertEqual(snapshot["summary"]["current_approval_count"], 1)
            self.assertTrue(snapshot["candidates"][0]["approval_binding"]["approval_is_current"])
            self.assertEqual(snapshot["versions"], [])

    def test_latest_test_evidence_overlays_planned_layer_without_granting_approval(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            register_candidate(root, self.candidate())
            evidence = record_test_evidence(
                root,
                "EVC-test",
                "structural",
                "passed",
                evidence="Six governance tests passed.",
                command="python3 -m unittest tests.test_evolution_governance_v3",
            )
            self.assertFalse(evidence["grants_approval"])
            snapshot = governance_snapshot(root)
            candidate = snapshot["candidates"][0]
            structural = next(item for item in candidate["tests"] if item["layer"] == "structural")
            self.assertEqual(structural["status"], "passed")
            self.assertEqual(snapshot["summary"]["approved_count"], 0)

    def test_cli_test_command_does_not_override_evidence_subcommand(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            register_candidate(root, self.candidate())
            argv = [
                "evolution_change_manager.py",
                "--repo-root",
                str(root),
                "evidence",
                "EVC-test",
                "semantic",
                "passed",
                "--evidence",
                "Semantic fixture passed.",
                "--test-command",
                "python3 -m unittest semantic",
            ]
            with patch("sys.argv", argv):
                self.assertEqual(change_manager_main(), 0)
            snapshot = governance_snapshot(root)
            semantic = next(item for item in snapshot["candidates"][0]["tests"] if item["layer"] == "semantic")
            self.assertEqual(semantic["status"], "passed")

    def test_apply_and_rollback_use_hashes_and_backups(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / ".agents" / "skills" / "sample" / "SKILL.md"
            target.parent.mkdir(parents=True)
            target.write_text("before\n", encoding="utf-8")
            register_candidate(root, self.candidate())
            self.record_ready_evidence(root)
            record_decision(
                root,
                "EVC-test",
                "approved",
                actor="user",
                note="Apply this exact tested candidate.",
            )
            approval_bundle = governance_snapshot(root)["candidates"][0]["approval_binding"]["evidence_bundle_sha256"]
            change_id = "EVCS-test"
            candidate_path = root / "evolution" / "change_sets" / change_id / "candidate" / ".agents" / "skills" / "sample" / "SKILL.md"
            candidate_path.parent.mkdir(parents=True)
            candidate_path.write_text("after\n", encoding="utf-8")
            digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
            manifest = {
                "schema_version": "1.0",
                "change_set_id": change_id,
                "candidate_id": "EVC-test",
                "approval_evidence_bundle_sha256": approval_bundle,
                "operations": [
                    {
                        "kind": "replace_file",
                        "target_path": ".agents/skills/sample/SKILL.md",
                        "candidate_path": f"evolution/change_sets/{change_id}/candidate/.agents/skills/sample/SKILL.md",
                        "before_sha256": digest(target),
                        "after_sha256": digest(candidate_path),
                    }
                ],
                "test_evidence": [
                    {"layer": "structural", "status": "passed", "evidence": "unit"},
                    {"layer": "semantic", "status": "passed", "evidence": "fixture"},
                    {"layer": "real_project", "status": "passed", "evidence": "read-only pilot"},
                ],
            }
            manifest_path = root / "change-set.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            version = apply_change_set(root, manifest_path)
            self.assertEqual(target.read_text(encoding="utf-8"), "after\n")
            self.assertTrue(version["rollback_available"])
            rollback = rollback_version(
                root,
                version["version_id"],
                actor="user",
                note="Revert the tested version.",
            )
            self.assertEqual(target.read_text(encoding="utf-8"), "before\n")
            self.assertEqual(rollback["status"], "rolled_back")

    def test_rollback_refuses_current_file_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "docs" / "sample.md"
            target.parent.mkdir(parents=True)
            target.write_text("before\n", encoding="utf-8")
            register_candidate(root, self.candidate())
            self.record_ready_evidence(root)
            record_decision(root, "EVC-test", "approved", actor="user", note="Approved.")
            approval_bundle = governance_snapshot(root)["candidates"][0]["approval_binding"]["evidence_bundle_sha256"]
            change_id = "EVCS-drift"
            candidate_path = root / "evolution" / "change_sets" / change_id / "candidate" / "docs" / "sample.md"
            candidate_path.parent.mkdir(parents=True)
            candidate_path.write_text("after\n", encoding="utf-8")
            digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
            manifest = {
                "schema_version": "1.0",
                "change_set_id": change_id,
                "candidate_id": "EVC-test",
                "approval_evidence_bundle_sha256": approval_bundle,
                "operations": [{
                    "kind": "replace_file",
                    "target_path": "docs/sample.md",
                    "candidate_path": f"evolution/change_sets/{change_id}/candidate/docs/sample.md",
                    "before_sha256": digest(target),
                    "after_sha256": digest(candidate_path),
                }],
                "test_evidence": [
                    {"layer": "structural", "status": "passed", "evidence": "unit"},
                    {"layer": "semantic", "status": "passed", "evidence": "fixture"},
                    {"layer": "real_project", "status": "not_applicable", "evidence": "documentation-only"},
                ],
            }
            manifest_path = root / "change-set.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            version = apply_change_set(root, manifest_path)
            target.write_text("user changed this after apply\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "drift blocks rollback"):
                rollback_version(root, version["version_id"], actor="user", note="Try rollback.")

    def test_new_evidence_makes_previous_approval_stale(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            register_candidate(root, self.candidate())
            self.record_ready_evidence(root)
            record_decision(root, "EVC-test", "approved", actor="user", note="Approved current evidence.")
            record_test_evidence(
                root,
                "EVC-test",
                "semantic",
                "passed",
                evidence="A newer semantic run supersedes the approved bundle.",
            )
            snapshot = governance_snapshot(root)
            candidate = snapshot["candidates"][0]
            self.assertFalse(candidate["approval_binding"]["approval_is_current"])
            self.assertTrue(candidate["approval_binding"]["legacy_or_stale_approval"])
            self.assertIn("重新批准", candidate["next_blocker"])


if __name__ == "__main__":
    unittest.main()
