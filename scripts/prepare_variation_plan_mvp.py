#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


DEFAULT_SELECTION_CRITERIA = [
    "完成导演意图和当前镜头叙事功能",
    "人物、产品、道具与空间身份稳定",
    "动作、表演、声音和连续性成立",
    "能够接上前镜并给后镜留下接口",
    "修复成本不高于重新生成成本",
]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def candidate_count(clip: dict) -> int:
    text = f"{clip.get('narrative_job', '')} {clip.get('felt_intent', '')}"
    if any(word in text for word in ("钩子", "开场", "奇观")):
        return 4
    if any(word in text for word in ("打斗", "追逐", "碰撞", "转场", "复杂动作")):
        return 4
    if any(word in text for word in ("产品", "机制", "卖点", "收尾")):
        return 3
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare a controlled variation and take-selection plan; does not generate media.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--attempt-budget", type=int, default=5)
    args = parser.parse_args()
    if args.attempt_budget < 1:
        raise SystemExit("--attempt-budget must be at least 1")
    project_dir = args.project_dir.resolve()
    runtime = project_dir / "05_runtime"
    manifest = read_json(runtime / "project_manifest.json")
    sequence = read_json(runtime / "sequence_project_state.json")
    path = runtime / "variation_plan.json"
    existing = read_json(path) if path.exists() else {"version": "1.0", "project_id": manifest.get("project_id", ""), "items": []}
    existing_by_clip = {item.get("clip_id"): item for item in existing.get("items", []) if isinstance(item, dict)}
    items = []
    for clip in sequence.get("clips", []):
        clip_id = clip.get("clip_id", "")
        if not clip_id:
            continue
        if clip_id in existing_by_clip and existing_by_clip[clip_id].get("status") not in {"planned", "blocked"}:
            items.append(existing_by_clip[clip_id])
            continue
        count = candidate_count(clip)
        variants = [{"variation_id": f"{clip_id}-v01", "change_kind": "baseline", "changed_variable": "initial generation"}]
        variants.extend(
            {"variation_id": f"{clip_id}-v{index:02d}", "change_kind": "seed_only", "changed_variable": "seed"}
            for index in range(2, count + 1)
        )
        items.append(
            {
                "clip_id": clip_id,
                "candidate_count": count,
                "attempt_budget": args.attempt_budget,
                "freeze": ["镜头骨架", "人物身份", "关键道具与产品结构", "空间轴线", "核心台词"],
                "allowed_to_vary": ["seed", "细微表演幅度", "不改变叙事功能的节奏微差"],
                "variants": variants,
                "selection_criteria": DEFAULT_SELECTION_CRITERIA,
                "status": "planned",
            }
        )
    plan = {"version": "1.0", "project_id": manifest.get("project_id", ""), "items": items}
    write_json(path, plan)
    manifest.setdefault("manifests", {})["variation_plan"] = "05_runtime/variation_plan.json"
    write_json(runtime / "project_manifest.json", manifest)
    print(json.dumps({"ok": True, "variation_plan": str(path), "clip_count": len(items)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
