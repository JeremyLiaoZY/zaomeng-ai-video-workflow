#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_MANIFEST = REPO_ROOT / "templates" / "runtime" / "project_manifest.template.json"
TEMPLATE_REVIEW_REQUEST = REPO_ROOT / "templates" / "runtime" / "review_request.template.md"
TEMPLATE_REVIEW_VERDICT = REPO_ROOT / "templates" / "runtime" / "review_verdict.template.json"
TEMPLATE_HUMAN_REVIEW = REPO_ROOT / "templates" / "runtime" / "human_review_record.template.md"
TEMPLATE_DELIVERY_CHECKLIST = REPO_ROOT / "templates" / "runtime" / "delivery_checklist.template.md"
TEMPLATE_RENDER_MANIFEST = REPO_ROOT / "templates" / "runtime" / "render_manifest.template.json"
TEMPLATE_AUDIO_MANIFEST = REPO_ROOT / "templates" / "runtime" / "audio_manifest.template.json"
TEMPLATE_VOICE_BIBLE = REPO_ROOT / "templates" / "runtime" / "voice_bible.template.json"
TEMPLATE_ABILITY_REGISTRY = REPO_ROOT / "templates" / "runtime" / "ability_registry.template.json"
TEMPLATE_EPISODE_LOADOUT = REPO_ROOT / "templates" / "runtime" / "episode_loadout.template.json"
TEMPLATE_SCENE_ABILITY_BUDGET = REPO_ROOT / "templates" / "runtime" / "scene_ability_budget.template.json"
TEMPLATE_REFERENCE_ANALYSIS_REGISTRY = REPO_ROOT / "templates" / "runtime" / "reference_analysis_registry.template.json"
TEMPLATE_COMPLIANCE_PROFILE = REPO_ROOT / "templates" / "runtime" / "compliance_profile.template.json"
TEMPLATE_VIDEO_MANIFEST = REPO_ROOT / "templates" / "runtime" / "video_manifest.template.json"
TEMPLATE_SEQUENCE_STATE = REPO_ROOT / "templates" / "runtime" / "sequence_project_state.template.json"
TEMPLATE_CLIP_CONTRACT = REPO_ROOT / "templates" / "runtime" / "clip_contract.template.json"
TEMPLATE_PROMPT_SPEC = REPO_ROOT / "templates" / "runtime" / "prompt_spec.template.json"
TEMPLATE_TAKE_REVIEW = REPO_ROOT / "templates" / "runtime" / "take_review.template.json"
TEMPLATE_REFERENCE_INDEX = REPO_ROOT / "templates" / "asset_library" / "reference_index.template.md"

PREPARE_SEQUENCE = REPO_ROOT / "scripts" / "prepare_sequence_state_mvp.py"
PREPARE_SHOT_STAGE = REPO_ROOT / "scripts" / "prepare_shot_stage_mvp.py"
PREPARE_VIDEO_STAGE = REPO_ROOT / "scripts" / "prepare_video_stage_mvp.py"
BACKFILL_REVIEW_HISTORY = REPO_ROOT / "scripts" / "backfill_review_history_mvp.py"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, cwd=str(REPO_ROOT), check=True, stdout=subprocess.DEVNULL, stderr=sys.stderr)


def is_legacy_manifest(data: dict) -> bool:
    return "review_gates" not in data and "script_path" in data and "shots" in data


def needs_runtime_hydration(project_dir: Path) -> bool:
    required = [
        project_dir / "05_runtime" / "sequence_project_state.json",
        project_dir / "05_runtime" / "clip_contract.json",
        project_dir / "05_runtime" / "prompt_spec.json",
        project_dir / "05_runtime" / "take_review.json",
        project_dir / "01_assets" / "reference-index.md",
    ]
    return any(not path.exists() for path in required)


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def copy_if_missing(src: Path, dst: Path) -> None:
    ensure_parent(dst)
    if not dst.exists():
        shutil.copy2(src, dst)


