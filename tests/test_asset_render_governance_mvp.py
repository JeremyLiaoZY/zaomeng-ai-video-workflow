import json
import tempfile
import unittest
from pathlib import Path

from scripts.manage_asset_render_mvp import AssetRenderError, register_asset, review_asset


class AssetRenderGovernanceTests(unittest.TestCase):
    def make_project(self, root: Path, human: str = "approved") -> Path:
        project = root / "project"
        (project / "01_assets").mkdir(parents=True)
        (project / "05_runtime").mkdir()
        (project / "01_assets" / "prompt.txt").write_text("real prompt", encoding="utf-8")
        (project / "01_assets" / "asset.png").write_bytes(b"image")
        manifest = {
            "review_gates": {"asset_packet": {"ai_review": "approved", "human_review": human}}
        }
        (project / "05_runtime" / "project_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (project / "05_runtime" / "run_log.md").write_text("", encoding="utf-8")
        render = {
            "version": "2.0",
            "status": "planned",
            "waves": [{"wave_id": "w0", "items": [{
                "asset_id": "asset-001", "asset_type": "character", "prompt_source": "01_assets/prompt.txt",
                "references": [], "output_path": "01_assets/asset.png", "status": "planned",
                "generation_run_id": None, "reviewed_by": "", "reason_if_blocked": ""
            }]}],
        }
        (project / "01_assets" / "render_manifest.json").write_text(json.dumps(render), encoding="utf-8")
        run = {
            "run_id": "run-001", "project_id": "p", "clip_id": "asset:asset-001", "attempt_index": 1,
            "created_at": "now", "surface": "imagegen", "prompt_version": "v1", "input_mode": "text_to_image",
            "reference_tags": [], "change_kind": "baseline", "changed_variable": "initial", "attempt_budget": 1,
            "good_enough_criteria": "identity", "result_status": "generated", "review_route": "pending",
            "is_synthetic_fixture": False, "output_path": "01_assets/asset.png"
        }
        (project / "05_runtime" / "generation_runs.jsonl").write_text(json.dumps(run) + "\n", encoding="utf-8")
        return project

    def test_registration_requires_human_asset_gate(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp), human="pending")
            with self.assertRaisesRegex(AssetRenderError, "human approval"):
                register_asset(project, "asset-001", "run-001")

    def test_real_asset_registers_for_review_then_approves(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            result = register_asset(project, "asset-001", "run-001")
            self.assertEqual(result["status"], "needs_review")
            result = review_asset(project, "asset-001", "approve", "owner", "identity and layout pass")
            self.assertEqual(result["status"], "approved")
            self.assertEqual(result["manifest_status"], "complete")

    def test_rejection_requires_note(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            register_asset(project, "asset-001", "run-001")
            with self.assertRaisesRegex(AssetRenderError, "rejection note"):
                review_asset(project, "asset-001", "reject", "owner", "")

    def test_output_path_must_remain_inside_project(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = self.make_project(Path(temp))
            render_path = project / "01_assets" / "render_manifest.json"
            render = json.loads(render_path.read_text())
            render["waves"][0]["items"][0]["output_path"] = "../../escape.png"
            render_path.write_text(json.dumps(render), encoding="utf-8")
            with self.assertRaisesRegex(AssetRenderError, "escapes project"):
                register_asset(project, "asset-001", "run-001")


if __name__ == "__main__":
    unittest.main()
