from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "evolution_runner_mvp.py"
SPEC = importlib.util.spec_from_file_location("evolution_runner_mvp", SCRIPT)
assert SPEC and SPEC.loader
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class EvolutionV2Tests(unittest.TestCase):
    def test_ignores_oversized_legacy_prompt_and_imported_dump(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "signals.jsonl"
            records = [
                {"type": "correction", "prompt": "不是这样" + "x" * 1200},
                {
                    "type": "correction",
                    "excerpt": "## Referenced ChatGPT conversation:\n不是这样",
                },
            ]
            path.write_text(
                "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records),
                encoding="utf-8",
            )
            _all, active, ignored = runner.load_signals(path)
            self.assertEqual(active, [])
            self.assertEqual(
                [item["reason"] for item in ignored],
                ["legacy_oversized_prompt", "imported_conversation_dump"],
            )

    def test_routes_seedance_format_correction_to_motion_prompt_owner(self) -> None:
        signal = {
            "type": "correction",
            "excerpt": "不是这样，Seedance 2.0 正式提示词要保留镜头1，精准主体放在开头。",
            "fingerprint": "seedance-format",
        }
        proposals, deferred = runner.build_proposals([signal])
        self.assertEqual(deferred, [])
        self.assertEqual(proposals[0]["category"], "seedance_output")
        self.assertEqual(proposals[0]["target_file"], ".agents/skills/motion-prompt/SKILL.md")
        self.assertTrue(proposals[0]["human_approval_required"])

    def test_paraphrased_known_need_clusters_without_merging_unrelated_need(self) -> None:
        signals = [
            {
                "type": "correction",
                "excerpt": "不是这样，Seedance 正式提示词的输出格式要保留镜头1。",
                "fingerprint": "format-a",
            },
            {
                "type": "correction",
                "excerpt": "视频生成指令又没按格式写，镜头1不能漏。",
                "fingerprint": "format-b",
            },
            {
                "type": "correction",
                "excerpt": "参考素材引用不对，不能虚构@图片1。",
                "fingerprint": "reference-a",
            },
        ]
        proposals, deferred = runner.build_proposals(signals)
        self.assertEqual(deferred, [])
        self.assertEqual(len(proposals), 2)
        format_proposal = next(item for item in proposals if item["distinct_signal_count"] == 2)
        self.assertEqual(format_proposal["signal_count"], 2)
        self.assertEqual(set(format_proposal["signal_fingerprints"]), {"format-a", "format-b"})

    def test_feature_request_accepts_bounded_request_field(self) -> None:
        cleaned, reason = runner.inspect_signal(
            {
                "type": "feature_request",
                "request": "工作台应该聚合高频需求，再进入人工审批。",
            }
        )
        self.assertEqual(reason, "")
        self.assertIsNotNone(cleaned)
        self.assertEqual(cleaned["excerpt"], "工作台应该聚合高频需求，再进入人工审批。")

    def test_low_confidence_signal_is_deferred_not_forced_to_owner(self) -> None:
        signal = {
            "type": "feature_request",
            "excerpt": "以后也许可以考虑一种完全不同的做法。",
            "fingerprint": "vague",
        }
        proposals, deferred = runner.build_proposals([signal])
        self.assertEqual(proposals, [])
        self.assertEqual(deferred[0]["reason"], "no_valid_target_owner")

    def test_append_only_resolution_suppresses_superseded_signal(self) -> None:
        signal = {
            "type": "correction",
            "excerpt": "不是这样，使用旧格式。",
            "fingerprint": "old-format",
        }
        resolutions = {
            "old-format": {
                "resolution_id": "EVR-old",
                "fingerprint": "old-format",
                "status": "superseded",
            }
        }
        active, ignored, count = runner.apply_resolutions([signal], [], resolutions)
        self.assertEqual(active, [])
        self.assertEqual(count, 1)
        self.assertEqual(ignored[0]["reason"], "resolved:superseded")

    def test_commit_inserts_pending_before_approved_and_recognizes_existing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "proposals.md"
            path.write_text(
                "# Evolution Proposals\n\n## Pending\n\n"
                "**Proposal EV-existing**\n- status: pending\n\n"
                "## Approved\n\n**Proposal EV-approved**\n- status: approved_and_applied\n",
                encoding="utf-8",
            )
            proposal = {
                "proposal_id": "EV-new",
                "status": "pending",
                "signal_fingerprint": "new",
                "signal_count": 1,
                "signal_type": "correction",
                "category": "performance",
                "target_confidence": "medium",
                "signal_summary": "人物不真实",
                "why": "test",
                "target_file": ".agents/skills/performance/SKILL.md",
                "suggested_rule": "test",
                "guardrail": "test",
                "human_approval_required": True,
            }
            appended, known = runner.append_proposals(path, [proposal])
            text = path.read_text(encoding="utf-8")
            self.assertEqual(appended, ["EV-new"])
            self.assertIn("EV-existing", known)
            self.assertLess(text.index("**Proposal EV-new**"), text.index("## Approved"))

    def test_hooks_use_bash_and_capture_a_bounded_match_window(self) -> None:
        config = (ROOT / ".codex" / "config.toml").read_text(encoding="utf-8")
        commands = [
            line.split("=", 1)[1].strip().strip('"')
            for line in config.splitlines()
            if line.startswith("command = ")
        ]
        self.assertTrue(any(command.startswith("bash ") and "detect-feedback-signal.sh" in command for command in commands))
        self.assertNotIn("/Users/", config)
        detector = (ROOT / ".codex" / "hooks" / "detect-feedback-signal.sh").read_text(encoding="utf-8")
        self.assertIn("match.start() - 350", detector)
        self.assertIn("[REFERENCED_CONTEXT_REMOVED]", detector)
        self.assertIn("[REDACTED_LOCAL_PATH]", detector)


if __name__ == "__main__":
    unittest.main()
