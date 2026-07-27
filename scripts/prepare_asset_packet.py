#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def collect_asset_ids(path: Path) -> list[str]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    ids = []
    for line in lines:
        if "@char-" in line or "@scene-" in line or "@prop-" in line or "@palette-" in line or "@style-" in line:
            ids.append(line.strip())
        elif line.strip().startswith("### "):
            if any(prefix in line for prefix in ["char-", "scene-", "prop-", "palette-", "comp-", "audio-", "skill-"]):
                ids.append(line.strip())
    return ids


def count_anchor_lines(anchor_lines: list[str], prefix: str) -> int:
    return sum(1 for line in anchor_lines if f"@{prefix}-" in line or f"### {prefix}-" in line)


def format_file_list(files: list[str], empty_label: str = "none_declared") -> str:
    return ", ".join(files) if files else empty_label


def ensure_explicit_skill_packet(path: Path) -> str:
    """Replace only an untouched scaffold with an explicit no-skill decision."""
    if path.exists():
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "- specialized_visual_skill_required:" in text or re.search(r"(?m)^- skill_id:[ \t]*\S+", text):
            return "declared"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "# Skill Packet\n\n"
        "## Decision\n\n"
        "- specialized_visual_skill_required: no\n"
        "- reason: 当前故事资产未声明战斗技能、法术、产品机制或专门视觉特效。\n"
        "- linked_shots: all current shots\n\n"
        "## Constraint\n\n"
        "- 普通表演、摄影、灯光和声音属于制作能力，不伪装成画面内技能资产。\n",
        encoding="utf-8",
    )
    return "explicit_none"


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare a more complete asset packet from current asset files.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    asset_packet_path = project_dir / "01_assets" / "asset_packet.md"
    ref_index_path = project_dir / "01_assets" / "reference-index.md"
    character_dir = project_dir / "01_assets" / "characters"
    location_dir = project_dir / "01_assets" / "locations"
    prop_dir = project_dir / "01_assets" / "props"
    palette_dir = project_dir / "01_assets" / "palettes"
    composition_dir = project_dir / "01_assets" / "compositions"
    character_prompt_path = project_dir / "01_assets" / "character-prompts.md"
    scene_prompt_path = project_dir / "01_assets" / "scene-prompts.md"
    prop_prompt_path = project_dir / "01_assets" / "prop-prompts.md"
    palette_prompt_path = project_dir / "01_assets" / "palette-prompts.md"
    composition_prompt_path = project_dir / "01_assets" / "composition-prompts.md"
    composition_packet_path = project_dir / "01_assets" / "composition_keyframe_packet.md"
    skill_packet_path = project_dir / "01_assets" / "skills" / "skill_packet.md"
    ability_registry_path = project_dir / "01_assets" / "skills" / "ability_registry.json"
    episode_loadout_path = project_dir / "01_assets" / "skills" / "episode_loadout.json"
    scene_ability_budget_path = project_dir / "01_assets" / "skills" / "scene_ability_budget.json"
    render_manifest_path = project_dir / "01_assets" / "render_manifest.json"
    audio_manifest_path = project_dir / "03_audio" / "audio_manifest.json"
    voice_bible_path = project_dir / "03_audio" / "voice_bible.json"
    dialogue_path = project_dir / "03_audio" / "dialogue.md"
    voice_direction_path = project_dir / "03_audio" / "voice_direction.md"
    music_plan_path = project_dir / "03_audio" / "music_plan.md"
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"

    character_files = sorted(p.name for p in character_dir.glob("*") if p.is_file())
    character_state_files = sorted(p.name for p in (character_dir / "states").glob("*") if p.is_file()) if (character_dir / "states").exists() else []
    location_files = sorted(p.name for p in location_dir.glob("*") if p.is_file())
    location_master_files = [name for name in location_files if "master" in name]
    location_nine_grid_files = [name for name in location_files if "nine_grid" in name or "nine-grid" in name]
    location_state_files = sorted(p.name for p in (location_dir / "states").glob("*") if p.is_file()) if (location_dir / "states").exists() else []
    prop_files = sorted(p.name for p in prop_dir.glob("*") if p.is_file())
    prop_state_files = sorted(p.name for p in (prop_dir / "states").glob("*") if p.is_file()) if (prop_dir / "states").exists() else []
    palette_files = sorted(p.name for p in palette_dir.glob("*") if p.is_file())
    composition_files = sorted(p.name for p in composition_dir.glob("*") if p.is_file()) if composition_dir.exists() else []

    anchor_lines = collect_asset_ids(ref_index_path)
    skill_packet_status = ensure_explicit_skill_packet(skill_packet_path)
    ability_registry = read_json(ability_registry_path) if ability_registry_path.exists() else {"abilities": []}
    ability_entries = ability_registry.get("abilities", []) if isinstance(ability_registry, dict) else []
    audio_manifest = read_json(audio_manifest_path) if audio_manifest_path.exists() else {"items": []}
    audio_items = audio_manifest.get("items", [])
    voice_bible = read_json(voice_bible_path) if voice_bible_path.exists() else {"voices": []}
    voice_entries = voice_bible.get("voices", []) if isinstance(voice_bible, dict) else []
    approved_voices = sum(
        1
        for voice in voice_entries
        if isinstance(voice, dict)
        and str(voice.get("status", "")).lower() in {"approved", "locked"}
        and isinstance(voice.get("approval"), dict)
        and str(voice["approval"].get("human_review", "")).lower() == "approved"
    )
    audio_planned = sum(1 for item in audio_items if item.get("status") in {"pending", "planned"})

    asset_packet_path.write_text(
        "# Asset Packet\n\n"
        "## Characters\n\n"
        f"- files: {format_file_list(character_files)}\n"
        f"- state_variant_files: {format_file_list(character_state_files)}\n"
        f"- prompt_file: {character_prompt_path.name if character_prompt_path.exists() else 'missing'}\n"
        f"- anchors: {count_anchor_lines(anchor_lines, 'char')}\n"
        "- status: ready_for_ai_review\n\n"
        "## Scenes\n\n"
        f"- files: {format_file_list(location_files)}\n"
        f"- master_scene_files: {format_file_list(location_master_files)}\n"
        f"- nine_grid_files: {format_file_list(location_nine_grid_files)}\n"
        f"- state_variant_files: {format_file_list(location_state_files)}\n"
        f"- prompt_file: {scene_prompt_path.name if scene_prompt_path.exists() else 'missing'}\n"
        f"- anchors: {count_anchor_lines(anchor_lines, 'scene')}\n"
        "- status: ready_for_ai_review\n\n"
        "## Props\n\n"
        f"- files: {format_file_list(prop_files)}\n"
        f"- state_variant_files: {format_file_list(prop_state_files)}\n"
        f"- prompt_file: {prop_prompt_path.name if prop_prompt_path.exists() else 'missing'}\n"
        f"- anchors: {count_anchor_lines(anchor_lines, 'prop')}\n"
        "- status: ready_for_ai_review\n\n"
        "## Palettes / style\n\n"
        f"- files: {format_file_list(palette_files)}\n"
        f"- prompt_file: {palette_prompt_path.name if palette_prompt_path.exists() else 'missing'}\n"
        f"- anchors: {count_anchor_lines(anchor_lines, 'palette')}\n"
        "- status: ready_for_ai_review\n\n"
        "## Composition Layer\n\n"
        f"- files: {format_file_list(composition_files)}\n"
        f"- prompt_file: {composition_prompt_path.name if composition_prompt_path.exists() else 'missing'}\n"
        f"- packet_file: {composition_packet_path.name if composition_packet_path.exists() else 'missing'}\n"
        "- status: ready_for_ai_review\n\n"
        "## Typed Sound\n\n"
        f"- audio_manifest: {audio_manifest_path.name if audio_manifest_path.exists() else 'missing'}\n"
        f"- voice_bible: {voice_bible_path.name if voice_bible_path.exists() else 'missing'}\n"
        f"- registered_voices: {len(voice_entries) if isinstance(voice_entries, list) else 0}\n"
        f"- human_approved_voices: {approved_voices}\n"
        f"- dialogue_file: {dialogue_path.name if dialogue_path.exists() else 'missing'}\n"
        f"- voice_direction_file: {voice_direction_path.name if voice_direction_path.exists() else 'missing'}\n"
        f"- music_plan_file: {music_plan_path.name if music_plan_path.exists() else 'missing'}\n"
        f"- typed_items: {len(audio_items)}\n"
        f"- pending_or_planned_items: {audio_planned}\n"
        "- generated_media_claim: none\n"
        "- status: ready_for_ai_review\n\n"
        "## Skill Packet\n\n"
        f"- file: {skill_packet_path.name}\n"
        f"- declaration: {skill_packet_status}\n"
        f"- ability_registry: {ability_registry_path.name if ability_registry_path.exists() else 'missing'}\n"
        f"- registered_abilities: {len(ability_entries) if isinstance(ability_entries, list) else 0}\n"
        f"- episode_loadout: {episode_loadout_path.name if episode_loadout_path.exists() else 'missing'}\n"
        f"- scene_ability_budget: {scene_ability_budget_path.name if scene_ability_budget_path.exists() else 'missing'}\n"
        "- status: ready_for_ai_review\n\n"
        "## Render Plan\n\n"
        f"- render_manifest: {render_manifest_path.name if render_manifest_path.exists() else 'missing'}\n"
        "- media_status: planned_only\n"
        "- status: ready_for_ai_review\n\n"
        "## Reference Index Snapshot\n\n"
        f"- source: {ref_index_path}\n"
        f"- captured_anchor_lines: {len(anchor_lines)}\n",
        encoding="utf-8",
    )

    manifest = read_json(manifest_path)
    manifest["current_stage"] = "asset_packet_ready"
    manifest["status"] = "planning"
    with manifest_path.open("w", encoding="utf-8") as fh:
        fh.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    run_log = project_dir / "05_runtime" / "run_log.md"
    with run_log.open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Asset Packet Prepared\n\n"
            f"- Character prompt file: {character_prompt_path.name if character_prompt_path.exists() else 'missing'}\n"
            f"- Character state variants: {len(character_state_files)}\n"
            f"- Scene prompt file: {scene_prompt_path.name if scene_prompt_path.exists() else 'missing'}\n"
            f"- Scene master assets: {len(location_master_files)}\n"
            f"- Scene nine-grid assets: {len(location_nine_grid_files)}\n"
            f"- Scene state variants: {len(location_state_files)}\n"
            f"- Prop prompt file: {prop_prompt_path.name if prop_prompt_path.exists() else 'missing'}\n"
            f"- Prop state variants: {len(prop_state_files)}\n"
            f"- Palette prompt file: {palette_prompt_path.name if palette_prompt_path.exists() else 'missing'}\n"
            f"- Composition prompt file: {composition_prompt_path.name if composition_prompt_path.exists() else 'missing'}\n"
            f"- Composition packet file: {composition_packet_path.name if composition_packet_path.exists() else 'missing'}\n"
            f"- Composition assets: {len(composition_files)}\n"
            f"- Typed audio items: {len(audio_items)}\n"
            f"- Skill packet declaration: {skill_packet_status}\n"
            f"- Render manifest: {render_manifest_path.name if render_manifest_path.exists() else 'missing'}\n"
            f"- Anchor lines in reference-index: {len(anchor_lines)}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "asset_packet_path": str(asset_packet_path),
                "character_files": len(character_files),
                "character_state_files": len(character_state_files),
                "location_files": len(location_files),
                "location_master_files": len(location_master_files),
                "location_nine_grid_files": len(location_nine_grid_files),
                "location_state_files": len(location_state_files),
                "prop_files": len(prop_files),
                "prop_state_files": len(prop_state_files),
                "palette_files": len(palette_files),
                "composition_files": len(composition_files),
                "composition_packet_path": str(composition_packet_path),
                "anchor_lines": len(anchor_lines),
                "current_stage": "asset_packet_ready",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
