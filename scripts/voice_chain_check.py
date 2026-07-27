#!/usr/bin/env python3
"""Validate the Voice Bible → audio manifest → SHOT_IR handoff.

Voice identity stays as project metadata.  The final Seedance prompt receives
only executable natural-language delivery direction, never an internal ID.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


VOICE_LAYERS = {"dialogue", "voiceover"}
REFERENCE_DIMENSIONS = {"voice_timbre", "dialogue_rhythm", "music_beat", "foley", "ambience"}
APPROVED_STATUSES = {"approved", "locked"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def meaningful_text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def approved_voice(voice: dict) -> bool:
    approval = voice.get("approval", {})
    return (
        str(voice.get("status", "")).strip().lower() in APPROVED_STATUSES
        and isinstance(approval, dict)
        and str(approval.get("human_review", "")).strip().lower() == "approved"
    )


def load_voice_catalog(project_dir: Path) -> tuple[dict[str, dict], list[str]]:
    path = project_dir / "03_audio" / "voice_bible.json"
    if not path.exists():
        return {}, []
    try:
        data = read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return {}, [f"voice bible is unreadable: {exc}"]

    voices = data.get("voices", []) if isinstance(data, dict) else []
    if not isinstance(voices, list):
        return {}, ["voice bible voices must be a list"]
    catalog: dict[str, dict] = {}
    errors: list[str] = []
    for index, voice in enumerate(voices, start=1):
        if not isinstance(voice, dict):
            errors.append(f"voice bible entry {index} must be an object")
            continue
        voice_id = meaningful_text(voice.get("voice_id"))
        if not voice_id:
            # The shipped template is intentionally a draft placeholder.
            if str(voice.get("status", "")).lower() in {"", "draft"}:
                continue
            errors.append(f"voice bible entry {index} is missing voice_id")
            continue
        if voice_id in catalog:
            errors.append(f"voice bible has duplicate voice_id: {voice_id}")
            continue
        catalog[voice_id] = voice
    return catalog, errors


def item_voice_id(item: dict) -> tuple[str, bool]:
    """Return the resolved ID and whether it used the legacy voice_lock shim."""
    voice_id = meaningful_text(item.get("voice_id"))
    if voice_id:
        return voice_id, False
    return meaningful_text(item.get("voice_lock")), bool(meaningful_text(item.get("voice_lock")))


def _binding_voice_id(sound: dict, layer: str, entry: dict) -> str:
    direct = meaningful_text(entry.get("voice_id"))
    if direct:
        return direct
    bindings = sound.get("voice_bindings", []) if isinstance(sound, dict) else []
    if not isinstance(bindings, list):
        return ""
    for binding in bindings:
        if not isinstance(binding, dict):
            continue
        if meaningful_text(binding.get("layer")) not in {"", layer}:
            continue
        entry_audio_id = meaningful_text(entry.get("audio_id"))
        binding_audio_id = meaningful_text(binding.get("audio_id"))
        if entry_audio_id and binding_audio_id and entry_audio_id == binding_audio_id:
            return meaningful_text(binding.get("voice_id"))
        if not entry_audio_id and meaningful_text(entry.get("speaker")) and meaningful_text(entry.get("speaker")) == meaningful_text(binding.get("speaker")):
            return meaningful_text(binding.get("voice_id"))
    return ""


def validate_project(project_dir: Path, require_human_approval: bool = False) -> tuple[list[str], list[str]]:
    """Return blocking errors and compatibility warnings for a project.

    AI packet review verifies that the voice route is complete, while the
    final render gate verifies human approval. Treating a pending human voice
    decision as an AI-review error would make that intended two-gate flow
    impossible to complete.
    """
    errors: list[str] = []
    warnings: list[str] = []
    catalog, catalog_errors = load_voice_catalog(project_dir)
    errors.extend(catalog_errors)

    manifest_path = project_dir / "03_audio" / "audio_manifest.json"
    manifest_items: list[dict] = []
    if manifest_path.exists():
        try:
            data = read_json(manifest_path)
            raw_items = data.get("items", []) if isinstance(data, dict) else []
            manifest_items = [item for item in raw_items if isinstance(item, dict)] if isinstance(raw_items, list) else []
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"audio manifest is unreadable: {exc}")

    for item in manifest_items:
        layer = meaningful_text(item.get("layer") or item.get("audio_type"))
        content = meaningful_text(item.get("content") or item.get("description"))
        if layer not in VOICE_LAYERS or not content:
            continue
        audio_id = meaningful_text(item.get("audio_id")) or "[audio item]"
        voice_id, legacy = item_voice_id(item)
        if not voice_id:
            errors.append(f"{audio_id} ({layer}) is missing voice_id")
            continue
        if legacy and voice_id not in catalog:
            warnings.append(f"{audio_id} uses legacy voice_lock '{voice_id}'; add it to voice_bible.json before formal approval")
            continue
        voice = catalog.get(voice_id)
        if voice is None:
            errors.append(f"{audio_id} references unknown voice_id: {voice_id}")
            continue
        if not approved_voice(voice):
            message = f"{audio_id} references voice_id not human-approved: {voice_id}"
            (errors if require_human_approval else warnings).append(message)
        dimensions = item.get("reference_dimensions", [])
        if dimensions and (not isinstance(dimensions, list) or any(str(value) not in REFERENCE_DIMENSIONS for value in dimensions)):
            errors.append(f"{audio_id} has invalid reference_dimensions")

    shot_root = project_dir / "02_shots"
    for ir_path in sorted(shot_root.glob("shot_*/shot_ir.json")):
        try:
            shot_ir = read_json(ir_path)
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{ir_path.relative_to(project_dir)} is unreadable: {exc}")
            continue
        if str(shot_ir.get("status", "")).lower() not in APPROVED_STATUSES:
            continue
        sound = shot_ir.get("sound", {})
        layers = sound.get("layers", {}) if isinstance(sound, dict) else {}
        if not isinstance(layers, dict):
            continue
        for layer in VOICE_LAYERS:
            entries = layers.get(layer, [])
            if not isinstance(entries, list):
                continue
            for index, entry in enumerate(entries, start=1):
                if not isinstance(entry, dict) or not meaningful_text(entry.get("text") or entry.get("content")):
                    continue
                voice_id = _binding_voice_id(sound, layer, entry)
                label = f"{ir_path.relative_to(project_dir)} {layer}[{index}]"
                if not voice_id:
                    errors.append(f"{label} is missing voice_id or a matching sound.voice_bindings entry")
                    continue
                voice = catalog.get(voice_id)
                if voice is None:
                    errors.append(f"{label} references unknown voice_id: {voice_id}")
                elif not approved_voice(voice):
                    message = f"{label} references voice_id not human-approved: {voice_id}"
                    (errors if require_human_approval else warnings).append(message)
    return errors, warnings


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Voice Bible → audio manifest → SHOT_IR links")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--require-human-approval", action="store_true")
    args = parser.parse_args()
    errors, warnings = validate_project(args.project_dir, require_human_approval=args.require_human_approval)
    print(json.dumps({"errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    raise SystemExit(1 if errors else 0)


if __name__ == "__main__":
    main()