def map_items(items: list[dict], prefix: str, asset_dir: str) -> list[dict]:
    mapped = []
    for idx, item in enumerate(items, start=1):
        anchor_id = f"{prefix}-{idx:03d}"
        legacy_id = item.get("id", "")
        source_file = ""
        if legacy_id:
            candidate = f"{legacy_id}.md"
            source_file = f"01_assets/{asset_dir}/{candidate}"
        mapped.append(
            {
                "anchor_id": anchor_id,
                "legacy_id": legacy_id,
                "name": item.get("display_name") or item.get("name") or legacy_id or anchor_id,
                "source_file": source_file,
                "notes": item.get("notes", ""),
            }
        )
    return mapped


def build_reference_index(asset_manifest: dict) -> str:
    characters = map_items(asset_manifest.get("characters", []), "char", "characters")
    scenes = map_items(asset_manifest.get("locations", []), "scene", "locations")
    props = map_items(asset_manifest.get("props", []), "prop", "props")
    palettes = map_items(asset_manifest.get("color_palettes", []), "palette", "palettes")

    lines = [
        "# reference-index（由 legacy 项目包自动迁移生成）",
        "",
        "> 说明：这是一份迁移期索引，用于让当前 workflow shell 接入旧项目包。",
        "> 原始资产卡与旧 ID 仍然保留，后续如需补更强的一致性，可再升级到完整新版资产层。",
        "",
        "## 全片视觉风格基准",
        "",
        "### 调色板",
        f"- 主色：{palettes[0]['name'] if palettes else ''}",
        "- 辅色：",
        "- 点缀色：",
        "- 禁用色：",
        "",
        "### 画风",
        "- 类型：",
        "- 质感：",
        "- 时代 / 世界观：",
        "",
        "### 光逻辑",
        "- 主光方向：",
        "- 对比关系：",
        "- 色温倾向：",
        "- 空气感：",
        "",
        "### 一段可直接进提示词的文字",
        "-",
        "",
        "## 角色",
        "",
    ]
    for item in characters:
        lines.extend(
            [
                f"### {item['anchor_id']} · {item['name']}",
                f"- 短串：{item['name']}",
                f"- 密版：来自 legacy 资产卡 `{item['legacy_id']}`",
                f"- 白底标准资产板：{item['source_file']}",
                "- 脸部资产：",
                "- 妆造资产：",
                "- 动作资产：",
                "- 状态变体：",
                "- 色板引用：",
                f"- 参考图位置：{item['source_file']}",
                "- 状态：复用",
                "- 出现集：ep01",
                "",
            ]
        )

    lines.extend(["## 场景", ""])
    for item in scenes:
        lines.extend(
            [
                f"### {item['anchor_id']} · {item['name']}",
                f"- 短串：{item['name']}",
                f"- 密版：来自 legacy 资产卡 `{item['legacy_id']}`",
                f"- 主场景全景图：{item['source_file']}",
                f"- 场景九宫格资产板：{item['source_file']}",
                "- 状态变体：",
                "- 角度变体：",
                f"- 锚定资产：{item['source_file']}",
                "- 场内可被拿走 / 移走 / 打翻 / 打开的物件：",
                "- 关键机位：",
                "- 色板引用：",
                f"- 参考图位置：{item['source_file']}",
                "- 状态：复用",
                "- 出现集：ep01",
                "",
            ]
        )

    lines.extend(["## 道具", ""])
    for item in props:
        lines.extend(
            [
                f"### {item['anchor_id']} · {item['name']}",
                f"- 短串：{item['name']}",
                f"- 密版：来自 legacy 资产卡 `{item['legacy_id']}`",
                f"- 道具资产板：{item['source_file']}",
                "- 状态变体：",
                "- 持物 / 接触关系：",
                "- 色板引用：",
                f"- 参考图位置：{item['source_file']}",
                "- 状态：复用",
                "- 出现集：ep01",
                "",
            ]
        )

    lines.extend(["## 组合关键帧", "", "> legacy 项目包暂无独立组合关键帧层；后续可按镜头需求补。", "", "## 音频", "", "## 技能", "", "## 色板", ""])
    for item in palettes:
        lines.extend(
            [
                f"### {item['anchor_id']} · {item['name']}",
                "- 类型：全片",
                "- 主色：",
                "- 辅色：",
                "- 点缀色：",
                "- 中性色：",
                "- 禁用色：",
                "- 材质映射：",
                "- 光照映射：",
                f"- 文件位置：{item['source_file']}",
                "",
            ]
        )

    lines.extend(
        [
            "## 下游取用约定",
            "",
            "- 这份 reference-index 只负责给当前 workflow shell 一个可读取的编号表。",
            "- 旧项目中的原始角色 / 场景 / 道具卡仍然保留在各自 legacy 文件里。",
            "- 如果后续要补状态资产层、组合关键帧层、真实生图资产，再在此索引继续增强。",
            "",
        ]
    )
    return "\n".join(lines)


