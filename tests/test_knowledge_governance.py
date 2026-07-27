from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from scripts.knowledge_governance_check import REQUIRED_DOMAINS, validate


ROOT = Path(__file__).resolve().parents[1]


class KnowledgeGovernanceTests(unittest.TestCase):
    def test_current_registry_and_commerce_knowledge_are_bounded(self) -> None:
        self.assertEqual(validate(ROOT, today=date(2026, 7, 26)), [])
        knowledge = json.loads(
            (ROOT / "knowledge_dynamic" / "short_video_commerce_knowledge.json").read_text(encoding="utf-8")
        )
        self.assertEqual({item["domain"] for item in knowledge["domains"]}, REQUIRED_DOMAINS)
        product = next(item for item in knowledge["domains"] if item["domain"] == "product_truth")
        self.assertIn("当次商品页面", product["real_use_gate"])

    def test_rejects_stale_source_and_unknown_reference(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "docs").mkdir()
            (root / "knowledge_dynamic").mkdir()
            registry = json.loads((ROOT / "docs" / "knowledge_source_registry.json").read_text(encoding="utf-8"))
            registry["sources"][0]["verified_at"] = "2020-01-01"
            knowledge = json.loads(
                (ROOT / "knowledge_dynamic" / "short_video_commerce_knowledge.json").read_text(encoding="utf-8")
            )
            knowledge["domains"][0]["source_refs"] = ["SRC-UNKNOWN"]
            (root / "docs" / "knowledge_source_registry.json").write_text(
                json.dumps(registry, ensure_ascii=False),
                encoding="utf-8",
            )
            (root / "knowledge_dynamic" / "short_video_commerce_knowledge.json").write_text(
                json.dumps(knowledge, ensure_ascii=False),
                encoding="utf-8",
            )
            errors = validate(root, today=date(2026, 7, 26))
            self.assertIn("source_stale:SRC-DOUYIN-CONTENT-PUBLISH", errors)
            self.assertIn("unknown_source_ref:account_positioning:SRC-UNKNOWN", errors)


if __name__ == "__main__":
    unittest.main()
