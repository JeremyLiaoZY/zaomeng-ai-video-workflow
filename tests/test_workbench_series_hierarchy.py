#!/usr/bin/env python3
from __future__ import annotations

import unittest
import json
import tempfile
from pathlib import Path

from workflow_mvp.server import REPO_ROOT, discover_projects, project_snapshot, project_stage_documents


class WorkbenchSeriesHierarchyTests(unittest.TestCase):
    @unittest.skipUnless(
        (REPO_ROOT / "work" / "aigc_delivery_thief_bio_anomaly").is_dir()
        and (REPO_ROOT / "work" / "aigc_delivery_thief_bio_anomaly_ep02").is_dir(),
        "private real-project fixtures are intentionally absent from the public release",
    )
    def test_series_discovery_groups_episodes_without_merging_project_state(self) -> None:
        listed = {item["project_key"]: item for item in discover_projects()}
        episode_1 = listed["aigc_delivery_thief_bio_anomaly"]
        episode_2 = listed["aigc_delivery_thief_bio_anomaly_ep02"]

        self.assertEqual(episode_1["series_id"], episode_2["series_id"])
        self.assertEqual(episode_1["series_name"], "外卖员异常物")
        self.assertEqual(episode_2["series_name"], "外卖员异常物")
        self.assertEqual(episode_1["episode_number"], 1)
        self.assertEqual(episode_2["episode_number"], 2)
        self.assertEqual(episode_1["episode_label"], "第1集")
        self.assertEqual(episode_2["episode_label"], "第2集")
        self.assertNotEqual(episode_1["project_id"], episode_2["project_id"])
        self.assertNotEqual(episode_1["active_project_key"], episode_2["active_project_key"])

        snapshot_1 = project_snapshot("aigc_delivery_thief_bio_anomaly")
        snapshot_2 = project_snapshot("aigc_delivery_thief_bio_anomaly_ep02")
        self.assertEqual(snapshot_1["hierarchy"]["series_id"], snapshot_2["hierarchy"]["series_id"])
        self.assertEqual(snapshot_1["hierarchy"]["episode_id"], "EP01")
        self.assertEqual(snapshot_2["hierarchy"]["episode_id"], "EP02")

        self.assertEqual(snapshot_2["script"]["path"], "00_script/episode_02_literary_script_r3.md")
        self.assertIn("《签收人》文学剧本 R3", snapshot_2["script"]["content"])
        self.assertEqual(snapshot_2["storyboard"]["path"], "02_shots/episode_02_storyboard_shot_table_r2.md")
        self.assertEqual(len(snapshot_2["storyboard"]["shot_plan"]), 17)
        self.assertEqual(snapshot_2["generation_unit"]["shot_plan_source"], "storyboard")
        self.assertEqual(len(snapshot_2["video_manifest"]["items"]), 10)
        self.assertTrue(all(item["prompt_content"] for item in snapshot_2["video_manifest"]["items"]))
        self.assertEqual(snapshot_2["video_manifest"]["items"][-1]["shot_ids"], ["15", "16", "17"])
        self.assertEqual(sum(not asset.get("read_only") for asset in snapshot_2["assets"]), 15)
        self.assertEqual(sum(bool(asset.get("read_only")) for asset in snapshot_2["assets"]), 14)
        self.assertTrue(all(
            len(item.get("reference_asset_keys", [])) == len(item.get("image_refs", []))
            for item in snapshot_2["video_manifest"]["items"]
        ))

    def test_all_workbench_modules_share_the_series_episode_tree(self) -> None:
        page = (REPO_ROOT / "workflow_mvp" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function loadSeries(seriesId)", page)
        self.assertIn('option.textContent = seriesName', page)
        self.assertNotIn('document.createElement("optgroup")', page)
        self.assertIn("function wrapTreeWithProjectHierarchy(body)", page)
        self.assertIn('data-project-key=', page)
        self.assertIn("wrapTreeWithProjectHierarchy(body);", page)
        self.assertIn("一级系列", page)
        self.assertIn("二级·当前", page)
        self.assertIn("function normalizeSelectedShot()", page)
        self.assertIn("data-video-unit-select", page)
        self.assertIn("grouped.forEach((items, mode)", page)
        self.assertIn("当前分集没有可供检查器读取的生成镜头", page)
        self.assertIn('if (storyboardDerived) return shot[key] || "";', page)

    def test_story_hierarchy_exposes_total_outline_and_current_episode_separately(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp).resolve()
            script_dir = project / "00_script"
            runtime_dir = project / "05_runtime"
            script_dir.mkdir()
            runtime_dir.mkdir()
            files = {
                "series_bible.md": "# 系列圣经\n",
                "master_series_outline.md": "# 系列总大纲\n",
                "episode_map.md": "# 分集地图\n",
                "episode_outline.md": "# 当前集大纲\n",
                "script.md": "# 当前集文学剧本\n",
            }
            for name, content in files.items():
                (script_dir / name).write_text(content, encoding="utf-8")
            hierarchy = {
                "current_episode_id": "EP01",
                "series": {
                    "series_bible_path": "00_script/series_bible.md",
                    "master_outline_path": "00_script/master_series_outline.md",
                    "episode_map_path": "00_script/episode_map.md",
                    "review": {"ai_review": "passed", "human_review": "approved"},
                },
                "episodes": [
                    {
                        "episode_id": "EP01",
                        "outline_path": "00_script/episode_outline.md",
                        "literary_script_path": "00_script/script.md",
                        "outline_review": {"ai_review": "pending", "human_review": "pending"},
                        "literary_script_review": {"ai_review": "pending", "human_review": "pending"},
                    }
                ],
            }
            (runtime_dir / "story_hierarchy.json").write_text(
                json.dumps(hierarchy, ensure_ascii=False),
                encoding="utf-8",
            )
            documents = project_stage_documents(
                project,
                {"manifests": {"story_hierarchy": "05_runtime/story_hierarchy.json"}},
            )
            self.assertEqual(
                [item["id"] for item in documents],
                ["series_bible", "master_outline", "episode_map", "episode_outline", "literary_script"],
            )
            self.assertEqual(documents[1]["review"]["human_review"], "approved")
            self.assertEqual(documents[3]["review"]["human_review"], "pending")


if __name__ == "__main__":
    unittest.main()