def build_prompt_stub(title: str, items: list[dict], kind: str) -> str:
    lines = [f"# {title}", ""]
    if not items:
        lines.extend([f"## {kind}_001", "", "- asset_id:", "- purpose:", "", "```text", "沿用 legacy 项目包已有资产，后续按需要补正式提示词。", "```", ""])
        return "\n".join(lines)
    for item in items:
        lines.extend(
            [
                f"## {item['anchor_id']}",
                "",
                f"- asset_id: @{item['anchor_id']}",
                "- purpose: legacy asset uplift",
                "",
                "```text",
                f"沿用已有 legacy 资产卡 {item['source_file']} 的设定，后续需要正式出图时再细化为当前工作流的标准提示词。",
                "```",
                "",
            ]
        )
    return "\n".join(lines)


def migrate_task(task_path: Path, project_name: str) -> None:
    if not task_path.exists():
        return
    data = read_json(task_path)
    data.setdefault("workflow_mode", "manual_render")
    data.setdefault("entry_stage", "script_breakdown")
    data.setdefault("sequence_state_mode", "auto")
    data.setdefault("creative_context", {})
    outputs = data.setdefault("outputs", {})
    outputs.setdefault("project_manifest_path", "05_runtime/project_manifest.json")
    outputs.setdefault("sequence_project_state_path", "05_runtime/sequence_project_state.json")
    outputs.setdefault("current_clip_contract_path", "05_runtime/clip_contract.json")
    outputs.setdefault("current_prompt_spec_path", "05_runtime/prompt_spec.json")
    outputs.setdefault("current_take_review_path", "05_runtime/take_review.json")
    outputs.setdefault("shot_list_path", "04_exports/shot_list.csv")
    outputs.setdefault("full_prompt_pack_path", "04_exports/full_prompt_pack.md")
    constraints = data.setdefault("constraints", {})
    constraints.setdefault("aspect_ratio", "9:16")
    constraints.setdefault("language", "zh-CN")
    constraints.setdefault("preserve_continuity_between_shots", True)
    data["project_name"] = project_name
    write_json(task_path, data)


