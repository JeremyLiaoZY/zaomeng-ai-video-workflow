#!/usr/bin/env python3

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

try:  # Allows `from scripts.run_packet_review_mvp import ...` in regression tests.
    from .prompt_lint_mvp import scan as prompt_lint_scan
    from .sequence_project_state_check import validate_project as validate_sequence_project
    from .continuity_chain_check import validate as validate_continuity_chain
    from .voice_chain_check import validate_project as validate_voice_chain
    from .ability_chain_check import validate_project as validate_ability_chain
    from .reference_analysis_chain_check import validate_project as validate_reference_analysis_chain
    from .compliance_profile_check import validate_project as validate_compliance_profile
    from .camera_chain_check import validate_project as validate_camera_chain
    from .auto_edit_bridge_mvp import ContractError as AutoEditContractError
    from .auto_edit_bridge_mvp import validate_job as validate_auto_edit_job
    from .auto_edit_bridge_mvp import validate_plan as validate_edit_plan
except ImportError:  # Direct command-line execution from scripts/.
    from prompt_lint_mvp import scan as prompt_lint_scan
    from sequence_project_state_check import validate_project as validate_sequence_project
    from continuity_chain_check import validate as validate_continuity_chain
    from voice_chain_check import validate_project as validate_voice_chain
    from ability_chain_check import validate_project as validate_ability_chain
    from reference_analysis_chain_check import validate_project as validate_reference_analysis_chain
    from compliance_profile_check import validate_project as validate_compliance_profile
    from camera_chain_check import validate_project as validate_camera_chain
    from auto_edit_bridge_mvp import ContractError as AutoEditContractError
    from auto_edit_bridge_mvp import validate_job as validate_auto_edit_job
    from auto_edit_bridge_mvp import validate_plan as validate_edit_plan


PACKET_RULES = {
    "story_packet": {
        "files": [
            "00_script/story_packet.md",
            "00_script/project_configuration_draft.md",
            "00_script/script_breakdown.md",
            "00_script/beat_breakdown.md",
            "00_script/scene_cards.md",
        ],
        "anchor_required_files": [],
        "route_back": "script-breakdown",
        "gate_key": "story_packet",
        "next_packet": "asset_packet",
    },
    "asset_packet": {
        "files": [
            "01_assets/asset_packet.md",
            "01_assets/reference-index.md",
            "01_assets/asset_library_manifest.json",
            "01_assets/character-prompts.md",
            "01_assets/scene-prompts.md",
            "01_assets/prop-prompts.md",
            "01_assets/palette-prompts.md",
            "01_assets/composition-prompts.md",
            "01_assets/composition_keyframe_packet.md",
            "01_assets/skills/skill_packet.md",
            "01_assets/render_manifest.json",
            "03_audio/audio_manifest.json",
            "03_audio/dialogue.md",
            "03_audio/voice_direction.md",
            "03_audio/music_plan.md",
        ],
        "anchor_required_files": [
            "01_assets/reference-index.md",
            "01_assets/character-prompts.md",
            "01_assets/scene-prompts.md",
            "01_assets/prop-prompts.md",
            "01_assets/palette-prompts.md",
        ],
        "route_back": "character-design",
        "gate_key": "asset_packet",
        "next_packet": "shot_packet",
    },
    "shot_keyframe_packet": {
        "files": ["02_shots/shot_packet.md", "02_shots/keyframe_packet.md"],
        "anchor_required_files": ["02_shots/shot_packet.md", "02_shots/keyframe_packet.md"],
        "route_back": "storyboard",
        "gate_key": "shot_keyframe_packet",
        "next_packet": "video_packet",
    },
    "video_delivery_packet": {
        "files": ["04_exports/video_packet.md", "04_exports/full_prompt_pack.md", "04_videos/video_manifest.json", "06_delivery/delivery_checklist.md"],
        "anchor_required_files": ["04_exports/full_prompt_pack.md"],
        "route_back": "motion-prompt",
        "gate_key": "video_delivery_packet",
        "next_packet": "delivery_complete",
    },
    "final_edit_packet": {
        "files": [
            "05_runtime/auto_edit_job.json",
            "05_runtime/edit_plan.json",
            "05_runtime/auto_edit_render_report.json",
        ],
        "anchor_required_files": [],
        "route_back": "auto-edit",
        "gate_key": "final_edit_packet",
        "next_packet": "delivery_complete",
    },
}

PLACEHOLDER_PATTERNS = [
    r"\bTBD\b",
    # Do not reject ordinary dramatic language such as “等待”. Only treat an
    # explicit production placeholder as a redline.
    r"等待(?:填写|补充|确认|生成)",
    r"待填",
    r"待补",
    r"Describe the",
    r"Write the",
    r"X\.X",
    r"【@图片】",
    r"【@产品图】",
    r"【@故事板图片】",
    r"谁谁谁",
]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_packet_type(review_request_text: str) -> str:
    match = re.search(r"- packet_type:\s*(\S+)", review_request_text)
    if not match:
        raise SystemExit("Could not find packet_type in review_request.md")
    return match.group(1)


def has_meaningful_content(text: str) -> bool:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if re.match(r"^- [^:]+:\s*$", stripped):
            continue
        if stripped in {"None.", "None"}:
            continue
        return True
    return False


