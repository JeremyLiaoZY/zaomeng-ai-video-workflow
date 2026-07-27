#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

try:
    from .runtime_review_state import invalidate_review_gates
    from .prompt_lint_mvp import scan_file as lint_prompt_file
    from .voice_chain_check import approved_voice, load_voice_catalog
except ImportError:
    from runtime_review_state import invalidate_review_gates
    from prompt_lint_mvp import scan_file as lint_prompt_file
    from voice_chain_check import approved_voice, load_voice_catalog


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_style_look_sound_bible(project_dir: Path) -> dict:
    """Load the project style contract without making it a hard dependency.

    Existing projects may predate the contract. They keep compiling with the
    neutral project-style fallback until a real contract is created and
    approved.
    """
    path = project_dir / "00_script" / "style_look_sound_bible.json"
    if not path.exists():
        return {}
    try:
        data = read_json(path)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def style_contract_is_approved(style_bible: dict | None) -> bool:
    if not isinstance(style_bible, dict):
        return False
    approval = style_bible.get("approval", {})
    return (
        str(style_bible.get("status", "")).strip().lower() == "approved"
        and isinstance(approval, dict)
        and str(approval.get("human_review", "")).strip().lower() == "approved"
    )


def _unique_style_text(values: list[object]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = meaningful_text(value)
        key = text.casefold()
        if text and key not in seen:
            result.append(text)
            seen.add(key)
    return result


def compile_style_contract(style_bible: dict | None) -> dict:
    """Return only approved, executable language; never expose name anchors.

    `internal_reference_anchor` deliberately has no path into this return value.
    It can guide a human research decision, but it must never become prompt text
    or prompt metadata consumed by the model.
    """
    if not style_contract_is_approved(style_bible):
        return {
            "applied": False,
            "id": "",
            "version": "",
            "status": str((style_bible or {}).get("status", "missing")),
            "visual_language": "",
            "camera_language": "",
            "sound_language": "",
            "forbidden_drift": [],
        }

    style_route = style_bible.get("style_route", {})
    look = style_bible.get("look_bible", {})
    sound = style_bible.get("sound_bible", {})
    variation = style_bible.get("variation_policy", {})
    if not all(isinstance(section, dict) for section in (style_route, look, sound, variation)):
        return {
            "applied": False, "id": "", "version": "", "status": "invalid",
            "visual_language": "", "camera_language": "", "sound_language": "", "forbidden_drift": [],
        }

    visual_parts = _unique_style_text([
        style_route.get("primary_director_language"),
        style_route.get("supporting_narrative_method"),
        look.get("visual_baseline"),
        look.get("palette_logic"),
        look.get("material_texture_logic"),
        look.get("lighting_language"),
        look.get("editing_language"),
        look.get("performance_language"),
        look.get("frame_format_adaptation"),
    ])
    camera_parts = _unique_style_text([
        style_route.get("local_camera_technique"),
        look.get("camera_language"),
    ])
    sound_parts = _unique_style_text([
        sound.get("sound_language"),
        sound.get("music_strategy"),
        sound.get("dialogue_strategy"),
        sound.get("ambience_strategy"),
        sound.get("foley_strategy"),
        sound.get("silence_and_transition_strategy"),
    ])
    forbidden = variation.get("forbidden_drift", [])
    return {
        "applied": True,
        "id": meaningful_text(style_bible.get("id")),
        "version": meaningful_text(style_bible.get("version")),
        "status": "approved",
        "visual_language": "；".join(visual_parts),
        "camera_language": "；".join(camera_parts),
        "sound_language": "；".join(sound_parts),
        "forbidden_drift": [item for item in forbidden if meaningful_text(item)] if isinstance(forbidden, list) else [],
    }


def extract_line_value(text: str, keys: list[str]) -> str:
    for key in keys:
        for separator in ("：", ":"):
            match = re.search(rf"(?m)^- {re.escape(key)}{separator}[ \t]*(.*)$", text)
            if match:
                return match.group(1).strip()
    return ""


def split_list_value(value: str) -> list[str]:
    if not value.strip():
        return []
    items = re.split(r"[\n,，;；|]+", value)
    return [item.strip() for item in items if item.strip()]


def friendly_list(items: list[str], empty_text: str) -> str:
    return "、".join(items) if items else empty_text


def trim_terminal_punctuation(value: str) -> str:
    return value.strip().rstrip("。！？；;,.，")


def pick_first(*values: str) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def meaningful_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = value.strip()
    return "" if cleaned.lower() in {"", "无", "none", "n/a", "na", "[none]"} else cleaned


def strip_prefix_once(text: str, prefixes: list[str]) -> str:
    cleaned = text.strip()
    for prefix in prefixes:
        if cleaned.startswith(prefix):
            return cleaned[len(prefix):].strip()
    return cleaned


def normalize_prev_tail(text: str) -> str:
    return strip_prefix_once(text, ["收在", "停在", "落在"])


def normalize_last_goal(text: str) -> str:
    return strip_prefix_once(text, ["收在", "停在", "落在"])


def normalize_handoff(text: str) -> str:
    return strip_prefix_once(text, ["下一镜", "下镜", "镜头切到", "切到"])


def strip_duration_management(text: str) -> str:
    cleaned = re.sub(r"在一条\s*\d+\s*秒(?:钟)?(?:的)?视频内", "", text or "")
    cleaned = re.sub(r"一条\s*\d+\s*秒(?:钟)?(?:的)?(?:多镜头)?视频", "一条视频", cleaned)
    return cleaned.strip(" ，,。")


# These labels make the production workspace auditable, but they are not
# instructions a video model can act on.  Keep them in SHOT_IR / manifests and
# translate them before the final platform prompt is written.
INTERNAL_PERFORMANCE_CHECKLIST = "表演按触发、第一反应、掩饰或策略、身体泄露和决定推进；写清呼吸、承重与重心，只保留当前动作需要的可见信号"


def clean_final_prompt_language(value: object) -> str:
    """Remove workflow labels while preserving the visible, filmable direction.

    This is deliberately a narrow compiler boundary rather than a broad
    censorship pass: asset IDs and camera coverage labels remain available in
    the IR and workbench, but never leak into copyable Seedance/Kling text.
    """
    text = str(value or "")
    text = text.replace(INTERNAL_PERFORMANCE_CHECKLIST, "表演先呈现第一反应，再以自然呼吸和重心变化收住")
    text = re.sub(r"正脸朝\s*CAM-[A-Z]\s*或", "正脸直接朝向摄影机或", text, flags=re.IGNORECASE)
    text = re.sub(r"CAM-[A-Z]\s*[^，,；;。]{0,48}(?=[，,]\s*\d+\s*mm)", "", text, flags=re.IGNORECASE)
    text = re.sub(r"CAM-[A-Z]\s*[，,:：]?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"(?:[A-Z][A-Z0-9_-]*_)?LOOK\s*\d+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"(?:[A-Z][A-Z0-9_-]*_)?STATE[_-]?WET|WET状态", "淋湿状态", text, flags=re.IGNORECASE)
    text = re.sub(r"(?:CHAR|SCENE|PROP|COMP|VOICE)_[A-Za-z0-9_-]+", "", text, flags=re.IGNORECASE)
    text = text.replace("低声说出锁定台词", "低声开口说话")
    text = text.replace("说出锁定台词", "开口说话")
    text = text.replace("低声说完锁定台词", "低声说完这句话")
    text = text.replace("说完锁定台词", "说完这句话")
    text = text.replace("锁定台词", "台词")
    text = re.sub(r"([：:])\s*[，,；;]+\s*", r"\1", text)
    text = re.sub(r"(?<!\d)[，,；;]+\s*(?=\d+\s*mm)", "", text)
    text = re.sub(r"[；;]\s*[；;]+", "；", text)
    text = re.sub(r"。\s*[；;]", "。", text)
    text = re.sub(r"[；;]\s*。", "。", text)
    text = re.sub(r"。\s*。+", "。", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def opening_state_source_label(source: str) -> str:
    return {
        "observed_end_state": "上一条已接受镜头的真实尾态",
        "planned_start_state": "当前规划的开场状态",
        "user_supplied_final_frame": "用户提供的尾帧参考",
        "source_clip": "当前源片段本身",
        "director_inferred_start": "导演根据真实尾态与下一镜任务推演的可见开场",
    }.get(source, "当前已登记开场状态")


def transition_strategy_label(strategy: str) -> str:
    return {
        "sequence_start": "从当前场景的正式开场建立叙事",
        "continuous_action": "连续动作延长",
        "elliptical_cut": "省略切镜，直接进入动作的新阶段",
        "match_action_cut": "动作匹配切镜",
        "reaction_cut": "反应镜头切换",
        "insert_cut": "插入镜头切换",
        "sound_bridge": "声音桥转场",
        "occlusion_transition": "遮挡转场",
        "scene_cut": "场景切换",
        "known_state_bridge": "已知状态桥接",
        "reanchor": "正式资产重新锚定",
    }.get(strategy, "按下一镜叙事任务有意切镜")


CAMERA_PLAN_FIELDS = (
    "camera_decision", "camera_reason", "camera_path", "camera_role", "physical_rig",
    "start_scale", "end_scale", "start_angle", "end_angle", "camera_height", "lens_feel",
    "camera_start", "camera_end", "path_beats", "primary_move", "auxiliary_moves",
    "speed_curve", "focus_plan", "occlusion_plan", "reveal_nodes", "foreground_layers",
    "parallax_source", "motion_energy", "end_composition", "edit_interface", "sound_perspective",
    "camera_complexity_budget",
)


def parse_shot_brief(text: str) -> dict:
    return {
        "duration": extract_line_value(text, ["建议时长", "Duration"]),
        "aspect_ratio": extract_line_value(text, ["画幅", "Aspect ratio"]),
        "scene": extract_line_value(text, ["场景编号", "Scene"]),
        "time_of_day": extract_line_value(text, ["时间段", "Time of day"]),
        "narrative_function": extract_line_value(text, ["叙事功能", "Narrative function"]),
        "emotion_function": extract_line_value(text, ["情绪功能", "Emotional function"]),
        "pov": extract_line_value(text, ["视角立场", "POV"]),
        "shot_size": extract_line_value(text, ["景别", "Shot size"]),
        "composition": extract_line_value(text, ["构图", "Composition"]),
        "camera_movement": extract_line_value(text, ["运镜", "Camera movement"]),
        "camera_path": extract_line_value(text, ["摄影路径", "Camera path"]),
        "camera_decision": extract_line_value(text, ["摄影决策", "Camera decision"]),
        "camera_reason": extract_line_value(text, ["摄影叙事理由", "Camera reason"]),
        "camera_role": extract_line_value(text, ["摄影机角色", "Camera role"]),
        "physical_rig": extract_line_value(text, ["摄影机承载", "Camera rig"]),
        "start_scale": extract_line_value(text, ["起始景别", "Start scale"]),
        "end_scale": extract_line_value(text, ["结束景别", "End scale"]),
        "start_angle": extract_line_value(text, ["起始视角", "Start angle"]),
        "end_angle": extract_line_value(text, ["结束视角", "End angle"]),
        "camera_height": extract_line_value(text, ["机位高度", "Camera height"]),
        "lens_feel": extract_line_value(text, ["焦段感觉", "Lens feel"]),
        "path_beats": split_list_value(extract_line_value(text, ["路径节拍", "Path beats"])),
        "primary_move": extract_line_value(text, ["主运动", "Primary move"]),
        "auxiliary_moves": split_list_value(extract_line_value(text, ["辅助运动", "Auxiliary moves"])),
        "speed_curve": extract_line_value(text, ["速度曲线", "Speed curve"]),
        "focus_plan": extract_line_value(text, ["焦点计划", "Focus plan"]),
        "occlusion_plan": extract_line_value(text, ["遮挡计划", "Occlusion plan"]),
        "reveal_nodes": extract_line_value(text, ["信息揭示节点", "Reveal nodes"]),
        "foreground_layers": extract_line_value(text, ["前景路径", "Foreground layers"]),
        "parallax_source": extract_line_value(text, ["视差来源", "Parallax source"]),
        "motion_energy": extract_line_value(text, ["运动能量", "Motion energy"]),
        "camera_start": extract_line_value(text, ["摄影机起点", "Camera start"]),
        "camera_end": extract_line_value(text, ["摄影机终点", "Camera end"]),
        "end_composition": extract_line_value(text, ["结束构图", "End composition"]),
        "edit_interface": extract_line_value(text, ["剪辑接口", "Edit interface"]),
        "sound_perspective": extract_line_value(text, ["声音透视", "Sound perspective"]),
        "camera_complexity_budget": extract_line_value(text, ["摄影复杂度预算", "Camera complexity budget"]),
        "lighting": extract_line_value(text, ["光线", "Lighting"]),
        "sound": extract_line_value(text, ["声音", "Sound"]),
        "character_state_variants": split_list_value(extract_line_value(text, ["角色状态变体依赖", "Character state variants"])),
        "location_state_variants": split_list_value(extract_line_value(text, ["场景状态变体依赖", "Location state variants"])),
        "prop_state_variants": split_list_value(extract_line_value(text, ["道具状态变体依赖", "Prop state variants"])),
        "composition_keyframes": split_list_value(extract_line_value(text, ["组合关键帧依赖", "Composition keyframes"])),
        "previous_handoff": extract_line_value(text, ["上一镜承接", "Previous shot handoff"]),
        "first_frame_goal": extract_line_value(text, ["首帧目标", "First frame goal"]),
        "last_frame_goal": extract_line_value(text, ["尾帧目标", "Last frame goal"]),
        "next_handoff": extract_line_value(text, ["下一镜交接", "Next shot handoff"]),
    }


def load_sequence_clip(project_dir: Path, clip_id: str) -> dict:
    seq_path = project_dir / "05_runtime" / "sequence_project_state.json"
    if not seq_path.exists():
        return {}
    data = read_json(seq_path)
    for clip in data.get("clips", []):
        if clip.get("clip_id") == clip_id:
            return clip
    return {}


def load_active_contract(project_dir: Path, clip_id: str) -> dict:
    path = project_dir / "05_runtime" / "clip_contract.json"
    if not path.exists():
        return {}
    data = read_json(path)
    return data if data.get("clip_id") == clip_id else {}


def load_active_prompt_spec(project_dir: Path, clip_id: str) -> dict:
    path = project_dir / "05_runtime" / "prompt_spec.json"
    if not path.exists():
        return {}
    data = read_json(path)
    return data if data.get("clip_id") == clip_id else {}


def load_asset_registry(project_dir: Path) -> dict[str, str]:
    path = project_dir / "01_assets" / "asset_library_manifest.json"
    if not path.exists():
        return {}
    try:
        data = read_json(path)
    except (OSError, json.JSONDecodeError):
        return {}
    registry = {}
    for key in ("characters", "locations", "props", "color_palettes", "composition_keyframes"):
        for item in data.get(key, []):
            if not isinstance(item, dict):
                continue
            asset_id = str(item.get("asset_id") or item.get("id") or "").strip()
            name = str(item.get("name") or item.get("display_name") or "").strip()
            if asset_id:
                registry[asset_id] = name or asset_id
    return registry


def voice_delivery_from_profile(voice: dict) -> str:
    """Translate an approved Voice Bible entry into prompt-safe natural language."""
    profile = voice.get("voice_profile", {}) if isinstance(voice, dict) else {}
    if not isinstance(profile, dict):
        return ""
    values = [
        meaningful_text(profile.get(key))
        for key in ("vocal_texture", "pitch_range", "resonance", "pace", "breath", "articulation", "stress_habit", "pause_habit", "ending_behavior", "emotional_baseline")
    ]
    return "，".join(value for value in values if value)


def load_audio_layers(project_dir: Path, shot_id: str) -> dict[str, list]:
    path = project_dir / "03_audio" / "audio_manifest.json"
    layers = normalize_sound_layers({})
    if not path.exists():
        return layers
    try:
        data = read_json(path)
    except (OSError, json.JSONDecodeError):
        return layers
    voice_catalog, _ = load_voice_catalog(project_dir)
    for item in data.get("items", []):
        if not isinstance(item, dict):
            continue
        used_in = item.get("used_in", [])
        if used_in and shot_id not in used_in:
            continue
        layer = str(item.get("layer") or item.get("audio_type") or "").strip()
        if layer not in layers:
            continue
        content = str(item.get("content") or item.get("description") or "").strip()
        if not content:
            continue
        if layer in {"dialogue", "voiceover"}:
            voice_id = str(item.get("voice_id") or item.get("voice_lock") or "").strip()
            delivery = str(item.get("delivery") or "").strip()
            voice = voice_catalog.get(voice_id, {})
            if not delivery and voice and approved_voice(voice):
                delivery = voice_delivery_from_profile(voice)
            # Legacy voice_lock values are often internal IDs. They must not
            # leak into a natural-language platform prompt as fake direction.
            if not delivery and voice_id and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", voice_id):
                delivery = ""
            layers[layer].append(
                {
                    "text": content,
                    "speaker": str(item.get("speaker", "")).strip(),
                    "delivery": delivery,
                    "mouth_visibility": str(item.get("mouth_visibility", "visible")).strip(),
                    "voice_id": voice_id,
                    "audio_id": str(item.get("audio_id", "")).strip(),
                    "reference_dimensions": item.get("reference_dimensions", []),
                }
            )
        else:
            layers[layer].append(content)
    return layers


def normalize_reference_bindings(raw_bindings: object) -> dict[str, dict[str, str]]:
    """Map internal asset IDs to the user's real upload references.

    Internal IDs never belong in a final Seedance prompt. When a project has
    uploaded assets, a binding translates an internal ID into @图片N, @视频N or
    @音频N plus the narrow attribute it is allowed to control.
    """
    bindings: dict[str, dict[str, str]] = {}
    if not isinstance(raw_bindings, list):
        return bindings
    for item in raw_bindings:
        if not isinstance(item, dict):
            continue
        asset_id = str(item.get("asset_id", "")).strip().lstrip("@")
        upload_ref = str(item.get("upload_ref", "")).strip()
        authority = str(item.get("authority", "")).strip()
        # A single logical asset may have more than one approved file (for
        # example a character identity board, a look board and a wet-state
        # board).  Keep the concrete, human-readable source name with the
        # binding so the final prompt says exactly what the user uploaded.
        resource_path = str(item.get("asset_path") or item.get("source_path") or item.get("path") or "").strip()
        display_name = str(item.get("display_name") or item.get("resource_name") or "").strip()
        definition_mode = str(item.get("definition_mode") or "").strip()
        if not display_name and resource_path:
            display_name = Path(resource_path).stem
        if asset_id and upload_ref:
            bindings[asset_id] = {
                "upload_ref": upload_ref,
                "authority": authority,
                "display_name": display_name,
                "definition_mode": definition_mode,
            }
    return bindings


UPLOAD_REF_RE = re.compile(r"^@(图片|视频|音频)([1-9]\d*)$")
UPLOAD_KIND_MAP = {"图片": "image", "视频": "video", "音频": "audio"}
INTERNAL_ID_RE = re.compile(r"^(?:char|scene|prop|product|palette|style|audio|comp|skill)[-_]", re.I)
SEEDANCE_TASK_TYPES = {"MULTIMODAL_REFERENCE", "VIDEO_EDIT", "EXTEND", "COMBINE", "TRACK_COMPLETION", "LONG_TAKE"}
AUDIO_REFERENCE_DIMENSIONS = {"voice_timbre", "dialogue_rhythm", "music_beat", "foley", "ambience"}


def normalize_uploaded_references(raw_references: object) -> dict[str, dict]:
    registry: dict[str, dict] = {}
    if not isinstance(raw_references, list):
        return registry
    for item in raw_references:
        if not isinstance(item, dict):
            raise ValueError("uploaded_references entries must be objects")
        upload_ref = str(item.get("upload_ref", "")).strip()
        match = UPLOAD_REF_RE.fullmatch(upload_ref)
        if not match:
            raise ValueError(f"invalid Seedance upload reference: {upload_ref or '<empty>'}")
        declared_kind = str(item.get("kind", "")).strip().lower()
        actual_kind = UPLOAD_KIND_MAP[match.group(1)]
        if declared_kind and declared_kind != actual_kind:
            raise ValueError(f"upload reference kind mismatch: {upload_ref} is {actual_kind}, not {declared_kind}")
        if upload_ref in registry:
            raise ValueError(f"duplicate Seedance upload reference: {upload_ref}")
        # A workbench reference can be either already attached in the target
        # platform or deliberately staged from a real local asset.  The latter
        # still receives an @图片N slot so the user can drag the exact same
        # ordered files into Seedance before pasting the compiled text.
        if item.get("confirmed_uploaded") is not True and item.get("staged_for_upload") is not True:
            raise ValueError(f"upload reference is not confirmed_uploaded or staged_for_upload: {upload_ref}")
        registry[upload_ref] = {**item, "kind": actual_kind, "upload_ref": upload_ref}
    return registry


def validate_reference_bindings(bindings: dict[str, dict[str, str]], uploaded: dict[str, dict]) -> None:
    for asset_id, binding in bindings.items():
        upload_ref = binding["upload_ref"]
        if not UPLOAD_REF_RE.fullmatch(upload_ref):
            raise ValueError(f"invalid upload_ref for {asset_id}: {upload_ref}")
        if upload_ref not in uploaded:
            raise ValueError(f"unregistered upload_ref for {asset_id}: {upload_ref}")


def safe_asset_label(asset_id: str, registry: dict[str, str]) -> str:
    label = str(registry.get(asset_id, "")).strip()
    if label:
        return label
    return "" if INTERNAL_ID_RE.match(asset_id) else asset_id


def binding_label(asset_id: str, registry: dict[str, str], bindings: dict[str, dict[str, str]]) -> str:
    binding = bindings.get(asset_id, {})
    return str(binding.get("display_name") or safe_asset_label(asset_id, registry)).strip()


def format_asset_refs(asset_ids: list[str], registry: dict[str, str], bindings: dict[str, dict[str, str]]) -> list[str]:
    """Return stable entity names for use after the reference-definition block.

    Real ``@图片N``/``@视频N``/``@音频N`` tokens belong in the initial
    task route and binding sentences.  Once a source has been defined as a
    character, scene, prop or sound role, the shot timeline should use that
    stable name instead of repeatedly re-invoking the upload token.  Repeating
    the token inside every shot adds noise and can make a narrow composition
    reference look like a new subject instruction.
    """
    formatted = []
    for asset_id in asset_ids:
        clean_id = str(asset_id).strip().lstrip("@")
        if not clean_id:
            continue
        # Prefer the entity name defined in the project registry (林岚、顾远、
        # 深夜小咖啡馆) over the uploaded filename (林岚_当前妆造四视图).
        # The filename remains visible in the binding block for the human who
        # needs to attach the exact local file.
        label = safe_asset_label(clean_id, registry) or binding_label(clean_id, registry, bindings)
        if not label:
            continue
        formatted.append(label)
    return list(dict.fromkeys(formatted))


def format_reference_authorities(bindings: dict[str, dict[str, str]]) -> str:
    parts = []
    for binding in bindings.values():
        authority = binding["authority"] or "已点名的身份、状态、空间、动作、运镜或声音属性"
        parts.append(f"{binding['upload_ref']}只参考{authority}")
    return "；".join(dict.fromkeys(parts))


def normalize_reference_dimension_map(raw_map: object, uploaded: dict[str, dict]) -> dict[str, list[str]]:
    if raw_map is None:
        return {}
    if not isinstance(raw_map, dict):
        raise ValueError("reference_dimension_map must be an object")
    normalized: dict[str, list[str]] = {}
    for upload_ref, raw_dimensions in raw_map.items():
        ref = str(upload_ref).strip()
        if ref not in uploaded:
            raise ValueError(f"reference_dimension_map uses unregistered upload reference: {ref}")
        values = raw_dimensions if isinstance(raw_dimensions, list) else [raw_dimensions]
        dimensions = [str(value).strip() for value in values if str(value).strip()]
        if uploaded[ref]["kind"] == "audio":
            invalid = [value for value in dimensions if value not in AUDIO_REFERENCE_DIMENSIONS]
            if invalid:
                raise ValueError(f"unsupported audio reference dimension for {ref}: {', '.join(invalid)}")
            if not dimensions:
                raise ValueError(f"audio reference requires dimensions: {ref}")
        normalized[ref] = list(dict.fromkeys(dimensions))
    return normalized


def format_reference_definitions(
    bindings: dict[str, dict[str, str]],
    registry: dict[str, str],
    uploaded: dict[str, dict],
    dimension_map: dict[str, list[str]],
) -> str:
    """Compile real upload bindings into the official subject-definition sentence."""
    lines = []
    for asset_id, binding in bindings.items():
        reference_label = binding_label(asset_id, registry, bindings)
        subject_label = safe_asset_label(asset_id, registry)
        if not reference_label or not subject_label:
            raise ValueError(f"reference binding asset is not registered: {asset_id}")
        authority = binding["authority"] or "已点名的稳定身份、外观或空间特征"
        # Composition and palette images are evidence for a narrow visual
        # decision, not subjects.  Defining them as a new "CAM-A" or similar
        # entity leaks production labels into the final prompt.
        definition_mode = str(binding.get("definition_mode") or "").strip()
        if definition_mode == "reference_only":
            lines.append(f"{binding['upload_ref']}（{reference_label}）只参考{authority}。")
        elif definition_mode == "field_verified_four_view":
            lines.append(
                f"参考{binding['upload_ref']}（{reference_label}）中的{subject_label}同一角色设计，"
                f"提取其{authority}，定义为{subject_label}；只提取单一角色设计，"
                "不生成四视图、拼贴或重复人物。"
            )
        else:
            lines.append(f"将{binding['upload_ref']}（{reference_label}）中的{authority}定义为{subject_label}。")
    for upload_ref, dimensions in dimension_map.items():
        if uploaded[upload_ref]["kind"] != "audio":
            continue
        translated = {
            "voice_timbre": "音色",
            "dialogue_rhythm": "对白节奏",
            "music_beat": "音乐节拍",
            "foley": "动作音效",
            "ambience": "环境声",
        }
        lines.append(f"参考{upload_ref}中的{'、'.join(translated[item] for item in dimensions)}，只用于本段已点名的声音维度。")
    return "\n".join(dict.fromkeys(lines))


def resolve_seedance_task_type(prompt_context: dict) -> str:
    explicit = str(prompt_context.get("seedance_task_type") or "").strip().upper()
    if explicit:
        if explicit not in SEEDANCE_TASK_TYPES:
            raise ValueError(f"unsupported seedance_task_type: {explicit}")
        return explicit
    mode = str(prompt_context.get("generation_mode") or "text_to_video").strip().lower()
    if mode in {"video_edit", "edit"}:
        return "VIDEO_EDIT"
    if mode in {"extend", "continuation", "extend_forward", "extend_backward"}:
        return "EXTEND"
    if mode in {"combination", "combine"}:
        return "COMBINE"
    if mode in {"track_completion", "track_complete"}:
        return "TRACK_COMPLETION"
    if mode in {"long_take", "one_take", "one_shot"}:
        return "LONG_TAKE"
    return "MULTIMODAL_REFERENCE"


def resolve_output_mode(prompt_spec: dict, brief: dict, runtime_clip: dict, contract: dict) -> str:
    requested = str(
        prompt_spec.get("output_mode")
        or runtime_clip.get("prompt_output_mode")
        or contract.get("prompt_output_mode")
        or "AUTO"
    ).strip().upper()
    if requested in {"GENERAL", "HUMAN_FINE"}:
        return requested
    evidence = " ".join(str(value) for value in brief.values() if isinstance(value, str))
    live_action_markers = ("真人", "实拍", "真人电影", "真人短剧", "真人演员")
    return "HUMAN_FINE" if any(marker in evidence for marker in live_action_markers) else "GENERAL"


def format_seedance_sound(sound: str) -> str:
    sound = trim_terminal_punctuation(sound)
    if not sound:
        return ""
    if any(marker in sound for marker in ("<", ">", "（", "）", "{", "}", "【", "】")):
        return sound
    return f"<{sound}>"


def normalize_sound_layers(raw_layers: object, fallback_sound: str = "") -> dict[str, list]:
    layers = {key: [] for key in ("dialogue", "voiceover", "foley", "atmos", "music", "vfx", "subtitles")}
    if isinstance(raw_layers, dict):
        for key in layers:
            value = raw_layers.get(key, [])
            layers[key] = value if isinstance(value, list) else ([value] if value else [])
    if not any(layers.values()) and fallback_sound.strip():
        layers["atmos"] = [fallback_sound.strip()]
    return layers


def sound_item_text(item: object) -> str:
    if isinstance(item, dict):
        return str(item.get("text") or item.get("description") or "").strip()
    return str(item).strip()


def format_typed_sound(layers: dict[str, list]) -> str:
    parts: list[str] = []
    for key in ("dialogue", "voiceover"):
        for item in layers.get(key, []):
            if isinstance(item, dict):
                text = sound_item_text(item)
                if not text:
                    continue
                speaker = str(item.get("speaker", "")).strip()
                delivery = str(item.get("delivery", "")).strip()
                visibility = str(item.get("mouth_visibility", "visible")).strip()
                prefix = f"{speaker}" if speaker else "说话人"
                if key == "voiceover" or visibility in {"offscreen", "hidden", "back_facing", "masked", "far"}:
                    prefix += "以画外或不可见口型方式"
                elif delivery:
                    prefix += f"以{delivery}的语气"
                parts.append(f"{prefix}说{{{text}}}")
            else:
                text = sound_item_text(item)
                if text:
                    parts.append(f"{{{text}}}")
    for key in ("foley", "atmos", "vfx"):
        for item in layers.get(key, []):
            text = sound_item_text(item)
            if text:
                parts.append(f"<{text}>")
    for item in layers.get("music", []):
        text = sound_item_text(item)
        if text:
            parts.append(f"（{text}）")
    for item in layers.get("subtitles", []):
        text = sound_item_text(item)
        if text:
            parts.append(f"【{text}】")
    return " ".join(parts)


def resolve_shot_plan(prompt_context: dict, visible_opening_state: str, narrative_job: str, felt_intent: str, last_goal: str) -> list[dict]:
    raw_plan = prompt_context.get("shot_plan", [])
    if isinstance(raw_plan, list) and raw_plan:
        plan = []
        for index, item in enumerate(raw_plan, start=1):
            if isinstance(item, str):
                plan.append({"shot_number": index, "action": item})
            elif isinstance(item, dict):
                plan.append({**item, "shot_number": int(item.get("shot_number") or index)})
        return plan
    return [{
        "shot_number": 1,
        "opening_state": visible_opening_state,
        "action": narrative_job,
        "performance": felt_intent,
        "end_state": last_goal,
    }]


def camera_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [trim_terminal_punctuation(str(item)) for item in value if str(item).strip()]
    if isinstance(value, str):
        return [trim_terminal_punctuation(item) for item in re.split(r"[；;\n]+", value) if item.strip()]
    return []


def autonomous_camera_path(item: dict, narrative_job: str = "") -> str:
    """Choose a restrained, reachable path only when no authored path exists.

    The compiler never treats an arbitrary complex move as a default. It uses the
    shot's information and action load to choose a readable path with a stable
    ending, leaving detailed authored paths untouched.
    """
    purpose = " ".join(str(item.get(key, "")) for key in (
        "story_function", "shot_purpose", "action", "performance", "emotion_curve", "information_state",
    )) + " " + narrative_job
    action_load = str(item.get("action_load", "")).lower()
    model_load = str(item.get("model_load", "")).lower()
    shot_size = trim_terminal_punctuation(str(item.get("shot_size", ""))) or "当前叙事所需景别"
    composition = trim_terminal_punctuation(str(item.get("composition", "")))
    end_state = trim_terminal_punctuation(str(item.get("end_state", "")))
    high_load = any(marker in purpose for marker in ("打斗", "追逐", "奔跑", "撞击", "多人", "爆炸", "流体", "法术", "高速")) or action_load in {"high", "heavy", "高"} or model_load in {"high", "heavy", "高"}
    reveal = any(marker in purpose for marker in ("发现", "揭示", "认出", "看见", "进入", "出现", "证据", "真相"))
    emotional = any(marker in purpose for marker in ("犹豫", "决定", "确认", "释然", "失落", "压迫", "靠近", "恐惧"))
    start = f"以{shot_size}建立当前可读构图"
    if composition:
        start += f"，{composition}"
    if high_load:
        path = "沿主体已有动作方向做短距离稳定跟随，关键接触或动作结果出现后立即减速回锁主体"
    elif reveal:
        path = "从当前视觉中心短距离横移或后撤，让新的空间、人物或关键信息进入画面；揭示完成后减速锁住新的视觉中心"
    elif emotional:
        path = "保持稳定观察，在第一反应出现后极缓慢靠近；人物作出决定时停止移动并保留反应停顿"
    else:
        path = "保持稳定观察，只在主体改变位置或画面重心时做短距离构图修正，随后回锁主体"
    ending = f"结束时{end_state}" if end_state else "结束时形成可读的稳定构图"
    return f"{start}；{path}；{ending}"


def compile_camera_path(item: dict, narrative_job: str = "", fallback: str = "") -> str:
    """Translate camera-plan fields into Seedance-readable, time-ordered prose."""
    authored_path = trim_terminal_punctuation(str(item.get("camera_path", "")))
    if authored_path:
        return clean_final_prompt_language(authored_path)
    structured_keys = (
        "start_scale", "end_scale", "start_angle", "end_angle", "camera_height", "lens_feel",
        "camera_start", "camera_end", "primary_move", "auxiliary_moves", "speed_curve", "focus_plan",
        "occlusion_plan", "reveal_nodes", "end_composition", "edit_interface", "sound_perspective",
        "camera_role", "physical_rig", "path_beats", "foreground_layers", "parallax_source", "motion_energy",
    )
    has_structured_path = any(str(item.get(key, "")).strip() for key in structured_keys)
    if not has_structured_path:
        authored_camera = trim_terminal_punctuation(str(item.get("camera", "")))
        movement = trim_terminal_punctuation(str(item.get("camera_movement", "")))
        if authored_camera or movement or fallback:
            return clean_final_prompt_language("；".join(part for part in (authored_camera, movement, fallback) if part))
        return autonomous_camera_path(item, narrative_job)

    start_bits = [
        trim_terminal_punctuation(str(item.get("start_scale", ""))),
        trim_terminal_punctuation(str(item.get("start_angle", ""))),
        trim_terminal_punctuation(str(item.get("camera_height", ""))),
        trim_terminal_punctuation(str(item.get("lens_feel", ""))),
        trim_terminal_punctuation(str(item.get("camera_start", ""))),
    ]
    start = "，".join(bit for bit in start_bits if bit)
    camera_role = trim_terminal_punctuation(str(item.get("camera_role", "")))
    physical_rig = trim_terminal_punctuation(str(item.get("physical_rig", "")))
    path_beats = camera_list(item.get("path_beats"))[:4]
    foreground_layers = trim_terminal_punctuation(str(item.get("foreground_layers", "")))
    parallax_source = trim_terminal_punctuation(str(item.get("parallax_source", "")))
    motion_energy = trim_terminal_punctuation(str(item.get("motion_energy", "")))
    primary = trim_terminal_punctuation(str(item.get("primary_move", "")))
    auxiliary = camera_list(item.get("auxiliary_moves"))[:2]
    speed = trim_terminal_punctuation(str(item.get("speed_curve", "")))
    reveal = trim_terminal_punctuation(str(item.get("reveal_nodes", "")))
    focus = trim_terminal_punctuation(str(item.get("focus_plan", "")))
    occlusion = trim_terminal_punctuation(str(item.get("occlusion_plan", "")))
    end_bits = [
        trim_terminal_punctuation(str(item.get("camera_end", ""))),
        trim_terminal_punctuation(str(item.get("end_scale", ""))),
        trim_terminal_punctuation(str(item.get("end_angle", ""))),
        trim_terminal_punctuation(str(item.get("end_composition", ""))),
    ]
    edit_interface = trim_terminal_punctuation(str(item.get("edit_interface", "")))
    sound_perspective = trim_terminal_punctuation(str(item.get("sound_perspective", "")))
    parts = []
    if camera_role:
        parts.append(f"摄影机以{camera_role}的观察立场进入")
    if physical_rig:
        parts.append(f"镜头承载为{physical_rig}")
    if start:
        parts.append(f"开场{start}")
    if path_beats:
        parts.append(f"路径先后经过{'，再经过'.join(path_beats)}")
    if primary:
        parts.append(f"主路径{primary}")
    if auxiliary:
        parts.append(f"随后{'，再'.join(auxiliary)}")
    if speed:
        parts.append(f"速度{speed}")
    if reveal:
        parts.append(f"在{reveal}时完成信息揭示")
    if focus:
        parts.append(f"焦点{focus}")
    if occlusion:
        parts.append(f"前景遮挡{occlusion}")
    if foreground_layers:
        parts.append(f"前景层次{foreground_layers}")
    if parallax_source:
        parts.append(f"利用{parallax_source}形成可读视差")
    if motion_energy:
        parts.append(f"运动能量{motion_energy}")
    if any(end_bits):
        parts.append(f"最后{'，'.join(bit for bit in end_bits if bit)}")
    if edit_interface:
        parts.append(edit_interface)
    if sound_perspective:
        parts.append(f"声音透视{sound_perspective}")
    return clean_final_prompt_language("；".join(parts) or autonomous_camera_path(item, narrative_job))


def format_shot_plan(plan: list[dict], default_performance: str, default_sound: str) -> str:
    lines: list[str] = []
    default_performance = trim_terminal_punctuation(default_performance)
    for index, item in enumerate(plan, start=1):
        number = int(item.get("shot_number") or index)
        purpose = trim_terminal_punctuation(str(item.get("shot_purpose", "")))
        priority = trim_terminal_punctuation(str(item.get("subject_priority", "")))
        shot_size = trim_terminal_punctuation(str(item.get("shot_size", "")))
        camera_angle = trim_terminal_punctuation(str(item.get("camera_angle", "")))
        composition = trim_terminal_punctuation(str(item.get("composition", "")))
        opening = trim_terminal_punctuation(str(item.get("opening_state", "")))
        action = trim_terminal_punctuation(str(item.get("action", "")))
        performance = trim_terminal_punctuation(str(item.get("performance", "")))
        physics = trim_terminal_punctuation(str(item.get("physics", "")))
        contact = trim_terminal_punctuation(str(item.get("contact_relationship", "")))
        spatial = trim_terminal_punctuation(str(item.get("spatial_relationship", "")))
        continuity = trim_terminal_punctuation(str(item.get("continuity_requirements", "")))
        constraints = trim_terminal_punctuation(str(item.get("generation_constraints", "")))
        end_state = trim_terminal_punctuation(str(item.get("end_state", "")))
        typed_sound = format_typed_sound(normalize_sound_layers(item.get("sound_layers", {})))
        camera_path = compile_camera_path(item, action or purpose)
        # A concrete acting note replaces the default.  A mood-only label
        # still needs one short, filmable performance instruction.
        performance_is_concrete = any(marker in performance for marker in ("视线", "眼", "呼吸", "手", "指", "肩", "下颌", "嘴", "重心", "停顿", "表情", "抬", "垂"))
        performance_text = performance if performance_is_concrete else "。".join(part for part in (performance, default_performance) if part)
        body = "。".join(part for part in (f"镜头目的为{purpose}" if purpose else "", f"主体优先级为{priority}" if priority else "", shot_size, camera_angle, composition, camera_path, f"开场可见{opening}" if opening else "", action, performance_text, physics, contact, spatial, continuity, constraints, f"动作结束在{end_state}" if end_state else "") if part)
        sound = " ".join(part for part in (typed_sound, trim_terminal_punctuation(str(item.get("sound_design", ""))), default_sound if index == 1 and not typed_sound else "") if part)
        lines.append(clean_final_prompt_language(f"镜头{number}：{body}。{(' ' + sound) if sound else ''}"))
    return "\n\n".join(lines)


def task_route_sentence(prompt_context: dict, uploaded: dict[str, dict], narrative_job: str) -> str:
    mode = str(prompt_context.get("generation_mode") or "text_to_video").strip().lower()
    target_ref = str(prompt_context.get("target_video_ref") or "").strip()
    reference_refs = [str(ref).strip() for ref in prompt_context.get("reference_refs", []) if str(ref).strip()]
    for ref in ([target_ref] if target_ref else []) + reference_refs:
        if ref not in uploaded:
            raise ValueError(f"task route uses unregistered upload reference: {ref}")
    if mode in {"video_edit", "edit"}:
        if not target_ref or uploaded[target_ref]["kind"] != "video":
            raise ValueError("video_edit requires a registered target_video_ref of kind video")
        return f"严格编辑{target_ref}，将指定内容修改为{narrative_job}，未提及的人物、动作、场景、构图与声音保持不变。"
    if mode in {"extend", "continuation", "extend_forward", "extend_backward"}:
        if not target_ref or uploaded[target_ref]["kind"] != "video":
            raise ValueError("extend requires a registered target_video_ref of kind video")
        direction = "向前" if mode == "extend_backward" else "向后"
        return f"{direction}延长{target_ref}，生成{narrative_job}。"
    if mode in {"action_reference", "motion_reference"}:
        refs = [ref for ref in reference_refs if uploaded[ref]["kind"] == "video"]
        if not refs:
            raise ValueError("action_reference requires a registered video reference")
        return f"参考{refs[0]}中的动作路径、重心变化、接触顺序和节奏，生成{narrative_job}，不继承人物身份、服装、场景和未点名运镜。"
    if mode in {"camera_reference", "camera_control"}:
        refs = [ref for ref in reference_refs if uploaded[ref]["kind"] == "video"]
        if not refs:
            raise ValueError("camera_reference requires a registered video reference")
        return f"参考{refs[0]}中的构图、摄影机路径、速度、停顿和切点，生成{narrative_job}，不继承人物身份、服装和场景。"
    if mode == "audio_reference":
        refs = [ref for ref in reference_refs if uploaded[ref]["kind"] == "audio"]
        if not refs:
            raise ValueError("audio_reference requires a registered audio reference")
        return f"参考{refs[0]}中的音色、语气、语速、重音、停顿和尾音，生成{narrative_job}，不继承原台词内容。"
    if mode == "combination":
        if not target_ref or uploaded[target_ref]["kind"] != "video":
            raise ValueError("combination requires a registered target video")
        refs = "、".join(reference_refs)
        return f"参考{refs}中已点名的属性，严格编辑{target_ref}，完成{narrative_job}，未提及内容保持不变。"
    if mode in {"track_completion", "track_complete"}:
        video_refs = [ref for ref in reference_refs if uploaded[ref]["kind"] == "video"]
        if len(video_refs) < 2:
            raise ValueError("track_completion requires two registered video references")
        return f"{video_refs[0]} + 按当前镜头计划生成的过渡画面 + 接{video_refs[1]}，补齐{narrative_job}。"
    if reference_refs:
        return f"参考{'、'.join(reference_refs)}中已点名的属性，{'完成' if not narrative_job.startswith('完成') else ''}{narrative_job}。"
    return f"{'完成' if not narrative_job.startswith('完成') else ''}{narrative_job}。"


def resolve_state_dependencies(brief: dict, manifest_inputs: dict, runtime_clip: dict, contract: dict, prompt_spec: dict) -> tuple[list[str], list[str], list[str], list[str]]:
    runtime_state = runtime_clip.get("state_variant_dependencies", {})
    contract_state = contract.get("state_variant_dependencies", {})
    prompt_state = prompt_spec.get("state_variant_dependencies", {})
    character_states = (
        manifest_inputs.get("character_state_variants", [])
        or runtime_state.get("character_state_variants")
        or contract_state.get("character_state_variants")
        or prompt_state.get("character_state_variants")
        or brief["character_state_variants"]
        or manifest_inputs.get("character_state_variants", [])
    )
    location_states = (
        manifest_inputs.get("location_state_variants", [])
        or runtime_state.get("location_state_variants")
        or contract_state.get("location_state_variants")
        or prompt_state.get("location_state_variants")
        or brief["location_state_variants"]
        or manifest_inputs.get("location_state_variants", [])
    )
    prop_states = (
        manifest_inputs.get("prop_state_variants", [])
        or runtime_state.get("prop_state_variants")
        or contract_state.get("prop_state_variants")
        or prompt_state.get("prop_state_variants")
        or brief["prop_state_variants"]
        or manifest_inputs.get("prop_state_variants", [])
    )
    # The shot manifest is the current production decision. Runtime records
    # are historical snapshots and must not revive a removed composition.
    compositions = (
        manifest_inputs.get("composition_keyframes", [])
        or runtime_clip.get("composition_keyframe_dependencies")
        or contract.get("composition_keyframe_dependencies")
        or prompt_spec.get("composition_keyframe_dependencies")
        or brief["composition_keyframes"]
        or manifest_inputs.get("composition_keyframes", [])
    )
    return character_states, location_states, prop_states, compositions


def resolve_prompt_context(brief: dict, runtime_clip: dict, contract: dict, prompt_spec: dict) -> dict:
    planned_start_state = runtime_clip.get("planned_start_state") or contract.get("planned_start_state", {})
    planned_end_state = runtime_clip.get("planned_end_state") or contract.get("planned_end_state", {})
    return {
        "opening_state_source": pick_first(prompt_spec.get("opening_state_source", ""), "planned_start_state"),
        "sequence_relation": pick_first(prompt_spec.get("sequence_relation", ""), "standalone"),
        "transition_strategy": pick_first(prompt_spec.get("transition_strategy", ""), runtime_clip.get("transition_strategy", ""), contract.get("transition_strategy", ""), "elliptical_cut"),
        "transition_reason": pick_first(prompt_spec.get("transition_reason", ""), runtime_clip.get("transition_reason", ""), contract.get("transition_reason", "")),
        "continuity_source_state": prompt_spec.get("continuity_source_state", {}) or runtime_clip.get("continuity_source_state", {}) or contract.get("continuity_source_state", {}),
        "narrative_job": pick_first(prompt_spec.get("current_clip_action", ""), runtime_clip.get("narrative_job", ""), contract.get("narrative_job", ""), brief["narrative_function"]),
        "felt_intent": pick_first(runtime_clip.get("felt_intent", ""), contract.get("felt_intent", ""), brief["emotion_function"]),
        "endpoint": pick_first(prompt_spec.get("endpoint", ""), runtime_clip.get("last_frame_goal", ""), contract.get("last_frame_goal", ""), brief["last_frame_goal"]),
        "first_frame_goal": pick_first(runtime_clip.get("first_frame_goal", ""), contract.get("first_frame_goal", ""), prompt_spec.get("first_frame_goal", ""), brief["first_frame_goal"]),
        "last_frame_goal": pick_first(runtime_clip.get("last_frame_goal", ""), contract.get("last_frame_goal", ""), prompt_spec.get("last_frame_goal", ""), brief["last_frame_goal"]),
        "handoff_note": pick_first(runtime_clip.get("continuity_handoff_note", ""), contract.get("continuity_handoff_note", ""), prompt_spec.get("continuity_handoff_note", ""), brief["next_handoff"]),
        "planned_start_state": planned_start_state,
        "planned_end_state": planned_end_state,
        "completed_exclusions": prompt_spec.get("completed_beat_exclusions", []) or contract.get("already_happened", []) or runtime_clip.get("already_happened", []),
        "future_exclusions": prompt_spec.get("reserved_future_exclusions", []) or contract.get("reserved_for_later", []) or runtime_clip.get("reserved_for_later", []),
        "output_mode": resolve_output_mode(prompt_spec, brief, runtime_clip, contract),
        "shot_skeleton_source": pick_first(prompt_spec.get("shot_skeleton_source", ""), "EXISTING_STORYBOARD"),
        "generation_mode": pick_first(prompt_spec.get("generation_mode", ""), contract.get("generation_mode", ""), runtime_clip.get("generation_mode", ""), "text_to_video"),
        "seedance_task_type": pick_first(prompt_spec.get("seedance_task_type", ""), contract.get("seedance_task_type", ""), runtime_clip.get("seedance_task_type", "")),
        "target_video_ref": pick_first(prompt_spec.get("target_video_ref", ""), contract.get("target_video_ref", ""), runtime_clip.get("target_video_ref", "")),
        "reference_refs": prompt_spec.get("reference_refs", []) or contract.get("reference_refs", []) or runtime_clip.get("reference_refs", []),
        "reference_dimension_map": prompt_spec.get("reference_dimension_map", {}) or contract.get("reference_dimension_map", {}) or runtime_clip.get("reference_dimension_map", {}),
        "shot_plan": prompt_spec.get("shot_plan", []) or contract.get("shot_plan", []) or runtime_clip.get("shot_plan", []),
        "sound_layers": prompt_spec.get("sound_layers", {}) or contract.get("sound_layers", {}) or runtime_clip.get("sound_layers", {}),
    }


def load_shot_ir(shot_dir: Path, shot_manifest: dict) -> dict:
    relative_path = str(shot_manifest.get("inputs", {}).get("shot_ir") or "shot_ir.json").strip()
    if not relative_path:
        return {}
    path = (shot_dir / relative_path).resolve()
    try:
        path.relative_to(shot_dir.resolve())
    except ValueError as exc:
        raise ValueError(f"shot IR escapes shot directory: {relative_path}") from exc
    if not path.exists():
        return {}
    try:
        data = read_json(path)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def text_list(values: object) -> list[str]:
    if not isinstance(values, list):
        return []
    return [meaningful_text(value) for value in values if meaningful_text(value)]


def merge_shot_ir(brief: dict, prompt_context: dict, shot_ir: dict) -> tuple[dict, dict]:
    """Apply structured, shot-local decisions before autonomous fallbacks.

    SHOT_IR is a shared handoff, not another prompt schema. Only natural,
    approved production decisions are translated into existing compiler inputs.
    Empty fields never overwrite a more specific storyboard or runtime value.
    """
    if not isinstance(shot_ir, dict) or str(shot_ir.get("status", "draft")).lower() not in {"ai_reviewed", "approved", "locked"}:
        return brief, prompt_context
    result_brief = dict(brief)
    result_context = dict(prompt_context)
    director = shot_ir.get("director", {}) if isinstance(shot_ir.get("director"), dict) else {}
    performance = shot_ir.get("performance", {}) if isinstance(shot_ir.get("performance"), dict) else {}
    blocking = shot_ir.get("blocking", {}) if isinstance(shot_ir.get("blocking"), dict) else {}
    camera = shot_ir.get("camera", {}) if isinstance(shot_ir.get("camera"), dict) else {}
    sound = shot_ir.get("sound", {}) if isinstance(shot_ir.get("sound"), dict) else {}
    action = shot_ir.get("action_and_vfx", {}) if isinstance(shot_ir.get("action_and_vfx"), dict) else {}
    art = shot_ir.get("art_direction", {}) if isinstance(shot_ir.get("art_direction"), dict) else {}
    constraints = shot_ir.get("constraints", {}) if isinstance(shot_ir.get("constraints"), dict) else {}

    for brief_key, section, ir_key in (
        ("duration", director, "suggested_duration"),
        ("narrative_function", director, "narrative_job"),
        ("emotion_function", director, "felt_intent"),
        ("lighting", art, "lighting_state"),
        ("sound", sound, "summary"),
    ):
        if not meaningful_text(result_brief.get(brief_key)) and meaningful_text(section.get(ir_key)):
            result_brief[brief_key] = meaningful_text(section.get(ir_key))
    # A multi-shot SHOT_IR may describe the whole editing design. It must not
    # be copied into every internal shot as though it were a single camera
    # path. Only use its global camera path when no shot plan already exists.
    if not result_context.get("shot_plan"):
        for key in CAMERA_PLAN_FIELDS:
            ir_key = "complexity_budget" if key == "camera_complexity_budget" else key
            if not result_brief.get(key) and camera.get(ir_key):
                result_brief[key] = camera[ir_key]

    for context_key, section, ir_key in (
        ("narrative_job", director, "narrative_job"),
        ("felt_intent", director, "felt_intent"),
        ("first_frame_goal", blocking, "visible_opening_state"),
        ("last_frame_goal", blocking, "end_state"),
    ):
        if not meaningful_text(result_context.get(context_key)) and meaningful_text(section.get(ir_key)):
            result_context[context_key] = meaningful_text(section.get(ir_key))
    if not result_context.get("shot_skeleton_source") and meaningful_text(director.get("shot_skeleton_source")):
        result_context["shot_skeleton_source"] = meaningful_text(director.get("shot_skeleton_source"))
    if result_context.get("output_mode") in {"", "AUTO"} and meaningful_text(performance.get("output_mode")) in {"GENERAL", "HUMAN_FINE"}:
        result_context["output_mode"] = meaningful_text(performance.get("output_mode"))
    if not result_context.get("sound_layers") and isinstance(sound.get("layers"), dict):
        result_context["sound_layers"] = sound["layers"]

    is_multi_shot = isinstance(result_context.get("shot_plan"), list) and len(result_context["shot_plan"]) > 1
    # These directions are whole-sequence reasoning. Repeating them in every
    # internal shot makes a concise three-shot prompt noisy and contradictory.
    result_context["ir_performance_direction"] = "" if is_multi_shot else "；".join(text_list([
        performance.get("objective"), performance.get("trigger"), performance.get("first_reaction"),
        performance.get("masking_or_tactic"), performance.get("body_leak"), performance.get("decision"),
    ]))
    result_context["ir_blocking_direction"] = "" if is_multi_shot else "；".join(text_list([
        blocking.get("screen_relationship"), blocking.get("depth_relationship"), blocking.get("eyeline"),
        blocking.get("path"), blocking.get("contact_geometry"), action.get("physics_chain"),
        action.get("vfx_source_path_contact_end_state"),
    ]))
    result_context["ir_art_direction"] = "；".join(text_list([
        art.get("material_response"), art.get("costume_or_prop_state"), art.get("frame_format_adaptation"),
    ]))
    result_context["ir_generation_constraints"] = text_list(constraints.get("generation_constraints"))
    result_context["ir_forbidden_drift"] = text_list(constraints.get("forbidden_drift"))
    result_context["ir_compliance"] = text_list(constraints.get("compliance"))
    result_context["ir_constraints"] = (
        result_context["ir_generation_constraints"]
        + result_context["ir_forbidden_drift"]
        + result_context["ir_compliance"]
    )
    result_context["shot_ir_applied"] = True
    return result_brief, result_context


def read_previous_state(project_dir: Path, shot_dir: Path, relative_path: str) -> dict | None:
    if not relative_path:
        return None
    prev_path = (shot_dir / relative_path).resolve()
    try:
        prev_path.relative_to(project_dir.resolve())
    except ValueError as exc:
        raise ValueError(f"previous continuity state escapes project directory: {relative_path}") from exc
    if not prev_path.exists():
        return None
    return read_json(prev_path)


def build_first_frame_prompt(shot_id: str, brief: dict, continuity: dict, previous_state: dict | None, prompt_context: dict, character_states: list[str], location_states: list[str], prop_states: list[str], compositions: list[str]) -> str:
    previous_tail = ""
    previous_goal = ""
    if previous_state:
        previous_tail = previous_state.get("visual_tail", {}).get("last_frame_summary", "")
        previous_goal = previous_state.get("next_shot_handoff", {}).get("next_first_frame_goal", "")
    previous_tail = trim_terminal_punctuation(previous_tail)
    previous_goal = trim_terminal_punctuation(previous_goal)
    first_frame_goal = trim_terminal_punctuation(prompt_context["first_frame_goal"] or "先把主体、站位和状态接住")
    narrative_job = trim_terminal_punctuation(prompt_context["narrative_job"] or brief["narrative_function"] or "当前动作")

    inherited_tail = previous_tail or trim_terminal_punctuation(brief['previous_handoff'])
    inherited_goal = previous_goal
    continuity_lines = (
        f"上一镜尾态：{inherited_tail}。\n"
        f"上一镜给下一镜的首帧要求：{inherited_goal or first_frame_goal}。\n"
        if inherited_tail or inherited_goal
        else f"开场可见状态：{first_frame_goal}。\n"
    )

    return (
        f"【{shot_id} 首帧编译】\n"
        f"场景：{brief['scene'] or continuity.get('scene_id') or '当前场景'}；时间：{brief['time_of_day'] or continuity.get('time_of_day') or '当前时间'}。\n"
        f"开场状态来源：{prompt_context['opening_state_source']}。\n"
        f"{continuity_lines}"
        f"本镜首帧目标：{first_frame_goal}。\n"
        f"必须生效的角色状态变体：{friendly_list(character_states, '无额外角色状态变体')}。\n"
        f"必须生效的场景状态变体：{friendly_list(location_states, '无额外场景状态变体')}。\n"
        f"必须生效的道具状态变体：{friendly_list(prop_states, '无额外道具状态变体')}。\n"
        f"必须锁住的组合关键帧：{friendly_list(compositions, '无额外组合关键帧')}。\n"
        f"本镜只完成：{narrative_job}。\n"
        "开场不要回退到基础干净资产，不要改变已声明的站位、朝向、镜面关系或被拿走/破损后的物件状态。"
    )


def build_last_frame_prompt(shot_id: str, brief: dict, continuity: dict, prompt_context: dict, character_states: list[str], location_states: list[str], prop_states: list[str], compositions: list[str]) -> str:
    last_frame_goal = trim_terminal_punctuation(prompt_context["last_frame_goal"] or continuity.get("visual_tail", {}).get("last_frame_summary", "") or "收住当前动作并留下下一镜钩子")
    handoff_note = trim_terminal_punctuation(prompt_context["handoff_note"] or continuity.get("next_shot_handoff", {}).get("next_first_frame_goal", "") or "留下可持续的动作与视线尾巴")
    return (
        f"【{shot_id} 尾帧编译】\n"
        f"本镜尾帧目标：{last_frame_goal}。\n"
        f"下一镜交接：{handoff_note}。\n"
        f"尾帧继续保持角色状态变体：{friendly_list(character_states, '无额外角色状态变体')}。\n"
        f"尾帧继续保持场景状态变体：{friendly_list(location_states, '无额外场景状态变体')}。\n"
        f"尾帧继续保持道具状态变体：{friendly_list(prop_states, '无额外道具状态变体')}。\n"
        f"尾帧继续锁住组合关键帧：{friendly_list(compositions, '无额外组合关键帧')}。\n"
        "不要在尾帧里把已经改变的状态偷偷复原；结尾必须给下一镜留下可信的姿态、焦点和道具落点。"
    )


def build_seedance_prompt(brief: dict, manifest_inputs: dict, continuity: dict, previous_state: dict | None, prompt_context: dict, character_states: list[str], location_states: list[str], prop_states: list[str], compositions: list[str], asset_registry: dict[str, str], style_bible: dict | None = None) -> str:
    character_assets = manifest_inputs.get("character_assets", [])
    scene_assets = manifest_inputs.get("location_assets", [])
    prop_assets = manifest_inputs.get("prop_assets", [])
    bindings = normalize_reference_bindings(manifest_inputs.get("reference_bindings", []))
    uploaded = normalize_uploaded_references(manifest_inputs.get("uploaded_references", []))
    validate_reference_bindings(bindings, uploaded)
    dimension_map = normalize_reference_dimension_map(
        prompt_context.get("reference_dimension_map") or manifest_inputs.get("reference_dimension_map"), uploaded
    )
    scene_name = brief["scene"] or continuity.get("scene_id") or "当前场景"
    scene_labels = format_asset_refs(scene_assets or ([scene_name] if scene_name in asset_registry else []), asset_registry, bindings)
    scene_text = friendly_list(scene_labels, safe_asset_label(scene_name, asset_registry) or "当前已登记场景")
    time_of_day = trim_terminal_punctuation(brief["time_of_day"] or continuity.get("time_of_day") or "当前时间")
    aspect_ratio = trim_terminal_punctuation(brief.get("aspect_ratio") or "9:16竖屏")
    previous_tail = trim_terminal_punctuation(previous_state.get("visual_tail", {}).get("last_frame_summary", "") if previous_state else "")
    planned_opening = prompt_context.get("planned_start_state", {}).get("visible_opening_state", "")
    allow_literal_tail = prompt_context.get("sequence_relation") in {"seamless_continuation", "repair_tail"}
    visible_opening_state = trim_terminal_punctuation(
        prompt_context["first_frame_goal"]
        or planned_opening
        or (previous_tail if allow_literal_tail else "")
        or (brief["previous_handoff"] if allow_literal_tail else "")
        or "人物、道具与空间处于导演为本镜确定的可见起始状态"
    )
    last_goal_text = trim_terminal_punctuation(normalize_last_goal(prompt_context["last_frame_goal"] or "当前镜头的明确尾帧"))
    narrative_job = strip_duration_management(trim_terminal_punctuation(prompt_context["narrative_job"] or brief["narrative_function"] or "推进当前剧情"))
    felt_intent = trim_terminal_punctuation(prompt_context["felt_intent"] or brief["emotion_function"] or "让观众读懂当前情绪变化")
    pov = trim_terminal_punctuation(brief["pov"] or "当前主角视角")
    shot_size = trim_terminal_punctuation(brief["shot_size"] or "按当前镜头功能选择合适景别")
    composition = trim_terminal_punctuation(brief["composition"] or "构图围绕主体与依赖状态展开")
    camera_movement = trim_terminal_punctuation(brief["camera_movement"] or "")
    lighting = trim_terminal_punctuation(brief["lighting"] or "保持当前场景既有光线逻辑")
    sound = trim_terminal_punctuation(brief["sound"] or "保持当前场景声音延续")
    character_labels = format_asset_refs(character_assets, asset_registry, bindings)
    character_text = friendly_list(character_labels, "当前镜头实际出现人物")
    exclusion_note = ""
    if prompt_context.get("completed_exclusions") or prompt_context.get("future_exclusions"):
        exclusion_note = "本镜只完成当前动作，不重复已经完成的内容，也不提前做后续内容。"
    character_state_note = "人物外观、服装和干湿状态在本镜内保持稳定。"
    scene_state_note = "入口、雨窗、窗边桌、地面反光与光源关系保持清楚稳定。"
    prop_state_note = "湿信封保持未拆与湿痕，白瓷杯保持桌面上的唯一位置。" if prop_states else "关键道具保持本镜开场已经可见的位置与材质。"
    composition_note = "人物站位、朝向、道具落点和镜面关系按当前镜头已建立关系保持稳定。" if compositions else "人物关系与道具落点按当前镜头逻辑自然延续。"
    key_prop_text = friendly_list(format_asset_refs(prop_assets, asset_registry, bindings), "当前镜头关键道具沿用已建立对象") if prop_assets else ("当前镜头关键道具沿用已改变状态的同一对象" if prop_states else "当前镜头没有新增关键道具")
    reference_definitions = format_reference_definitions(bindings, asset_registry, uploaded, dimension_map)
    output_mode = prompt_context.get("output_mode", "GENERAL")
    ir_performance = trim_terminal_punctuation(str(prompt_context.get("ir_performance_direction", "")))
    ir_geometry = trim_terminal_punctuation(str(prompt_context.get("ir_blocking_direction", "")))
    ir_art_direction = trim_terminal_punctuation(clean_final_prompt_language(prompt_context.get("ir_art_direction", "")))
    ir_constraints = text_list(prompt_context.get("ir_constraints", []))
    ir_generation_constraints = text_list(prompt_context.get("ir_generation_constraints", []))
    ir_forbidden_drift = text_list(prompt_context.get("ir_forbidden_drift", []))
    ir_compliance = text_list(prompt_context.get("ir_compliance", []))
    fine_performance = (
        INTERNAL_PERFORMANCE_CHECKLIST + "。"
        if output_mode == "HUMAN_FINE"
        else "表演保留一个主要反应和必要的身体动作，清楚完成当前叙事任务。"
    )
    if ir_performance:
        fine_performance = trim_terminal_punctuation(fine_performance) + "；" + ir_performance + "。"
    fine_geometry = (
        "复杂接触写清接近侧、落脚承重、握持或接触点、有效距离、受力与分离终态；人物、衣料、道具和空间边界保持清楚。"
        if output_mode == "HUMAN_FINE"
        else "人物、道具与空间接触关系清楚，关键结果符合真实物理。"
    )
    if ir_geometry:
        fine_geometry = trim_terminal_punctuation(fine_geometry) + "；" + ir_geometry + "。"
    sound_layers = normalize_sound_layers(prompt_context.get("sound_layers", {}), sound)
    sound_text = format_typed_sound(sound_layers)
    style_contract = compile_style_contract(style_bible)
    shot_plan = resolve_shot_plan(prompt_context, visible_opening_state, narrative_job, felt_intent, last_goal_text)
    camera_path_keys = set(CAMERA_PLAN_FIELDS) - {"camera_decision", "camera_reason", "camera_complexity_budget"}
    for item in shot_plan:
        for field in CAMERA_PLAN_FIELDS:
            if not item.get(field) and brief.get(field):
                item[field] = brief[field]
        has_structured_camera_path = any(str(item.get(key, "")).strip() for key in camera_path_keys)
        if not has_structured_camera_path and not item.get("camera") and not item.get("camera_movement") and (brief.get("camera_path") or camera_movement):
            item["camera_path"] = brief.get("camera_path") or camera_movement
    camera_paths = [
        {"shot_number": int(item.get("shot_number") or index), "path": compile_camera_path(item, narrative_job, camera_movement)}
        for index, item in enumerate(shot_plan, start=1)
    ]
    camera_strategy = "；".join(
        f"第{entry['shot_number']}段摄影：{entry['path']}" for entry in camera_paths
    ) or autonomous_camera_path({}, narrative_job)
    route_context = dict(prompt_context)
    if not route_context.get("reference_refs") and bindings:
        route_context["reference_refs"] = list(dict.fromkeys(binding["upload_ref"] for binding in bindings.values()))
    audio_refs_in_use = [
        ref for ref in route_context.get("reference_refs", [])
        if ref in uploaded and uploaded[ref]["kind"] == "audio"
    ]
    missing_audio_dimensions = [ref for ref in audio_refs_in_use if not dimension_map.get(ref)]
    if missing_audio_dimensions:
        raise ValueError(f"audio reference requires dimension map: {', '.join(missing_audio_dimensions)}")
    task_sentence = task_route_sentence(route_context, uploaded, narrative_job)
    task_type = resolve_seedance_task_type(route_context)
    if task_type == "LONG_TAKE":
        base_shot = shot_plan[0] if shot_plan else {}
        stages = base_shot.get("stages") if isinstance(base_shot.get("stages"), list) else []
        if not stages:
            stages = [
                f"起始状态：{trim_terminal_punctuation(str(base_shot.get('opening_state') or visible_opening_state))}",
                f"动作推进：{trim_terminal_punctuation(str(base_shot.get('action') or narrative_job))}",
                f"稳定终态：{trim_terminal_punctuation(str(base_shot.get('end_state') or last_goal_text))}",
            ]
        stage_text = "；".join(
            f"连续阶段{index}：{trim_terminal_punctuation(str(stage))}"
            for index, stage in enumerate(stages, start=1) if str(stage).strip()
        )
        shot_text = (
            f"镜头1：一镜到底。{stage_text}。{compile_camera_path(base_shot, narrative_job, camera_movement)}。"
            f"{fine_performance} {fine_geometry} {format_typed_sound(normalize_sound_layers(base_shot.get('sound_layers', sound_layers)))}"
        ).strip()
    else:
        shot_text = format_shot_plan(shot_plan, fine_performance, sound_text)
    previous_handoff = meaningful_text(brief["previous_handoff"])
    continuity_summary = trim_terminal_punctuation(
        previous_tail
        or previous_handoff
        or "保持人物身份、道具状态、空间轴线、光线与声音逻辑连续"
    )
    optional_inheritance = ""
    if previous_tail or previous_handoff:
        optional_inheritance = f"\n\n【上一段状态继承】\n{continuity_summary}。"
    transition_explanation = transition_strategy_label(prompt_context.get("transition_strategy", ""))
    if prompt_context.get("sequence_relation") == "seamless_continuation":
        transition_explanation += "；真实尾态直接约束本镜开场，只继续尚未完成的动势"
    elif prompt_context.get("sequence_relation") in {"intentional_next_shot", "bridge_between_known_states", "reanchor_after_drift"}:
        transition_explanation += "；真实尾态只作连续性证据，本镜从新的可见阶段开始，不重演已经完成的动作"
    director_talk = (
        "【AI导演分析｜导演讲戏】\n\n"
        f"核心叙事：{narrative_job}。\n"
        f"建议时长：{brief['duration'] or '按当前镜头叙事负载确定整数秒'}。\n"
        f"信息顺序：先建立{visible_opening_state}，再{narrative_job if narrative_job.startswith('完成') else '完成' + narrative_job}，最后落在{last_goal_text}。\n"
        f"剪辑密度：按已确认镜头骨架执行；当前描述模式为{output_mode}，模式切换不改变镜头数量。\n"
        f"转场策略：{transition_explanation}。\n"
        f"主动作阶段：可见起始状态 → {narrative_job} → {last_goal_text}。\n"
        f"摄影策略：{camera_strategy}。{'项目摄影基准：' + style_contract['camera_language'] + '。' if style_contract['camera_language'] else ''}简单镜头保持一个主运动；复合路径只在同一目标下按阶段加入必要辅助运动。\n"
        f"声音策略：{sound_text or sound}；{'项目声音基准：' + style_contract['sound_language'] + '。' if style_contract['sound_language'] else ''}对白、动作声、环境声、音乐与尾音按画面同步。\n"
        f"连续性重点：{continuity_summary}。\n"
        f"生成风险：身份或道具状态漂移、接触关系不清、动作超载；优先减少同时动作并保持关键轮廓清楚。"
        f"{optional_inheritance}\n\n"
    )

    reference_block = (
        "参考素材与主体定义\n"
        f"{task_sentence}\n"
        f"{reference_definitions + chr(10) if reference_definitions else ''}"
        f"画幅固定为{aspect_ratio}。人物为{character_text}，关键道具为{key_prop_text}，主体视角与表演重点为{pov}。"
    )
    shot_context = (
        f"场景为{scene_text}，时间为{time_of_day}；{lighting}。"
        f"{character_state_note} {scene_state_note} {prop_state_note}{(' ' + ir_art_direction + '。') if ir_art_direction else ''}"
    )
    global_finish = (
        "全局收束\n"
        f"{'保持已批准的项目风格：' + style_contract['visual_language'] + '；' if style_contract['visual_language'] else '保持当前项目已锁定的镜头气质、材质表现、颗粒、对比与肤色策略；'}"
        f"人物身份稳定，皮肤、发丝与衣料自然，手部和道具接触可信，材质与光线响应真实。{composition_note} "
        f"{exclusion_note or '只完成当前叙事动作。'}"
        f"{'只生成已明确要求的字幕内容' if sound_layers['subtitles'] else '保持无字幕，不要生成任何文字'}，不要生成Logo、水印、UI或随机标识。"
    )
    if style_contract["forbidden_drift"]:
        global_finish += "避免出现以下项目禁用漂移：" + "、".join(style_contract["forbidden_drift"]) + "。"
    if ir_generation_constraints or ir_forbidden_drift or ir_compliance:
        if ir_generation_constraints:
            global_finish += "额外执行要求：" + "；".join(clean_final_prompt_language(item) for item in ir_generation_constraints) + "。"
        if ir_forbidden_drift:
            global_finish += "不得出现：" + "、".join(clean_final_prompt_language(item) for item in ir_forbidden_drift) + "。"
        if ir_compliance:
            global_finish += "合规要求：" + "；".join(clean_final_prompt_language(item) for item in ir_compliance) + "。"
    elif ir_constraints:
        global_finish += "额外约束：" + "；".join(clean_final_prompt_language(item) for item in ir_constraints) + "。"
    if task_type in {"VIDEO_EDIT", "EXTEND", "COMBINE", "TRACK_COMPLETION"}:
        fused_body = f"{reference_block}\n\n{shot_context} {fine_geometry}\n\n{global_finish}"
    else:
        fused_body = f"{reference_block}\n\n{shot_text}\n{shot_context}\n\n{global_finish}"
    return clean_final_prompt_language(director_talk + "[Seedance 2.0 视频生成指令]\n\n" + fused_body)


def build_seedance_compile_metadata(manifest_inputs: dict, prompt_context: dict, shot_plan: list[dict], style_bible: dict | None = None) -> dict:
    uploaded = normalize_uploaded_references(manifest_inputs.get("uploaded_references", []))
    dimension_map = normalize_reference_dimension_map(
        prompt_context.get("reference_dimension_map") or manifest_inputs.get("reference_dimension_map"), uploaded
    )
    task_type = resolve_seedance_task_type(prompt_context)
    fused_shots = shot_plan[:1] if task_type == "LONG_TAKE" else shot_plan
    style_contract = compile_style_contract(style_bible)
    return {
        "seedance_task_type": task_type,
        "reference_dimension_map": dimension_map,
        "shot_skeleton": shot_plan,
        "fused_shots": fused_shots,
        "camera_paths": [
            {
                "shot_number": int(item.get("shot_number") or index),
                "path": compile_camera_path(item, str(item.get("action") or item.get("shot_purpose") or "")),
            }
            for index, item in enumerate(shot_plan, start=1)
        ],
        "global_finish": {
            "style": "项目锁定的镜头气质、材质、颗粒、对比与肤色策略",
            "quality": "人物身份、皮肤、发丝、衣料、手部和道具接触可信",
            "high_value_constraints": "无虚构素材编号、无Logo、水印、UI或随机标识",
        },
        "eight_factor_coverage_report": {
            "subject": True, "action": True, "scene": True, "light": True,
            "camera": True, "style": True, "quality": True, "constraints": True,
        },
        "audio_reference_roles": {ref: dimensions for ref, dimensions in dimension_map.items() if uploaded[ref]["kind"] == "audio"},
        "continuity_internal_only": True,
        "style_contract": style_contract,
    }


def build_kling_prompt(brief: dict, prompt_context: dict, continuity: dict, style_bible: dict | None = None) -> str:
    mode = prompt_context.get("generation_mode") or "image_to_video"
    start = trim_terminal_punctuation(prompt_context.get("first_frame_goal") or "当前首帧状态")
    end = trim_terminal_punctuation(prompt_context.get("last_frame_goal") or "当前尾帧状态")
    action = trim_terminal_punctuation(prompt_context.get("narrative_job") or brief.get("narrative_function") or "当前动作")
    camera = compile_camera_path({
        "camera_path": brief.get("camera_path", ""),
        "camera_movement": brief.get("camera_movement", ""),
        "camera_start": brief.get("camera_start", ""),
        "camera_end": brief.get("camera_end", ""),
        "end_composition": brief.get("end_composition", ""),
        "shot_size": brief.get("shot_size", ""),
        "composition": brief.get("composition", ""),
        "end_state": end,
    }, action)
    style_contract = compile_style_contract(style_bible)
    style_tail = f" 项目风格保持：{style_contract['visual_language']}。" if style_contract["visual_language"] else ""
    if mode in {"first_last_frame_transition", "flf2v"}:
        body = f"起始锁定：{start}。动作路径：{action}。摄影机路径：{camera}。终态对齐：{end}。首尾帧只允许可达的姿态、空间和道具变化，停在稳定终态。"
    elif mode in {"motion_control", "motion_reference"}:
        body = f"动作参考只负责身体重心、动作路径和节奏；身份参考只负责脸部身份。起始保持：{start}。执行动作：{action}。镜头：{camera}。不要继承动作参考中的服装、背景或未点名镜头；终态：{end}。"
    elif mode in {"camera_control", "camera_reference"}:
        body = f"主体与空间起始锁定：{start}。运镜参考只负责摄影机路径、速度、停顿与落点，不继承参考中的人物身份、服装或背景。摄影机执行：{camera}，用于服务{action}。终态稳定在：{end}。"
    elif mode in {"motion_brush", "brush_motion"}:
        body = f"只让已点名的局部区域完成：{action}。未点名的人物、道具与背景保持静止稳定；镜头：{camera}。起始保持：{start}。终态：{end}。"
    elif mode in {"continuation", "extend"}:
        body = f"从当前视频的真实尾态继续，主体与动作必须与原片相关。起始：{start}。只新增：{action}。镜头：{camera}。结束：{end}。"
    else:
        body = f"起始保持：{start}。触发并完成：{action}。镜头：{camera}。接触与物理反馈可信。终态稳定在：{end}。"
    return clean_final_prompt_language("[Kling 视频生成指令]\n\n" + f"模式：{mode}\n{body}{style_tail}")


def refresh_full_prompt_pack(project_dir: Path) -> None:
    full_pack_path = project_dir / "04_exports" / "full_prompt_pack.md"
    shot_root = project_dir / "02_shots"
    if not full_pack_path.exists() or not shot_root.exists():
        return
    merged = ["# Full Prompt Pack", ""]
    for shot_dir in sorted(path for path in shot_root.iterdir() if path.is_dir() and path.name.startswith("shot_")):
        seedance_path = shot_dir / "video_prompt_seedance.txt"
        if not seedance_path.exists():
            continue
        merged.extend([f"## {shot_dir.name}", "", seedance_path.read_text(encoding="utf-8").rstrip(), ""])
    if len(merged) > 2:
        full_pack_path.write_text("\n".join(merged).rstrip() + "\n", encoding="utf-8")


def compile_shot(project_dir: Path, shot_dir: Path) -> dict:
    shot_id = shot_dir.name
    clip_id = shot_id.replace("shot_", "clip_")
    shot_manifest_path = shot_dir / "shot_manifest.json"
    shot_brief_path = shot_dir / "shot_brief.md"
    continuity_path = shot_dir / "continuity_state.json"

    shot_manifest = read_json(shot_manifest_path)
    shot_brief = parse_shot_brief(shot_brief_path.read_text(encoding="utf-8"))
    continuity = read_json(continuity_path) if continuity_path.exists() else {}
    previous_state = read_previous_state(project_dir, shot_dir, shot_manifest.get("inputs", {}).get("previous_continuity_state", ""))
    runtime_clip = load_sequence_clip(project_dir, clip_id)
    active_contract = load_active_contract(project_dir, clip_id)
    active_prompt_spec = load_active_prompt_spec(project_dir, clip_id)
    style_bible = load_style_look_sound_bible(project_dir)
    shot_ir = load_shot_ir(shot_dir, shot_manifest)
    character_states, location_states, prop_states, compositions = resolve_state_dependencies(
        shot_brief, shot_manifest.get("inputs", {}), runtime_clip, active_contract, active_prompt_spec
    )
    prompt_context = resolve_prompt_context(shot_brief, runtime_clip, active_contract, active_prompt_spec)
    shot_brief, prompt_context = merge_shot_ir(shot_brief, prompt_context, shot_ir)
    # The typed audio manifest is the per-shot source of truth. A generic
    # planning ambience must not suppress registered dialogue or foley.
    manifest_sound_layers = load_audio_layers(project_dir, shot_id)
    if any(manifest_sound_layers.values()):
        prompt_context["sound_layers"] = manifest_sound_layers

    continuity.setdefault("state_dependencies", {})
    continuity["state_dependencies"] = {
        "character_state_variants": character_states,
        "scene_state_variants": location_states,
        "prop_state_variants": prop_states,
    }
    continuity["composition_dependencies"] = compositions
    if prompt_context["last_frame_goal"]:
        continuity.setdefault("visual_tail", {})
        continuity["visual_tail"]["last_frame_summary"] = prompt_context["last_frame_goal"]
    if prompt_context["handoff_note"]:
        continuity.setdefault("next_shot_handoff", {})
        continuity["next_shot_handoff"]["next_first_frame_goal"] = prompt_context["handoff_note"]
    write_json(continuity_path, continuity)

    first_frame_text = build_first_frame_prompt(shot_id, shot_brief, continuity, previous_state, prompt_context, character_states, location_states, prop_states, compositions)
    last_frame_text = build_last_frame_prompt(shot_id, shot_brief, continuity, prompt_context, character_states, location_states, prop_states, compositions)
    asset_registry = load_asset_registry(project_dir)
    compile_inputs = dict(shot_manifest.get("inputs", {}))
    if active_prompt_spec.get("uploaded_references"):
        compile_inputs["uploaded_references"] = active_prompt_spec["uploaded_references"]
    if active_prompt_spec.get("reference_bindings"):
        compile_inputs["reference_bindings"] = active_prompt_spec["reference_bindings"]
    if active_prompt_spec.get("reference_dimension_map"):
        compile_inputs["reference_dimension_map"] = active_prompt_spec["reference_dimension_map"]
    compile_metadata = build_seedance_compile_metadata(
        compile_inputs,
        prompt_context,
        resolve_shot_plan(
            prompt_context,
            trim_terminal_punctuation(prompt_context["first_frame_goal"] or "当前可见起始状态"),
            trim_terminal_punctuation(prompt_context["narrative_job"] or shot_brief["narrative_function"] or "推进当前剧情"),
            trim_terminal_punctuation(prompt_context["felt_intent"] or shot_brief["emotion_function"] or "当前情绪变化"),
            trim_terminal_punctuation(prompt_context["last_frame_goal"] or "当前镜头明确尾帧"),
        ),
        style_bible,
    )
    seedance_prompt_text = build_seedance_prompt(shot_brief, compile_inputs, continuity, previous_state, prompt_context, character_states, location_states, prop_states, compositions, asset_registry, style_bible)
    kling_prompt_text = build_kling_prompt(shot_brief, prompt_context, continuity, style_bible)

    (shot_dir / "first_frame_prompt.txt").write_text(first_frame_text + "\n", encoding="utf-8")
    (shot_dir / "last_frame_prompt.txt").write_text(last_frame_text + "\n", encoding="utf-8")
    (shot_dir / "video_prompt_seedance.txt").write_text(seedance_prompt_text + "\n", encoding="utf-8")
    (shot_dir / "video_prompt_kling.txt").write_text(kling_prompt_text + "\n", encoding="utf-8")
    refresh_full_prompt_pack(project_dir)
    lint_issues = lint_prompt_file(shot_dir / "video_prompt_seedance.txt", project_dir)
    compile_metadata["prompt_linter_report"] = {
        "schema": "v18.11_fused",
        "status": "passed" if not lint_issues else "failed",
        "issues": lint_issues,
    }
    compile_metadata["shot_ir"] = {
        "applied": bool(prompt_context.get("shot_ir_applied")),
        "status": str(shot_ir.get("status", "missing")) if shot_ir else "missing",
        "source_of_truth": meaningful_text(shot_ir.get("source_of_truth")) if shot_ir else "",
    }

    shot_manifest.setdefault("checks", {})
    shot_manifest["checks"]["has_first_frame_prompt"] = True
    shot_manifest["checks"]["has_last_frame_prompt"] = True
    shot_manifest["checks"]["has_video_prompt"] = True
    shot_manifest["checks"]["has_shot_ir"] = bool(shot_ir)
    shot_manifest["checks"]["continues_previous_shot"] = previous_state is not None or bool(shot_brief["previous_handoff"])
    write_json(shot_manifest_path, shot_manifest)

    sequence_state_path = project_dir / "05_runtime" / "sequence_project_state.json"
    if sequence_state_path.exists():
        sequence_state = read_json(sequence_state_path)
        for clip in sequence_state.get("clips", []):
            if clip.get("clip_id") != clip_id:
                continue
            clip["state_variant_dependencies"] = {
                "character_state_variants": character_states,
                "location_state_variants": location_states,
                "prop_state_variants": prop_states,
            }
            clip["composition_keyframe_dependencies"] = compositions
            clip["first_frame_goal"] = prompt_context["first_frame_goal"]
            clip["last_frame_goal"] = prompt_context["last_frame_goal"]
            clip["continuity_handoff_note"] = prompt_context["handoff_note"]
            clip["prompt_output_mode"] = prompt_context["output_mode"]
            clip["shot_skeleton_source"] = prompt_context["shot_skeleton_source"]
            clip.update(compile_metadata)
            clip["compiled_prompt_preview"] = seedance_prompt_text
            if prompt_context["first_frame_goal"]:
                clip.setdefault("planned_start_state", {})
                clip["planned_start_state"]["first_frame_goal"] = prompt_context["first_frame_goal"]
            if prompt_context["last_frame_goal"] or prompt_context["handoff_note"]:
                clip.setdefault("planned_end_state", {})
                if prompt_context["last_frame_goal"]:
                    clip["planned_end_state"]["last_frame_goal"] = prompt_context["last_frame_goal"]
                if prompt_context["handoff_note"]:
                    clip["planned_end_state"]["next_handoff"] = prompt_context["handoff_note"]
            if compositions:
                clip["continuity_locks"] = list(dict.fromkeys((clip.get("continuity_locks", []) + [f"组合关键帧：{', '.join(compositions)}"])))
        write_json(sequence_state_path, sequence_state)

    contract_path = project_dir / "05_runtime" / "clip_contract.json"
    if contract_path.exists():
        contract = read_json(contract_path)
        if contract.get("clip_id") in {"", clip_id}:
            contract["clip_id"] = clip_id
            contract["state_variant_dependencies"] = {
                "character_state_variants": character_states,
                "location_state_variants": location_states,
                "prop_state_variants": prop_states,
            }
            contract["composition_keyframe_dependencies"] = compositions
            contract["first_frame_goal"] = prompt_context["first_frame_goal"]
            contract["last_frame_goal"] = prompt_context["last_frame_goal"]
            contract["continuity_handoff_note"] = prompt_context["handoff_note"]
            contract["narrative_job"] = prompt_context["narrative_job"]
            contract["felt_intent"] = prompt_context["felt_intent"]
            write_json(contract_path, contract)

    prompt_spec_path = project_dir / "05_runtime" / "prompt_spec.json"
    if prompt_spec_path.exists():
        prompt_spec = read_json(prompt_spec_path)
        if prompt_spec.get("clip_id") in {"", clip_id}:
            prompt_spec["clip_id"] = clip_id
            prompt_spec["state_variant_dependencies"] = {
                "character_state_variants": character_states,
                "location_state_variants": location_states,
                "prop_state_variants": prop_states,
            }
            prompt_spec["composition_keyframe_dependencies"] = compositions
            prompt_spec["first_frame_goal"] = prompt_context["first_frame_goal"]
            prompt_spec["last_frame_goal"] = prompt_context["last_frame_goal"]
            prompt_spec["continuity_handoff_note"] = prompt_context["handoff_note"]
            prompt_spec["current_clip_action"] = prompt_context["narrative_job"]
            prompt_spec["endpoint"] = prompt_context["endpoint"] or prompt_spec.get("endpoint", "")
            prompt_spec["sequence_relation"] = prompt_context["sequence_relation"] or prompt_spec.get("sequence_relation", "standalone")
            prompt_spec["opening_state_source"] = prompt_context["opening_state_source"] or prompt_spec.get("opening_state_source", "planned_start_state")
            prompt_spec["output_mode"] = prompt_context["output_mode"]
            prompt_spec["shot_skeleton_source"] = prompt_context["shot_skeleton_source"]
            prompt_spec["shot_plan"] = prompt_context["shot_plan"]
            prompt_spec["sound_layers"] = prompt_context["sound_layers"]
            prompt_spec.update(compile_metadata)
            prompt_spec["natural_language_prompt"] = seedance_prompt_text
            write_json(prompt_spec_path, prompt_spec)

    return {
        "shot_id": shot_id,
        "clip_id": clip_id,
        "compiled_first_frame": str(shot_dir / "first_frame_prompt.txt"),
        "compiled_last_frame": str(shot_dir / "last_frame_prompt.txt"),
        "compiled_seedance_prompt": str(shot_dir / "video_prompt_seedance.txt"),
        "continues_previous_shot": shot_manifest["checks"]["continues_previous_shot"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile first/last-frame prompts and Seedance prompt shells from shot dependencies.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--shot-id", default="", help="Only compile a single shot id such as shot_001")
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    shot_root = project_dir / "02_shots"
    shot_dirs = sorted(p for p in shot_root.iterdir() if p.is_dir() and p.name.startswith("shot_"))
    if args.shot_id:
        shot_dirs = [p for p in shot_dirs if p.name == args.shot_id]
        if not shot_dirs:
            raise SystemExit(f"Shot not found: {args.shot_id}")

    compiled = [compile_shot(project_dir, shot_dir) for shot_dir in shot_dirs]

    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    if manifest_path.exists():
        manifest = read_json(manifest_path)
        invalidated = invalidate_review_gates(
            manifest,
            "shot_keyframe_packet",
            "shot artifacts recompiled",
        )
        if invalidated:
            manifest["current_stage"] = "shot_artifacts_recompiled_review_stale"
            write_json(manifest_path, manifest)

    run_log = project_dir / "05_runtime" / "run_log.md"
    with run_log.open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Shot Artifacts Compiled\n\n"
            f"- compiled_shot_count: {len(compiled)}\n"
            f"- review_state: shot_keyframe_packet and downstream approvals invalidated when previously reviewed\n"
        )

    print(json.dumps({"ok": True, "compiled": compiled}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