def main() -> None:
    parser = argparse.ArgumentParser(description="Upgrade a legacy project package to the current runtime shell.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    legacy_manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    if not legacy_manifest_path.exists():
        raise SystemExit(f"Missing legacy manifest: {legacy_manifest_path}")

    legacy_manifest = read_json(legacy_manifest_path)
    legacy_mode = is_legacy_manifest(legacy_manifest)
    if not legacy_mode and not needs_runtime_hydration(project_dir):
        print(json.dumps({"ok": True, "message": "manifest already looks current; runtime shell already hydrated"}, ensure_ascii=False, indent=2))
        return

    backup_path = project_dir / "05_runtime" / "project_manifest.legacy.json"
    if legacy_mode and not backup_path.exists():
        shutil.copy2(legacy_manifest_path, backup_path)

    template_manifest = read_json(TEMPLATE_MANIFEST)
    source_manifest = read_json(backup_path) if backup_path.exists() and not legacy_mode else legacy_manifest
    project_name = source_manifest.get("project_name", project_dir.name)
    shots = source_manifest.get("shots", []) or legacy_manifest.get("episodes", [{}])[0].get("shots", [])
    shot_entries = shots or [
        {"shot_id": p.name, "shot_dir": f"02_shots/{p.name}", "status": "ready"}
        for p in sorted((project_dir / "02_shots").glob("shot_*"))
        if p.is_dir()
    ]

    current_stage = "video_delivery_packet_ready" if (project_dir / "04_exports" / "full_prompt_pack.md").exists() else "shot_keyframe_packet_ready"
    template_manifest.update(
        {
            "project_name": project_name,
            "status": "planning",
            "current_stage": current_stage,
            "source_script_path": source_manifest.get("script_path", source_manifest.get("source_script_path", "00_script/script.md")),
            "reference_index_path": "01_assets/reference-index.md",
        }
    )
    template_manifest["pipeline"].update(
        {
            "workflow_mode": "manual_render",
            "entry_stage": "script_breakdown",
            "resolved_entry_stage": "script_breakdown",
            "script_source_mode": "provided_script",
            "sequence_state_mode": "auto",
            "sequence_state_enabled": len(shot_entries) > 1,
        }
    )
    template_manifest["targets"]["models"] = source_manifest.get("target_models", template_manifest["targets"]["models"])
    template_manifest["episodes"] = [
        {
            "episode_id": "ep01",
            "script_path": source_manifest.get("script_path", source_manifest.get("source_script_path", "00_script/script.md")),
            "shots": shot_entries,
        }
    ]
    template_manifest["blocking_issues"] = source_manifest.get("blockers", source_manifest.get("blocking_issues", []))
    write_json(legacy_manifest_path, template_manifest)

    # Ensure current runtime shell files exist.
    (project_dir / "03_audio").mkdir(parents=True, exist_ok=True)
    (project_dir / "04_videos").mkdir(parents=True, exist_ok=True)
    (project_dir / "06_delivery").mkdir(parents=True, exist_ok=True)

    copy_if_missing(TEMPLATE_REVIEW_REQUEST, project_dir / "05_runtime" / "review_request.md")
    copy_if_missing(TEMPLATE_REVIEW_VERDICT, project_dir / "05_runtime" / "review_verdict.json")
    copy_if_missing(TEMPLATE_HUMAN_REVIEW, project_dir / "05_runtime" / "human_review.md")
    copy_if_missing(TEMPLATE_DELIVERY_CHECKLIST, project_dir / "06_delivery" / "delivery_checklist.md")
    copy_if_missing(TEMPLATE_RENDER_MANIFEST, project_dir / "01_assets" / "render_manifest.json")
    copy_if_missing(TEMPLATE_AUDIO_MANIFEST, project_dir / "03_audio" / "audio_manifest.json")
    copy_if_missing(TEMPLATE_VOICE_BIBLE, project_dir / "03_audio" / "voice_bible.json")
    copy_if_missing(TEMPLATE_ABILITY_REGISTRY, project_dir / "01_assets" / "skills" / "ability_registry.json")
    copy_if_missing(TEMPLATE_EPISODE_LOADOUT, project_dir / "01_assets" / "skills" / "episode_loadout.json")
    copy_if_missing(TEMPLATE_SCENE_ABILITY_BUDGET, project_dir / "01_assets" / "skills" / "scene_ability_budget.json")
    copy_if_missing(TEMPLATE_REFERENCE_ANALYSIS_REGISTRY, project_dir / "01_assets" / "references" / "reference_analysis_registry.json")
    copy_if_missing(TEMPLATE_COMPLIANCE_PROFILE, project_dir / "00_script" / "compliance_profile.json")
    copy_if_missing(TEMPLATE_VIDEO_MANIFEST, project_dir / "04_videos" / "video_manifest.json")
    copy_if_missing(TEMPLATE_SEQUENCE_STATE, project_dir / "05_runtime" / "sequence_project_state.json")
    copy_if_missing(TEMPLATE_CLIP_CONTRACT, project_dir / "05_runtime" / "clip_contract.json")
    copy_if_missing(TEMPLATE_PROMPT_SPEC, project_dir / "05_runtime" / "prompt_spec.json")
    copy_if_missing(TEMPLATE_TAKE_REVIEW, project_dir / "05_runtime" / "take_review.json")

    if (project_dir / "03_voice").exists():
        for rel in ["voice_direction.md", "dialogue.md", "music_plan.md"]:
            src = project_dir / "03_voice" / rel
            dst = project_dir / "03_audio" / rel
            if src.exists() and not dst.exists():
                shutil.copy2(src, dst)

    asset_manifest_path = project_dir / "01_assets" / "asset_library_manifest.json"
    asset_manifest = read_json(asset_manifest_path) if asset_manifest_path.exists() else {}
    reference_index_path = project_dir / "01_assets" / "reference-index.md"
    if not reference_index_path.exists():
        reference_index_path.write_text(build_reference_index(asset_manifest), encoding="utf-8")

    characters = map_items(asset_manifest.get("characters", []), "char", "characters")
    scenes = map_items(asset_manifest.get("locations", []), "scene", "locations")
    props = map_items(asset_manifest.get("props", []), "prop", "props")
    palettes = map_items(asset_manifest.get("color_palettes", []), "palette", "palettes")
    composition_path = project_dir / "01_assets" / "composition-prompts.md"
    if not (project_dir / "01_assets" / "character-prompts.md").exists():
        (project_dir / "01_assets" / "character-prompts.md").write_text(build_prompt_stub("Character Prompts", characters, "character"), encoding="utf-8")
    if not (project_dir / "01_assets" / "scene-prompts.md").exists():
        (project_dir / "01_assets" / "scene-prompts.md").write_text(build_prompt_stub("Scene Prompts", scenes, "scene"), encoding="utf-8")
    if not (project_dir / "01_assets" / "prop-prompts.md").exists():
        (project_dir / "01_assets" / "prop-prompts.md").write_text(build_prompt_stub("Prop Prompts", props, "prop"), encoding="utf-8")
    if not (project_dir / "01_assets" / "palette-prompts.md").exists():
        (project_dir / "01_assets" / "palette-prompts.md").write_text(build_prompt_stub("Palette Prompts", palettes, "palette"), encoding="utf-8")
    if not composition_path.exists():
        composition_path.write_text(
            "# Composition Prompts\n\n## comp_001\n\n- asset_id: comp-001\n- purpose: legacy package has no standalone composition layer yet\n\n```text\n当前 legacy 项目包暂无独立组合关键帧层；如果后续出现复杂站位、镜面关系或首尾帧难以稳定承接，再补这一层。\n```\n",
            encoding="utf-8",
        )
    comp_packet_path = project_dir / "01_assets" / "composition_keyframe_packet.md"
    if not comp_packet_path.exists():
        comp_packet_path.write_text(
            "# Composition Keyframe Packet\n\n## Composition Layer\n\n- composition_count: 0\n- blocking_strategy: legacy package imported without standalone composition layer\n- first_last_frame_dependency_strategy: rely on current shot brief and continuity state until upgraded\n- state_variant_dependency_strategy: rely on existing runtime fields until upgraded\n",
            encoding="utf-8",
        )

    migrate_task(project_dir / "05_runtime" / "task.json", project_name)

    run(["python3", str(PREPARE_SEQUENCE), str(project_dir)])
    run(["python3", str(PREPARE_SHOT_STAGE), str(project_dir)])
    run(["python3", str(PREPARE_VIDEO_STAGE), str(project_dir)])
    run(["python3", str(BACKFILL_REVIEW_HISTORY), str(project_dir)])

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Legacy Project Migration\n\n"
            f"- legacy_manifest_backup: {backup_path}\n"
            "- migrated_to_current_runtime_shell: yes\n"
            f"- current_stage: {current_stage}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "project_dir": str(project_dir),
                "legacy_manifest_backup": str(backup_path) if backup_path.exists() else "",
                "legacy_mode": legacy_mode,
                "reference_index_path": str(reference_index_path),
                "current_manifest_path": str(legacy_manifest_path),
                "current_stage": current_stage,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