def check_placeholders(text: str) -> list[str]:
    hits = []
    for pattern in PLACEHOLDER_PATTERNS:
        if re.search(pattern, text):
            hits.append(pattern)
    return hits


def has_required_anchor(packet_type: str, rel: str, text: str) -> bool:
    if packet_type == "asset_packet" and rel.endswith("reference-index.md"):
        return bool(re.search(r"(?m)^###\s+(char|scene|prop|palette|comp|audio|skill)-\d+", text)) or "@" in text
    if packet_type == "shot_keyframe_packet":
        return "shot_" in text or "@char-" in text or "@scene-" in text or "@prop-" in text or "@palette-" in text
    if packet_type == "video_delivery_packet":
        return (
            "[Seedance 2.0 视频生成指令]" in text
            and "参考素材与主体定义" in text
            and "全局收束" in text
            and "生成任务与参考绑定" not in text
        )
    return "@" in text


def route_back_for_issue(packet_type: str, rel: str, problem: str) -> str:
    rel_lower = rel.lower()
    problem_lower = problem.lower()

    if "locations" in rel_lower or "scene-prompts" in rel_lower or "scene assets" in problem_lower or "master scene" in problem_lower or "nine-grid" in problem_lower:
        return "scene-design"
    if "prop-prompts" in rel_lower or "props" in rel_lower or "@prop-" in problem_lower or "material" in problem_lower:
        return "prop-design"
    if "palette-prompts" in rel_lower or "palettes" in rel_lower or "@palette-" in problem_lower or "@style-" in problem_lower:
        return "palette-design"
    if "composition" in rel_lower or "blocking" in problem_lower or "comp-" in problem_lower:
        return "storyboard"
    if "character-prompts" in rel_lower or "characters" in rel_lower or "@char-" in problem_lower or "identity" in problem_lower:
        return "character-design"
    if "shot_packet" in rel_lower or "keyframe_packet" in rel_lower or "first frame" in problem_lower or "last frame" in problem_lower:
        return "storyboard"
    if "video_packet" in rel_lower or "prompt" in problem_lower or "platform" in problem_lower or "duration" in problem_lower:
        return "motion-prompt"
    if "voice" in problem_lower or "audio" in rel_lower or "dialogue" in problem_lower:
        return "sound-design"
    if "camera" in problem_lower or "摄影" in problem or "运镜" in problem:
        return "camera"

    return PACKET_RULES[packet_type]["route_back"]


def normalize_text(value: str) -> str:
    return re.sub(r"[\s_\-./\\]+", "", value.strip().lower())


def is_placeholder_value(value: str) -> bool:
    stripped = value.strip()
    if not stripped:
        return True
    if stripped in {"-", "—", "无", "暂无", "none", "None"}:
        return True
    if stripped.startswith("[") and stripped.endswith("]"):
        return True
    if stripped in {"新增 / 复用 / 变体", "待生成 / 已生成 / 已替换"}:
        return True
    return False


def extract_declared_items(value: str) -> list[str]:
    if is_placeholder_value(value):
        return []
    raw_items = re.split(r"[\n,，;；|]+", value)
    items = []
    for item in raw_items:
        cleaned = item.strip()
        if not cleaned or is_placeholder_value(cleaned):
            continue
        items.append(cleaned)
    return items


def extract_reference_entries(reference_index_text: str, prefix: str) -> list[dict]:
    pattern = re.compile(
        rf"(?ms)^###\s+({re.escape(prefix)}-\d+)\s+·\s+([^\n\r]+)\n(.*?)(?=^###\s+\w+-\d+\s+·|\Z)"
    )
    entries = []
    for asset_id, asset_name, body in pattern.findall(reference_index_text):
        entries.append({"asset_id": asset_id, "asset_name": asset_name.strip(), "body": body})
    return entries


def extract_field(body: str, field_name: str) -> str:
    match = re.search(rf"(?m)^- {re.escape(field_name)}：[ \t]*(.*)$", body)
    return match.group(1).strip() if match else ""


def extract_line_value(text: str, field_names: list[str]) -> str:
    for field_name in field_names:
        for separator in ("：", ":"):
            match = re.search(rf"(?m)^- {re.escape(field_name)}{separator}[ \t]*(.*)$", text)
            if match:
                return match.group(1).strip()
    return ""


def match_declared_items_to_files(declared_items: list[str], available_files: list[str]) -> tuple[list[str], list[str]]:
    missing = []
    fuzzy = []
    normalized_files = {name: normalize_text(name) for name in available_files}
    for item in declared_items:
        normalized_item = normalize_text(Path(item).name)
        if not normalized_item:
            continue
        exact = [
            name
            for name, normalized_name in normalized_files.items()
            if normalized_item == normalized_name
            or normalized_item in normalized_name
            or normalized_name in normalized_item
        ]
        if exact:
            continue
        if available_files:
            fuzzy.append(item)
        else:
            missing.append(item)
    return missing, fuzzy


def extract_reference_requirements(reference_index_text: str) -> dict:
    characters = []
    for entry in extract_reference_entries(reference_index_text, "char"):
        characters.append(
            {
                "asset_id": entry["asset_id"],
                "asset_name": entry["asset_name"],
                "state_variants": extract_declared_items(extract_field(entry["body"], "状态变体")),
            }
        )

    scenes = []
    for entry in extract_reference_entries(reference_index_text, "scene"):
        scenes.append(
            {
                "asset_id": entry["asset_id"],
                "asset_name": entry["asset_name"],
                "master_value": (
                    extract_field(entry["body"], "主场景全景图")
                    or extract_field(entry["body"], "16:9全场空间母图")
                    or extract_field(entry["body"], "母图卡")
                ),
                # Older projects used a nine-grid coverage board. Current
                # projects may instead use the approved six-camera coverage
                # board; both provide the same reviewable camera authority.
                "coverage_value": (
                    extract_field(entry["body"], "场景九宫格资产板")
                    or extract_field(entry["body"], "摄影覆盖六宫格资产板")
                    or extract_field(entry["body"], "摄影覆盖六宫格卡")
                ),
                "state_variants": extract_declared_items(extract_field(entry["body"], "状态变体")),
            }
        )

    props = []
    for entry in extract_reference_entries(reference_index_text, "prop"):
        props.append(
            {
                "asset_id": entry["asset_id"],
                "asset_name": entry["asset_name"],
                "state_variants": extract_declared_items(extract_field(entry["body"], "状态变体")),
            }
        )

    compositions = []
    for entry in extract_reference_entries(reference_index_text, "comp"):
        compositions.append(
            {
                "asset_id": entry["asset_id"],
                "asset_name": entry["asset_name"],
                "reference_files": extract_declared_items(extract_field(entry["body"], "参考图位置")),
                "character_state_variants": extract_declared_items(extract_field(entry["body"], "角色状态变体")),
                "scene_state_variants": extract_declared_items(extract_field(entry["body"], "场景状态变体")),
                "prop_state_variants": extract_declared_items(extract_field(entry["body"], "道具状态变体")),
                "relationship_lock": extract_field(entry["body"], "画面关系锁定"),
            }
        )

    return {
        "characters": characters,
        "scenes": scenes,
        "props": props,
        "compositions": compositions,
    }


def run_review(project_dir: Path, packet_type: str) -> dict:
    rules = PACKET_RULES[packet_type]
    verdict = read_json(project_dir / "05_runtime" / "review_verdict.json")
    manifest = read_json(project_dir / "05_runtime" / "project_manifest.json")

    stage_1_issues = []
    stage_2_issues = []
    compliance_issues = []

    # Voice identity is a real production dependency only when a project has
    # spoken content. The validator deliberately keeps old `voice_lock`-only
    # projects compatible as warnings; explicit new voice_id links must pass.
    if packet_type in {"asset_packet", "shot_keyframe_packet", "video_delivery_packet"}:
        voice_errors, _voice_warnings = validate_voice_chain(project_dir)
        for error in voice_errors:
            stage_1_issues.append(("03_audio/voice_bible.json", error))
        ability_errors, _ability_warnings = validate_ability_chain(project_dir)
        for error in ability_errors:
            stage_1_issues.append(("01_assets/skills/ability_registry.json", error))
        reference_errors, _reference_warnings = validate_reference_analysis_chain(project_dir)
        for error in reference_errors:
            stage_1_issues.append(("01_assets/references/reference_analysis_registry.json", error))
        camera_errors, camera_warnings = validate_camera_chain(project_dir)
        for error in camera_errors:
            stage_1_issues.append(("02_shots/shot_ir.json", error))
        for warning in camera_warnings:
            stage_2_issues.append(("02_shots/shot_ir.json", warning))
        compliance_errors, _compliance_warnings = validate_compliance_profile(project_dir)
        for error in compliance_errors:
            compliance_issues.append(("00_script/compliance_profile.json", error))

    for rel in rules["files"]:
        path = project_dir / rel
        if not path.exists():
            stage_1_issues.append((rel, "missing file"))
            continue
        text = path.read_text(encoding="utf-8")
        if not has_meaningful_content(text):
            stage_1_issues.append((rel, "empty or scaffold-only content"))
        # A render manifest is operational history, not model-facing prompt
        # text. Historic review notes legitimately contain words such as
        # “等待”; scanning them as prompt placeholders makes valid packets
        # permanently fail after any prior retry.
        placeholder_hits = [] if rel.endswith("render_manifest.json") else check_placeholders(text)
        if placeholder_hits:
            compliance_issues.append((rel, f"placeholder or forbidden token: {', '.join(placeholder_hits)}"))
        if rel in rules.get("anchor_required_files", []) and not has_required_anchor(packet_type, rel, text):
            stage_2_issues.append((rel, "no asset/reference anchors found"))
        if packet_type == "asset_packet" and rel.endswith("-prompts.md") and re.search(r"```text\s*```", text):
            stage_1_issues.append((rel, "prompt file still scaffold-empty"))

    if packet_type == "asset_packet":
        ref_index = project_dir / "01_assets" / "reference-index.md"
        if ref_index.exists():
            ref_text = ref_index.read_text(encoding="utf-8")
            if not has_required_anchor(packet_type, "01_assets/reference-index.md", ref_text):
                stage_2_issues.append(("01_assets/reference-index.md", "reference index has no registered anchors"))
            requirements = extract_reference_requirements(ref_text)

            character_state_dir = project_dir / "01_assets" / "characters" / "states"
            location_dir = project_dir / "01_assets" / "locations"
            location_state_dir = location_dir / "states"
            prop_state_dir = project_dir / "01_assets" / "props" / "states"
            composition_dir = project_dir / "01_assets" / "compositions"

            character_state_files = [p.name for p in character_state_dir.glob("*") if p.is_file()] if character_state_dir.exists() else []
            location_files = [p.name for p in location_dir.glob("*") if p.is_file()] if location_dir.exists() else []
            location_state_files = [p.name for p in location_state_dir.glob("*") if p.is_file()] if location_state_dir.exists() else []
            prop_state_files = [p.name for p in prop_state_dir.glob("*") if p.is_file()] if prop_state_dir.exists() else []
            composition_files = [p.name for p in composition_dir.glob("*") if p.is_file()] if composition_dir.exists() else []
            master_scene_files = [name for name in location_files if "master" in name]
            coverage_files = [
                name for name in location_files
                if "nine_grid" in name or "nine-grid" in name or "camera-coverage" in name or "camera_coverage" in name
            ]

            if requirements["scenes"] and not master_scene_files:
                stage_1_issues.append(("01_assets/locations", "scene assets are missing standalone master scene files"))
            if requirements["scenes"] and not coverage_files:
                stage_1_issues.append(("01_assets/locations", "scene assets are missing a camera coverage board"))

            for character in requirements["characters"]:
                declared = character["state_variants"]
                if not declared:
                    continue
                if not character_state_files:
                    stage_1_issues.append(
                        ("01_assets/characters/states", f"{character['asset_id']} declares state variants but no character state files exist")
                    )
                    continue
                missing, fuzzy = match_declared_items_to_files(declared, character_state_files)
                for item in missing:
                    stage_1_issues.append(
                        ("01_assets/characters/states", f"{character['asset_id']} missing declared character state variant: {item}")
                    )
                for item in fuzzy:
                    stage_2_issues.append(
                        ("01_assets/characters/states", f"{character['asset_id']} state variant declared but not traceable by name: {item}")
                    )

            for scene in requirements["scenes"]:
                master_value = scene["master_value"]
                coverage_value = scene["coverage_value"]
                if not master_value:
                    stage_1_issues.append(("01_assets/reference-index.md", f"{scene['asset_id']} is missing its master scene reference"))
                else:
                    missing, fuzzy = match_declared_items_to_files([master_value], master_scene_files)
                    for item in missing:
                        stage_1_issues.append(("01_assets/locations", f"{scene['asset_id']} declared master scene file is missing: {item}"))
                    for item in fuzzy:
                        stage_2_issues.append(("01_assets/locations", f"{scene['asset_id']} master scene reference is not traceable by name: {item}"))
                if not coverage_value:
                    stage_1_issues.append(("01_assets/reference-index.md", f"{scene['asset_id']} is missing its camera coverage reference"))
                else:
                    missing, fuzzy = match_declared_items_to_files([coverage_value], coverage_files)
                    for item in missing:
                        stage_1_issues.append(("01_assets/locations", f"{scene['asset_id']} declared camera coverage file is missing: {item}"))
                    for item in fuzzy:
                        stage_2_issues.append(("01_assets/locations", f"{scene['asset_id']} camera coverage reference is not traceable by name: {item}"))

                declared_scene_states = scene["state_variants"]
                if declared_scene_states:
                    if not location_state_files:
                        stage_1_issues.append(
                            ("01_assets/locations/states", f"{scene['asset_id']} declares scene state variants but no scene state files exist")
                        )
                    missing, fuzzy = match_declared_items_to_files(declared_scene_states, location_state_files)
                    for item in missing:
                        stage_1_issues.append(
                            ("01_assets/locations/states", f"{scene['asset_id']} missing declared scene state variant: {item}")
                        )
                    for item in fuzzy:
                        stage_2_issues.append(
                            ("01_assets/locations/states", f"{scene['asset_id']} scene state variant declared but not traceable by name: {item}")
                        )

            for prop in requirements["props"]:
                declared = prop["state_variants"]
                if not declared:
                    continue
                if not prop_state_files:
                    stage_1_issues.append(
                        ("01_assets/props/states", f"{prop['asset_id']} declares prop state variants but no prop state files exist")
                    )
                    continue
                missing, fuzzy = match_declared_items_to_files(declared, prop_state_files)
                for item in missing:
                    stage_1_issues.append(
                        ("01_assets/props/states", f"{prop['asset_id']} missing declared prop state variant: {item}")
                    )
                for item in fuzzy:
                    stage_2_issues.append(
                        ("01_assets/props/states", f"{prop['asset_id']} prop state variant declared but not traceable by name: {item}")
                    )

            declared_compositions = [
                comp
                for comp in requirements["compositions"]
                if comp["reference_files"]
                or comp["character_state_variants"]
                or comp["scene_state_variants"]
                or comp["prop_state_variants"]
                or not is_placeholder_value(comp["relationship_lock"])
            ]
            if declared_compositions and not composition_files:
                stage_1_issues.append(("01_assets/compositions", "composition keyframes are declared but no composition files exist"))
            for composition in declared_compositions:
                candidate_names = [composition["asset_id"]] + composition["reference_files"]
                missing, fuzzy = match_declared_items_to_files(candidate_names, composition_files)
                for item in missing:
                    stage_1_issues.append(
                        ("01_assets/compositions", f"{composition['asset_id']} is declared but no composition keyframe file matches: {item}")
                    )
                for item in fuzzy:
                    stage_2_issues.append(
                        ("01_assets/compositions", f"{composition['asset_id']} composition reference is not traceable by name: {item}")
                    )

    if packet_type == "shot_keyframe_packet":
        shot_root = project_dir / "02_shots"
        location_state_files = [p.name for p in (project_dir / "01_assets" / "locations" / "states").glob("*") if p.is_file()] if (project_dir / "01_assets" / "locations" / "states").exists() else []
        character_state_files = [p.name for p in (project_dir / "01_assets" / "characters" / "states").glob("*") if p.is_file()] if (project_dir / "01_assets" / "characters" / "states").exists() else []
        prop_state_files = [p.name for p in (project_dir / "01_assets" / "props" / "states").glob("*") if p.is_file()] if (project_dir / "01_assets" / "props" / "states").exists() else []
        composition_files = [p.name for p in (project_dir / "01_assets" / "compositions").glob("*") if p.is_file()] if (project_dir / "01_assets" / "compositions").exists() else []

        shot_packet_text = (project_dir / "02_shots" / "shot_packet.md").read_text(encoding="utf-8") if (project_dir / "02_shots" / "shot_packet.md").exists() else ""
        keyframe_packet_text = (project_dir / "02_shots" / "keyframe_packet.md").read_text(encoding="utf-8") if (project_dir / "02_shots" / "keyframe_packet.md").exists() else ""
        if "state_variant_dependency_strategy:" in shot_packet_text and re.search(r"(?m)^- state_variant_dependency_strategy:\s*$", shot_packet_text):
            stage_1_issues.append(("02_shots/shot_packet.md", "shot packet is missing state variant dependency strategy"))
        if "composition_anchor_strategy:" in shot_packet_text and re.search(r"(?m)^- composition_anchor_strategy:\s*$", shot_packet_text):
            stage_1_issues.append(("02_shots/shot_packet.md", "shot packet is missing composition anchor strategy"))
        if "state_variant_dependencies:" in keyframe_packet_text and re.search(r"(?m)^- state_variant_dependencies:\s*$", keyframe_packet_text):
            stage_1_issues.append(("02_shots/keyframe_packet.md", "keyframe packet is missing state variant dependency summary"))
        if "composition_keyframe_dependencies:" in keyframe_packet_text and re.search(r"(?m)^- composition_keyframe_dependencies:\s*$", keyframe_packet_text):
            stage_1_issues.append(("02_shots/keyframe_packet.md", "keyframe packet is missing composition dependency summary"))

        for shot_manifest_path in sorted(shot_root.glob("shot_*/shot_manifest.json")):
            shot_manifest = read_json(shot_manifest_path)
            inputs = shot_manifest.get("inputs", {})
            checks = shot_manifest.get("checks", {})
            shot_rel = str(shot_manifest_path.relative_to(project_dir))
            shot_brief_path = shot_manifest_path.with_name("shot_brief.md")
            shot_brief_text = shot_brief_path.read_text(encoding="utf-8") if shot_brief_path.exists() else ""

            shot_ir_rel = str(inputs.get("shot_ir", "")).strip()
            if shot_ir_rel:
                shot_ir_path = (shot_manifest_path.parent / shot_ir_rel).resolve()
                try:
                    shot_ir_path.relative_to(shot_manifest_path.parent.resolve())
                except ValueError:
                    stage_1_issues.append((shot_rel, "shot IR path escapes its shot directory"))
                    shot_ir_path = None
                if shot_ir_path is not None and not shot_ir_path.exists():
                    stage_1_issues.append((shot_rel, f"declared shot IR is missing: {shot_ir_rel}"))
                elif shot_ir_path is not None:
                    try:
                        shot_ir = read_json(shot_ir_path)
                    except Exception as exc:
                        stage_1_issues.append((shot_rel, f"shot IR is unreadable: {exc}"))
                        shot_ir = {}
                    if str(shot_ir.get("status", "")).lower() in {"ai_reviewed", "approved", "locked"}:
                        required_sections = ("director", "performance", "blocking", "camera", "sound", "dependencies")
                        missing_sections = [section for section in required_sections if not isinstance(shot_ir.get(section), dict)]
                        if missing_sections:
                            stage_1_issues.append((shot_rel, f"approved shot IR is missing required sections: {', '.join(missing_sections)}"))
                        if str(shot_ir.get("shot_id", "")) not in {"", shot_manifest.get("shot_id", "")}:
                            stage_1_issues.append((shot_rel, "approved shot IR shot_id does not match shot manifest"))
                        if not checks.get("has_shot_ir", False):
                            stage_2_issues.append((shot_rel, "reviewed shot IR exists but has_shot_ir check flag is not enabled after compile"))

            char_state_declared = inputs.get("character_state_variants", [])
            loc_state_declared = inputs.get("location_state_variants", [])
            prop_state_declared = inputs.get("prop_state_variants", [])
            comp_declared = inputs.get("composition_keyframes", [])

            char_state_brief = extract_declared_items(
                extract_line_value(shot_brief_text, ["角色状态变体依赖", "Character state variants"])
            )
            loc_state_brief = extract_declared_items(
                extract_line_value(shot_brief_text, ["场景状态变体依赖", "Location state variants"])
            )
            prop_state_brief = extract_declared_items(
                extract_line_value(shot_brief_text, ["道具状态变体依赖", "Prop state variants"])
            )
            comp_brief = extract_declared_items(
                extract_line_value(shot_brief_text, ["组合关键帧依赖", "Composition keyframes"])
            )

            if (char_state_declared or loc_state_declared or prop_state_declared) and not checks.get("declares_state_variant_dependencies", False):
                stage_2_issues.append((shot_rel, "shot manifest declares state variants but check flag is not enabled"))
            if comp_declared and not checks.get("declares_composition_keyframes", False):
                stage_2_issues.append((shot_rel, "shot manifest declares composition keyframes but check flag is not enabled"))
            if (char_state_brief or loc_state_brief or prop_state_brief) and not (char_state_declared or loc_state_declared or prop_state_declared):
                stage_2_issues.append((shot_rel, "shot brief declares state-variant dependencies but shot manifest does not"))
            if comp_brief and not comp_declared:
                stage_2_issues.append((shot_rel, "shot brief declares composition dependencies but shot manifest does not"))

            for label, declared, available, target in [
                ("character", char_state_declared, character_state_files, "01_assets/characters/states"),
                ("scene", loc_state_declared, location_state_files, "01_assets/locations/states"),
                ("prop", prop_state_declared, prop_state_files, "01_assets/props/states"),
            ]:
                if not declared:
                    continue
                if not available:
                    stage_1_issues.append((target, f"{shot_manifest.get('shot_id', shot_rel)} declares {label} state variants but no files exist"))
                    continue
                missing, fuzzy = match_declared_items_to_files(declared, available)
                for item in missing:
                    stage_1_issues.append((target, f"{shot_manifest.get('shot_id', shot_rel)} missing declared {label} state variant: {item}"))
                for item in fuzzy:
                    stage_2_issues.append((target, f"{shot_manifest.get('shot_id', shot_rel)} {label} state variant is not traceable by name: {item}"))

            if comp_declared:
                if not composition_files:
                    stage_1_issues.append(("01_assets/compositions", f"{shot_manifest.get('shot_id', shot_rel)} declares composition keyframes but no composition files exist"))
                missing, fuzzy = match_declared_items_to_files(comp_declared, composition_files)
                for item in missing:
                    stage_1_issues.append(("01_assets/compositions", f"{shot_manifest.get('shot_id', shot_rel)} missing declared composition keyframe: {item}"))
                for item in fuzzy:
                    stage_2_issues.append(("01_assets/compositions", f"{shot_manifest.get('shot_id', shot_rel)} composition keyframe is not traceable by name: {item}"))

    if packet_type == "video_delivery_packet":
        lint_errors = prompt_lint_scan(project_dir)
        for error in lint_errors:
            if "missing v18.11 fused prompt markers" in error or "contains blocked marker" in error:
                stage_1_issues.append(("04_exports/full_prompt_pack.md", error))
            else:
                compliance_issues.append(("04_exports/full_prompt_pack.md", error))

        video_manifest_path = project_dir / "04_videos" / "video_manifest.json"
        if not video_manifest_path.exists():
            stage_1_issues.append(("04_videos/video_manifest.json", "video manifest missing"))
        else:
            try:
                video_manifest = read_json(video_manifest_path)
            except Exception as exc:
                stage_1_issues.append(("04_videos/video_manifest.json", f"video manifest unreadable: {exc}"))
                video_manifest = {}
            prompt_paths = sorted((project_dir / "02_shots").glob("shot_*/video_prompt_seedance.txt"))
            items = video_manifest.get("items", []) if isinstance(video_manifest, dict) else []
            if len(items) != len(prompt_paths):
                stage_1_issues.append(("04_videos/video_manifest.json", "video manifest item count does not match generation prompt count"))
            prompt_by_source = {
                str(path.relative_to(project_dir)): path
                for path in prompt_paths
            }
            valid_duration_sources = {"user_specified", "ai_director", "existing_project", "platform_minimum"}
            for item in items:
                prompt_source = str(item.get("prompt_source", ""))
                prompt_path = prompt_by_source.get(prompt_source)
                if prompt_path is None:
                    stage_1_issues.append(("04_videos/video_manifest.json", f"manifest prompt_source is not an active generation prompt: {prompt_source or '[missing]'}"))
                    continue
                prompt_text = prompt_path.read_text(encoding="utf-8")
                actual_internal_shots = len(re.findall(r"(?m)^镜头\s*\d+[：:]", prompt_text))
                if item.get("internal_shot_count") != actual_internal_shots:
                    stage_1_issues.append(("04_videos/video_manifest.json", f"{item.get('unit_id', '[unit]')} internal_shot_count does not match prompt shot entries"))
                if not isinstance(item.get("duration_seconds"), (int, float)) or item.get("duration_seconds", 0) <= 0:
                    stage_1_issues.append(("04_videos/video_manifest.json", f"{item.get('unit_id', '[unit]')} has no positive total duration"))
                if item.get("duration_seconds", 0) > 15:
                    stage_1_issues.append(("04_videos/video_manifest.json", f"{item.get('unit_id', '[unit]')} exceeds Seedance 15-second generation limit and must be split or re-planned"))
                if item.get("duration_source") not in valid_duration_sources:
                    stage_1_issues.append(("04_videos/video_manifest.json", f"{item.get('unit_id', '[unit]')} has invalid duration_source"))

        manifest = read_json(project_dir / "05_runtime" / "project_manifest.json")
        if manifest.get("pipeline", {}).get("sequence_state_enabled", False):
            seq_path = project_dir / "05_runtime" / "sequence_project_state.json"
            if not seq_path.exists():
                stage_1_issues.append(("05_runtime/sequence_project_state.json", "sequence project state missing while sequence mode is enabled"))
            else:
                seq_errors = validate_sequence_project(seq_path)
                for error in seq_errors:
                    stage_1_issues.append(("05_runtime/sequence_project_state.json", error))
                chain_errors, chain_warnings = validate_continuity_chain(seq_path)
                for error in chain_errors:
                    stage_1_issues.append(("05_runtime/sequence_project_state.json", error))
                for warning in chain_warnings:
                    stage_2_issues.append(("05_runtime/sequence_project_state.json", warning))

    if packet_type == "final_edit_packet":
        job_path = project_dir / "05_runtime" / "auto_edit_job.json"
        plan_path = project_dir / "05_runtime" / "edit_plan.json"
        report_path = project_dir / "05_runtime" / "auto_edit_render_report.json"
        edit_plan = {}
        if job_path.exists():
            try:
                validate_auto_edit_job(read_json(job_path), project_dir, check_files=True)
            except (AutoEditContractError, OSError, ValueError) as exc:
                stage_1_issues.append(("05_runtime/auto_edit_job.json", f"auto-edit job validation failed: {exc}"))
        if plan_path.exists():
            try:
                plan = read_json(plan_path)
                edit_plan = plan
                validate_edit_plan(plan, project_dir, check_files=True)
                if plan.get("source_engine", {}).get("mode") == "structural_simulation":
                    stage_1_issues.append(
                        (
                            "05_runtime/edit_plan.json",
                            "structural simulation cannot pass a final edit delivery gate",
                        )
                    )
            except (AutoEditContractError, OSError, ValueError) as exc:
                stage_1_issues.append(("05_runtime/edit_plan.json", f"edit plan validation failed: {exc}"))
        if report_path.exists():
            try:
                report = read_json(report_path)
                output_path = Path(str(report.get("output_path", ""))).expanduser()
                if not output_path.is_absolute():
                    output_path = project_dir / output_path
                if report.get("deterministic_validation") != "passed":
                    stage_1_issues.append(("05_runtime/auto_edit_render_report.json", "deterministic validation did not pass"))
                if report.get("ffmpeg_render") != "passed" or report.get("ffprobe_validation") != "passed":
                    stage_1_issues.append(("05_runtime/auto_edit_render_report.json", "render or ffprobe evidence did not pass"))
                if not output_path.is_file() or output_path.stat().st_size <= 0:
                    stage_1_issues.append(("05_runtime/auto_edit_render_report.json", f"rendered output is missing: {output_path}"))
                probe = report.get("probe", {})
                if not isinstance(probe, dict) or not probe.get("has_audio") or not probe.get("width") or not probe.get("height"):
                    stage_1_issues.append(("05_runtime/auto_edit_render_report.json", "render probe is incomplete"))
                if plan_path.exists():
                    actual_plan_sha256 = hashlib.sha256(plan_path.read_bytes()).hexdigest()
                    if report.get("plan_sha256") != actual_plan_sha256:
                        stage_1_issues.append(("05_runtime/auto_edit_render_report.json", "render evidence does not match the current edit plan"))
                timeline = edit_plan.get("timeline", {}) if isinstance(edit_plan, dict) else {}
                if timeline and (
                    probe.get("width") != timeline.get("width")
                    or probe.get("height") != timeline.get("height")
                    or abs(int(probe.get("duration_ms", 0)) - int(timeline.get("duration_ms", 0))) > 500
                ):
                    stage_1_issues.append(("05_runtime/auto_edit_render_report.json", "render probe does not match edit plan dimensions or duration"))
                if report.get("human_review") != "pending":
                    stage_2_issues.append(("05_runtime/auto_edit_render_report.json", "render report must not pre-approve human review"))
            except (OSError, ValueError, TypeError) as exc:
                stage_1_issues.append(("05_runtime/auto_edit_render_report.json", f"render report unreadable: {exc}"))

    if packet_type == "story_packet":
        story_text = (project_dir / "00_script" / "story_packet.md").read_text(encoding="utf-8") if (project_dir / "00_script" / "story_packet.md").exists() else ""
        protagonist_match = re.search(r"(?m)^- protagonist:\s*(.+)$", story_text)
        protagonist = protagonist_match.group(1).strip() if protagonist_match else ""
        if not protagonist or protagonist.startswith("待") or "｜" in protagonist or protagonist in {"内景", "外景", "场景"}:
            stage_1_issues.append(("00_script/story_packet.md", f"invalid protagonist extraction: {protagonist or '[missing]'}"))

    stage_1_status = "pass" if not stage_1_issues else "fail"
    if stage_1_status == "fail":
        stage_2_status = "blocked"
    else:
        stage_2_status = "pass" if not stage_2_issues else "fail"
    compliance_status = "pass" if not compliance_issues else "fail"

    overall = "pass"
    if compliance_status == "fail":
        overall = "fail"
    elif stage_1_status == "fail":
        overall = "fail"
    elif stage_2_status == "fail":
        overall = "fail"

    issues = []
    for rel, problem in stage_1_issues:
        route_skill = route_back_for_issue(packet_type, rel, problem)
        issues.append(
            {
                "stage": "stage_1",
                "category": "coverage",
                "severity": "high",
                "target_id": rel,
                "problem": problem,
                "evidence": rel,
                "route_back_to": route_skill,
            }
        )
    for rel, problem in stage_2_issues:
        route_skill = route_back_for_issue(packet_type, rel, problem)
        issues.append(
            {
                "stage": "stage_2",
                "category": "craft",
                "severity": "medium",
                "target_id": rel,
                "problem": problem,
                "evidence": rel,
                "route_back_to": route_skill,
            }
        )
    for rel, problem in compliance_issues:
        route_skill = route_back_for_issue(packet_type, rel, problem)
        issues.append(
            {
                "stage": "compliance",
                "category": "redline",
                "severity": "high",
                "target_id": rel,
                "problem": problem,
                "evidence": rel,
                "route_back_to": route_skill,
            }
        )

    verdict["packet_type"] = packet_type
    verdict["project_name"] = manifest.get("project_name", project_dir.name)
    verdict["packet_path"] = ", ".join(rules["files"])
    verdict["target_type"] = "packet"
    verdict["target_path"] = ", ".join(rules["files"])
    verdict["verdict"]["stage_1"]["status"] = stage_1_status
    verdict["verdict"]["stage_2"]["status"] = stage_2_status
    verdict["verdict"]["compliance"]["status"] = compliance_status
    verdict["verdict"]["overall"] = overall
    verdict["pass_to"] = {
        "next_skill": "" if overall == "fail" else "",
        "next_packet": rules["next_packet"] if overall == "pass" else "",
    }
    verdict["route_back"] = {
        "skill": (issues[0]["route_back_to"] if issues else rules["route_back"]) if overall == "fail" else "",
        "target_path": ", ".join(rules["files"]) if overall == "fail" else "",
        "reason": issues[0]["problem"] if issues else "",
    }
    verdict["blocking"] = [issue["problem"] for issue in issues if issue["severity"] == "high"]
    verdict["issues"] = issues
    verdict["strengths"] = ["packet files exist and passed minimum checks"] if overall == "pass" else []
    verdict["recheck_required"] = overall != "pass"
    verdict["review_kind"] = "deterministic_validation"
    verdict["notes"] = "mvp deterministic validation; this is not an independent semantic AI review"
    write_json(project_dir / "05_runtime" / "review_verdict.json", verdict)

    manifest["status"] = "ready_for_semantic_ai_review" if overall == "pass" else "rework_required"
    manifest["current_stage"] = f"validation:{packet_type}:{overall}"
    if packet_type in {"video_delivery_packet", "final_edit_packet"}:
        delivery = manifest.setdefault("delivery", {})
        delivery["status"] = "awaiting_semantic_ai_review" if overall == "pass" else "blocked"
    packet_state = manifest.setdefault("review_gates", {}).setdefault(rules["gate_key"], {})
    packet_state["validation_pass"] = "passed" if overall == "pass" else "failed"
    packet_state["semantic_ai_review"] = "pending" if overall == "pass" else "blocked"
    # Legacy compatibility field. Deterministic validation never writes approval.
    packet_state["ai_review"] = "pending" if overall == "pass" else "rework_required"
    packet_state["human_review"] = "pending" if overall == "pass" else "blocked"
    if overall == "pass":
        packet_state.pop("stale_reason", None)
    write_json(project_dir / "05_runtime" / "project_manifest.json", manifest)

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Deterministic Packet Validation MVP\n\n"
            f"- Packet: {packet_type}\n"
            f"- Overall: {overall}\n"
            f"- Stage 1: {stage_1_status}\n"
            f"- Stage 2: {stage_2_status}\n"
            f"- Compliance: {compliance_status}\n"
            "- Review kind: deterministic_validation (not semantic AI review)\n"
        )

    return {
        "ok": overall == "pass",
        "packet_type": packet_type,
        "overall": overall,
        "stage_1": stage_1_status,
        "stage_2": stage_2_status,
        "compliance": compliance_status,
        "issue_count": len(issues),
        "review_verdict_path": str(project_dir / "05_runtime" / "review_verdict.json"),
        "review_kind": "deterministic_validation",
        "next_step": "semantic_ai_review" if overall == "pass" else "rework",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a minimal deterministic packet review.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--packet-type", choices=sorted(PACKET_RULES), default="")
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    packet_type = args.packet_type
    if not packet_type:
        review_request = (project_dir / "05_runtime" / "review_request.md").read_text(encoding="utf-8")
        packet_type = parse_packet_type(review_request)
    result = run_review(project_dir, packet_type)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
