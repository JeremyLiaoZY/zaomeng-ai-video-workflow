#!/usr/bin/env python3
"""Cross-platform bridge between Zaomeng packets and a Fast-AICut sidecar.

The bridge is deliberately provider-free. It validates a closed candidate set,
compiles the sidecar planner input, validates the returned choices, and can
render the accepted plan with local FFmpeg. The simulation command creates
synthetic media only; it never calls a paid model or external generation API.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any


JOB_VERSION = "zaomeng.auto_edit_job.v1"
PLAN_VERSION = "zaomeng.edit_plan.v1"
FAST_AICUT_CONTRACT = "workbench.edit_plan.v1"
AUDIO_CUE_SHEET_VERSION = "zaomeng.audio_cue_sheet.v1"
AUDIO_LAYERS = {"dialogue", "voiceover", "foley", "atmos", "music", "vfx"}
RESOLVED_AUDIO_STATES = {"accepted", "structural_simulation"}


class ContractError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ContractError(f"file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ContractError(f"invalid JSON in {path}: {exc}") from exc
    require(isinstance(value, dict), f"JSON root must be an object: {path}")
    return value


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def nonnegative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def resolve_media_path(base: Path, raw: str) -> Path:
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = base / candidate
    return candidate.resolve()


def contract_base_for(path: Path) -> Path:
    """Resolve project-relative media paths for canonical 05_runtime packets."""
    return path.parent.parent if path.parent.name == "05_runtime" else path.parent


def validate_segments(segments: list[dict[str, Any]], duration_ms: int) -> None:
    require(bool(segments), "primary_audio.segments must not be empty")
    seen: set[str] = set()
    previous_start = -1
    for index, segment in enumerate(segments):
        prefix = f"primary_audio.segments[{index}]"
        segment_id = segment.get("segment_id")
        require(nonempty(segment_id), f"{prefix}.segment_id is required")
        require(segment_id not in seen, f"duplicate narration segment: {segment_id}")
        start_ms = segment.get("start_ms")
        end_ms = segment.get("end_ms")
        require(nonnegative_int(start_ms), f"{prefix}.start_ms must be non-negative")
        require(positive_int(end_ms) and end_ms > start_ms, f"{prefix} has an invalid time range")
        require(end_ms <= duration_ms, f"{prefix} exceeds primary audio duration")
        require(start_ms >= previous_start, f"{prefix} is out of order")
        require(nonempty(segment.get("text")), f"{prefix}.text is required")
        previous_start = start_ms
        seen.add(segment_id)


def default_mix_policy() -> dict[str, Any]:
    return {
        "target_lufs": -16.0,
        "true_peak_db": -1.5,
        "dialogue_priority": True,
        "ducking": {
            "enabled": True,
            "threshold": 0.04,
            "ratio": 8.0,
            "attack_ms": 20,
            "release_ms": 250,
        },
    }


def validate_mix_policy(policy: Any, label: str = "mix_policy") -> None:
    require(isinstance(policy, dict), f"{label} must be an object")
    target_lufs = policy.get("target_lufs")
    true_peak = policy.get("true_peak_db")
    require(isinstance(target_lufs, (int, float)) and -30 <= target_lufs <= -5, f"{label}.target_lufs is invalid")
    require(isinstance(true_peak, (int, float)) and -12 <= true_peak <= 0, f"{label}.true_peak_db is invalid")
    require(isinstance(policy.get("dialogue_priority"), bool), f"{label}.dialogue_priority must be boolean")
    ducking = policy.get("ducking")
    require(isinstance(ducking, dict), f"{label}.ducking must be an object")
    require(isinstance(ducking.get("enabled"), bool), f"{label}.ducking.enabled must be boolean")
    threshold = ducking.get("threshold")
    ratio = ducking.get("ratio")
    attack_ms = ducking.get("attack_ms")
    release_ms = ducking.get("release_ms")
    require(isinstance(threshold, (int, float)) and 0 < threshold <= 1, f"{label}.ducking.threshold is invalid")
    require(isinstance(ratio, (int, float)) and 1 <= ratio <= 20, f"{label}.ducking.ratio is invalid")
    require(positive_int(attack_ms) and attack_ms <= 2000, f"{label}.ducking.attack_ms is invalid")
    require(positive_int(release_ms) and release_ms <= 5000, f"{label}.ducking.release_ms is invalid")


def validate_audio_tracks(
    tracks: Any,
    duration_ms: int,
    base: Path,
    *,
    check_files: bool = False,
    label: str = "audio_tracks",
) -> list[str]:
    require(isinstance(tracks, list), f"{label} must be an array")
    seen_tracks: set[str] = set()
    seen_cues: set[str] = set()
    for index, track in enumerate(tracks):
        prefix = f"{label}[{index}]"
        require(isinstance(track, dict), f"{prefix} must be an object")
        track_id = track.get("track_id")
        cue_id = track.get("cue_id")
        require(nonempty(track_id), f"{prefix}.track_id is required")
        require(nonempty(cue_id), f"{prefix}.cue_id is required")
        require(track_id not in seen_tracks, f"duplicate audio track: {track_id}")
        require(cue_id not in seen_cues, f"duplicate audio cue: {cue_id}")
        require(nonempty(track.get("asset_id")), f"{prefix}.asset_id is required")
        require(track.get("layer") in AUDIO_LAYERS, f"{prefix}.layer is invalid")
        require(nonempty(track.get("path")), f"{prefix}.path is required")
        source_in = track.get("source_in_ms")
        source_out = track.get("source_out_ms")
        timeline_in = track.get("timeline_in_ms")
        timeline_out = track.get("timeline_out_ms")
        require(nonnegative_int(source_in), f"{prefix}.source_in_ms is invalid")
        require(positive_int(source_out) and source_out > source_in, f"{prefix} source range is invalid")
        require(nonnegative_int(timeline_in), f"{prefix}.timeline_in_ms is invalid")
        require(
            positive_int(timeline_out) and timeline_out > timeline_in and timeline_out <= duration_ms,
            f"{prefix} timeline range is invalid",
        )
        require(
            source_out - source_in == timeline_out - timeline_in,
            f"{prefix} source and timeline durations must match",
        )
        gain_db = track.get("gain_db")
        require(isinstance(gain_db, (int, float)) and -96 <= gain_db <= 12, f"{prefix}.gain_db is invalid")
        fade_in = track.get("fade_in_ms")
        fade_out = track.get("fade_out_ms")
        track_duration = timeline_out - timeline_in
        require(nonnegative_int(fade_in) and fade_in <= track_duration, f"{prefix}.fade_in_ms is invalid")
        require(nonnegative_int(fade_out) and fade_out <= track_duration, f"{prefix}.fade_out_ms is invalid")
        require(fade_in + fade_out <= track_duration, f"{prefix} fades exceed cue duration")
        require(
            isinstance(track.get("duck_under_dialogue"), bool),
            f"{prefix}.duck_under_dialogue must be boolean",
        )
        require(track.get("status") in RESOLVED_AUDIO_STATES, f"{prefix}.status is not renderable")
        require(nonempty(track.get("review_evidence_path")), f"{prefix}.review_evidence_path is required")
        require(track.get("rights_status") in {"cleared", "simulation_only"}, f"{prefix}.rights_status is invalid")
        if track["status"] == "accepted":
            require(track["rights_status"] == "cleared", f"{prefix} accepted audio rights are not cleared")
        if track["status"] == "structural_simulation":
            require(
                track["rights_status"] == "simulation_only",
                f"{prefix} simulation audio must be marked simulation_only",
            )
        if check_files:
            media_path = resolve_media_path(base, track["path"])
            require(media_path.is_file(), f"{prefix} audio file is missing: {media_path}")
            if track["status"] == "accepted":
                evidence = resolve_media_path(base, track["review_evidence_path"])
                require(evidence.is_file(), f"{prefix} review evidence is missing: {evidence}")
        seen_tracks.add(str(track_id))
        seen_cues.add(str(cue_id))
    return ["typed_audio_tracks", "audio_timeline_bounds", "audio_rights_gate"]


def validate_audio_cue_sheet(
    sheet: dict[str, Any],
    base: Path,
    *,
    check_files: bool = False,
) -> list[str]:
    require(sheet.get("version") == AUDIO_CUE_SHEET_VERSION, f"version must be {AUDIO_CUE_SHEET_VERSION}")
    require(nonempty(sheet.get("project_id")), "audio cue sheet project_id is required")
    duration_ms = sheet.get("duration_ms")
    require(positive_int(duration_ms), "audio cue sheet duration_ms must be positive")
    intent = sheet.get("director_intent")
    require(isinstance(intent, dict), "director_intent is required")
    for key in ("core_narrative", "audience_feeling", "rhythm_shape", "music_decision", "silence_strategy"):
        require(isinstance(intent.get(key), str), f"director_intent.{key} must be a string")
    priority = intent.get("sound_priority")
    require(isinstance(priority, list), "director_intent.sound_priority must be an array")
    require(
        all(item in AUDIO_LAYERS | {"source_audio"} for item in priority),
        "director_intent.sound_priority contains an invalid layer",
    )
    validate_mix_policy(sheet.get("mix_policy"))
    cues = sheet.get("cues")
    require(isinstance(cues, list), "audio cue sheet cues must be an array")
    resolved: list[dict[str, Any]] = []
    seen_cues: set[str] = set()
    for index, cue in enumerate(cues):
        prefix = f"cues[{index}]"
        require(isinstance(cue, dict), f"{prefix} must be an object")
        cue_id = cue.get("cue_id")
        require(nonempty(cue_id), f"{prefix}.cue_id is required")
        require(cue_id not in seen_cues, f"duplicate audio cue: {cue_id}")
        require(nonempty(cue.get("track_id")), f"{prefix}.track_id is required")
        require(nonempty(cue.get("asset_id")), f"{prefix}.asset_id is required")
        require(cue.get("layer") in AUDIO_LAYERS, f"{prefix}.layer is invalid")
        require(isinstance(cue.get("path"), str), f"{prefix}.path must be a string")
        for key in ("source_in_ms", "source_out_ms", "timeline_in_ms", "timeline_out_ms", "fade_in_ms", "fade_out_ms"):
            require(nonnegative_int(cue.get(key)), f"{prefix}.{key} must be non-negative")
        gain_db = cue.get("gain_db")
        require(isinstance(gain_db, (int, float)) and -96 <= gain_db <= 12, f"{prefix}.gain_db is invalid")
        require(isinstance(cue.get("duck_under_dialogue"), bool), f"{prefix}.duck_under_dialogue must be boolean")
        require(cue.get("status") in {"planned", "accepted", "structural_simulation", "blocked"}, f"{prefix}.status is invalid")
        require(isinstance(cue.get("review_evidence_path"), str), f"{prefix}.review_evidence_path must be a string")
        require(isinstance(cue.get("narrative_function"), str), f"{prefix}.narrative_function must be a string")
        require(isinstance(cue.get("sync_anchor"), str), f"{prefix}.sync_anchor must be a string")
        rights = cue.get("rights")
        require(isinstance(rights, dict), f"{prefix}.rights is required")
        require(
            rights.get("source_kind") in {"original", "user_provided", "licensed", "royalty_free", "structural_simulation"},
            f"{prefix}.rights.source_kind is invalid",
        )
        require(
            rights.get("usage_status") in {"pending", "cleared", "restricted", "simulation_only"},
            f"{prefix}.rights.usage_status is invalid",
        )
        for key in ("source_uri", "license_notes"):
            require(isinstance(rights.get(key), str), f"{prefix}.rights.{key} must be a string")
        if cue["status"] in RESOLVED_AUDIO_STATES:
            resolved.append(
                {
                    "track_id": cue.get("track_id"),
                    "cue_id": cue_id,
                    "asset_id": cue.get("asset_id"),
                    "layer": cue.get("layer"),
                    "path": cue.get("path"),
                    "source_in_ms": cue.get("source_in_ms"),
                    "source_out_ms": cue.get("source_out_ms"),
                    "timeline_in_ms": cue.get("timeline_in_ms"),
                    "timeline_out_ms": cue.get("timeline_out_ms"),
                    "gain_db": cue.get("gain_db"),
                    "fade_in_ms": cue.get("fade_in_ms"),
                    "fade_out_ms": cue.get("fade_out_ms"),
                    "duck_under_dialogue": cue.get("duck_under_dialogue"),
                    "status": cue.get("status"),
                    "review_evidence_path": cue.get("review_evidence_path"),
                    "rights_status": rights.get("usage_status"),
                }
            )
        seen_cues.add(str(cue_id))
    validate_audio_tracks(resolved, duration_ms, base, check_files=check_files, label="resolved_cues")
    review = sheet.get("review")
    require(isinstance(review, dict), "audio cue sheet review is required")
    require(review.get("ai_review") in {"pending", "passed", "failed"}, "audio cue sheet AI review is invalid")
    require(
        review.get("human_review") in {"pending", "approved", "rejected"},
        "audio cue sheet human review is invalid",
    )
    require(isinstance(review.get("review_note"), str), "audio cue sheet review_note must be a string")
    return [
        "director_intent_bound",
        "music_need_decision_recorded",
        "typed_audio_cues",
        "audio_rights_gate",
        "independent_audio_review",
    ]


def resolved_tracks_from_cue_sheet(sheet: dict[str, Any]) -> list[dict[str, Any]]:
    tracks: list[dict[str, Any]] = []
    for cue in sheet.get("cues", []):
        if not isinstance(cue, dict) or cue.get("status") not in RESOLVED_AUDIO_STATES:
            continue
        rights = cue.get("rights") if isinstance(cue.get("rights"), dict) else {}
        tracks.append(
            {
                "track_id": cue["track_id"],
                "cue_id": cue["cue_id"],
                "asset_id": cue["asset_id"],
                "layer": cue["layer"],
                "path": cue["path"],
                "source_in_ms": cue["source_in_ms"],
                "source_out_ms": cue["source_out_ms"],
                "timeline_in_ms": cue["timeline_in_ms"],
                "timeline_out_ms": cue["timeline_out_ms"],
                "gain_db": cue["gain_db"],
                "fade_in_ms": cue["fade_in_ms"],
                "fade_out_ms": cue["fade_out_ms"],
                "duck_under_dialogue": cue["duck_under_dialogue"],
                "status": cue["status"],
                "review_evidence_path": cue["review_evidence_path"],
                "rights_status": rights["usage_status"],
            }
        )
    return tracks


def validate_job(job: dict[str, Any], base: Path, check_files: bool = False) -> list[str]:
    require(job.get("version") == JOB_VERSION, f"version must be {JOB_VERSION}")
    for key in ("job_id", "project_id", "project_name", "script_text"):
        require(nonempty(job.get(key)), f"{key} is required")

    target = job.get("target")
    require(isinstance(target, dict), "target is required")
    for key in ("width", "height", "fps", "duration_ms"):
        require(positive_int(target.get(key)), f"target.{key} must be a positive integer")
    require(target["width"] <= 3840 and target["height"] <= 3840, "target dimensions exceed 3840")
    require(target["fps"] <= 60, "target.fps exceeds 60")

    primary = job.get("primary_audio")
    require(isinstance(primary, dict), "primary_audio is required")
    require(nonempty(primary.get("asset_id")), "primary_audio.asset_id is required")
    require(primary.get("role") in {"voiceover", "dialogue"}, "primary_audio.role is invalid")
    require(nonempty(primary.get("path")), "primary_audio.path is required")
    require(positive_int(primary.get("duration_ms")), "primary_audio.duration_ms must be positive")
    require(primary["duration_ms"] == target["duration_ms"], "primary audio and target duration must match")
    segments = primary.get("segments")
    require(isinstance(segments, list), "primary_audio.segments must be an array")
    validate_segments(segments, target["duration_ms"])
    if check_files:
        audio_path = resolve_media_path(base, primary["path"])
        require(audio_path.is_file(), f"primary audio file is missing: {audio_path}")

    mix_policy = job.get("mix_policy", default_mix_policy())
    validate_mix_policy(mix_policy)
    audio_tracks = job.get("audio_tracks", [])
    track_checks = validate_audio_tracks(
        audio_tracks,
        target["duration_ms"],
        base,
        check_files=check_files,
    )
    if audio_tracks:
        require(
            nonempty(job.get("audio_cue_sheet_path")),
            "audio_cue_sheet_path is required when audio_tracks are resolved",
        )

    beats = job.get("visual_beats")
    require(isinstance(beats, list) and beats, "visual_beats must not be empty")
    expected_start = 0
    seen_beats: set[str] = set()
    seen_candidates: set[str] = set()
    segment_ids = {item["segment_id"] for item in segments}
    for index, beat in enumerate(beats):
        prefix = f"visual_beats[{index}]"
        require(isinstance(beat, dict), f"{prefix} must be an object")
        beat_id = beat.get("visual_beat_id")
        require(nonempty(beat_id), f"{prefix}.visual_beat_id is required")
        require(beat_id not in seen_beats, f"duplicate visual beat: {beat_id}")
        require(beat.get("narration_segment_id") in segment_ids, f"{prefix} references an unknown narration segment")
        start_ms = beat.get("start_ms")
        end_ms = beat.get("end_ms")
        require(start_ms == expected_start, f"{prefix} does not continue the visual timeline at {expected_start}ms")
        require(positive_int(end_ms) and end_ms > start_ms, f"{prefix} has an invalid time range")
        require(end_ms <= target["duration_ms"], f"{prefix} exceeds target duration")
        for key in ("narration_text", "label", "visual_goal"):
            require(nonempty(beat.get(key)), f"{prefix}.{key} is required")
        require(beat.get("source_type") in {"visual_only", "talking_head"}, f"{prefix}.source_type is invalid")
        candidates = beat.get("candidates")
        require(isinstance(candidates, list) and candidates, f"{prefix}.candidates must not be empty")
        beat_duration = end_ms - start_ms
        for candidate_index, candidate in enumerate(candidates):
            candidate_prefix = f"{prefix}.candidates[{candidate_index}]"
            candidate_id = candidate.get("candidate_id")
            require(nonempty(candidate_id), f"{candidate_prefix}.candidate_id is required")
            require(candidate_id not in seen_candidates, f"candidate_id must be globally unique: {candidate_id}")
            require(nonempty(candidate.get("asset_id")), f"{candidate_prefix}.asset_id is required")
            require(nonempty(candidate.get("take_id")), f"{candidate_prefix}.take_id is required")
            require(
                candidate.get("review_status") in {"accepted", "structural_simulation"},
                f"{candidate_prefix}.review_status is invalid",
            )
            require(
                nonempty(candidate.get("review_evidence_path")),
                f"{candidate_prefix}.review_evidence_path is required",
            )
            require(nonempty(candidate.get("path")), f"{candidate_prefix}.path is required")
            source_in = candidate.get("source_in_ms")
            source_out = candidate.get("source_out_ms")
            require(nonnegative_int(source_in), f"{candidate_prefix}.source_in_ms must be non-negative")
            require(positive_int(source_out) and source_out > source_in, f"{candidate_prefix} has an invalid source range")
            require(source_out - source_in >= beat_duration, f"{candidate_prefix} is shorter than its visual beat")
            score = candidate.get("semantic_score")
            require(isinstance(score, (int, float)) and 0 <= score <= 1, f"{candidate_prefix}.semantic_score must be 0..1")
            require(isinstance(candidate.get("has_audio"), bool), f"{candidate_prefix}.has_audio must be boolean")
            if check_files:
                media_path = resolve_media_path(base, candidate["path"])
                require(media_path.is_file(), f"candidate media file is missing: {media_path}")
                if candidate["review_status"] == "accepted":
                    evidence_path = resolve_media_path(base, candidate["review_evidence_path"])
                    require(evidence_path.is_file(), f"candidate review evidence is missing: {evidence_path}")
            seen_candidates.add(candidate_id)
        seen_beats.add(beat_id)
        expected_start = end_ms
    require(expected_start == target["duration_ms"], "visual timeline does not cover target duration")

    cues = job.get("subtitle_cues")
    require(isinstance(cues, list), "subtitle_cues must be an array")
    for index, cue in enumerate(cues):
        require(nonnegative_int(cue.get("start_ms")), f"subtitle_cues[{index}].start_ms is invalid")
        require(
            positive_int(cue.get("end_ms"))
            and cue["end_ms"] > cue["start_ms"]
            and cue["end_ms"] <= target["duration_ms"],
            f"subtitle_cues[{index}] has an invalid time range",
        )
        require(nonempty(cue.get("text")), f"subtitle_cues[{index}].text is required")

    policy = job.get("render_policy")
    require(isinstance(policy, dict), "render_policy is required")
    require(policy.get("renderer") == "ffmpeg", "only the ffmpeg MVP renderer is available")
    require(policy.get("allowed_transitions") == ["cut"], "MVP supports hard cuts only")
    require(policy.get("require_continuous_timeline") is True, "continuous timeline validation is required")
    require(policy.get("require_probe_pass") is True, "ffprobe validation is required")
    require(isinstance(policy.get("allow_original_audio"), bool), "allow_original_audio must be boolean")
    if "export_stems" in policy:
        require(isinstance(policy.get("export_stems"), bool), "export_stems must be boolean")
    if policy.get("export_stems"):
        require(policy.get("stem_format") in {"mp3", "wav"}, "stem_format must be mp3 or wav")
    checks = [
        "closed_candidate_set",
        "continuous_visual_timeline",
        "source_ranges_cover_beats",
        "primary_audio_duration_match",
        "subtitle_bounds",
        "renderer_policy",
    ]
    if audio_tracks:
        checks.extend(track_checks)
    return checks


def compile_fast_aicut_input(job: dict[str, Any]) -> dict[str, Any]:
    requirements = []
    for beat in job["visual_beats"]:
        requirements.append(
            {
                "visual_beat_id": beat["visual_beat_id"],
                "narration_segment_id": beat["narration_segment_id"],
                "start_ms": beat["start_ms"],
                "end_ms": beat["end_ms"],
                "narration_text": beat["narration_text"],
                "selling_point": beat.get("selling_point", ""),
                "visual_goal": beat["visual_goal"],
                "source_type": beat["source_type"],
                "candidates": [
                    {
                        "id": candidate["candidate_id"],
                        "source_type": beat["source_type"],
                        "source_in_ms": candidate["source_in_ms"],
                        "source_out_ms": candidate["source_out_ms"],
                        "semantic_summary": candidate.get("semantic_summary", ""),
                        "semantic_score": candidate["semantic_score"],
                    }
                    for candidate in beat["candidates"]
                ],
            }
        )
    return {
        "contract": FAST_AICUT_CONTRACT,
        "product_name": job["project_name"],
        "script_text": job["script_text"],
        "requirements": requirements,
    }


def accept_fast_aicut_result(
    job: dict[str, Any],
    result: dict[str, Any],
    base: Path,
    *,
    source_mode: str = "external_sidecar",
) -> dict[str, Any]:
    raw_clips = result.get("clips")
    beats = job["visual_beats"]
    require(isinstance(raw_clips, list), "Fast-AICut result.clips must be an array")
    require(len(raw_clips) == len(beats), f"expected {len(beats)} choices, got {len(raw_clips)}")
    allow_original = job["render_policy"]["allow_original_audio"]
    resolved_clips = []
    for index, (choice, beat) in enumerate(zip(raw_clips, beats)):
        prefix = f"clips[{index}]"
        require(choice.get("visual_beat_id") == beat["visual_beat_id"], f"{prefix} is out of visual beat order")
        candidate_id = choice.get("candidate_id")
        candidate = next((item for item in beat["candidates"] if item["candidate_id"] == candidate_id), None)
        require(candidate is not None, f"{prefix} selects a candidate outside the closed set")
        source_in = choice.get("source_in_ms")
        source_out = choice.get("source_out_ms")
        beat_duration = beat["end_ms"] - beat["start_ms"]
        require(nonnegative_int(source_in), f"{prefix}.source_in_ms is invalid")
        require(positive_int(source_out) and source_out - source_in == beat_duration, f"{prefix} duration must match visual beat")
        require(
            source_in >= candidate["source_in_ms"] and source_out <= candidate["source_out_ms"],
            f"{prefix} source range is outside its candidate",
        )
        use_original = bool(candidate.get("default_use_original_audio", False))
        use_original = use_original and candidate["has_audio"] and allow_original
        resolved_clips.append(
            {
                "clip_id": f"clip_{index + 1:03d}",
                "visual_beat_id": beat["visual_beat_id"],
                "candidate_id": candidate_id,
                "asset_id": candidate["asset_id"],
                "take_id": candidate["take_id"],
                "review_status": candidate["review_status"],
                "review_evidence_path": candidate["review_evidence_path"],
                "path": candidate["path"],
                "source_in_ms": source_in,
                "source_out_ms": source_out,
                "timeline_in_ms": beat["start_ms"],
                "timeline_out_ms": beat["end_ms"],
                "label": str(choice.get("label") or beat["label"]).strip(),
                "visual_goal": str(choice.get("visual_goal") or beat["visual_goal"]).strip(),
                "source_type": beat["source_type"],
                "has_audio": candidate["has_audio"],
                "use_original_audio": use_original,
                "audio_gain_db": float(candidate.get("default_audio_gain_db", -24.0)),
                "transition": "cut",
                "handles": {
                    "head_ms": source_in - candidate["source_in_ms"],
                    "tail_ms": candidate["source_out_ms"] - source_out,
                },
            }
        )
    primary = job["primary_audio"]
    return {
        "version": PLAN_VERSION,
        "plan_id": f"{job['job_id']}_plan_001",
        "job_id": job["job_id"],
        "project_id": job["project_id"],
        "source_engine": {
            "name": "fast_aicut_sidecar",
            "contract": FAST_AICUT_CONTRACT,
            "mode": source_mode,
            "source_revision": "",
        },
        "timeline": dict(job["target"]),
        "primary_audio": {
            "asset_id": primary["asset_id"],
            "role": primary["role"],
            "path": primary["path"],
            "duration_ms": primary["duration_ms"],
            "segments": list(primary.get("segments", [])),
        },
        "audio_cue_sheet_path": str(job.get("audio_cue_sheet_path") or ""),
        "mix_policy": dict(job.get("mix_policy") or default_mix_policy()),
        "audio_tracks": [dict(track) for track in job.get("audio_tracks", [])],
        "clips": resolved_clips,
        "subtitle_cues": list(job["subtitle_cues"]),
        "render_policy": {
            "renderer": "ffmpeg",
            "require_probe_pass": True,
            "export_stems": bool(job["render_policy"].get("export_stems", False)),
            "stem_format": str(job["render_policy"].get("stem_format") or "mp3"),
        },
        "validation": {
            "status": "passed",
            "checks": [
                "fast_aicut_choice_count",
                "visual_beat_order",
                "closed_candidate_selection",
                "source_io_bounds",
                "continuous_timeline",
                "duration_match",
            ],
        },
        "review": {"ai_review": "pending", "human_review": "pending"},
    }


def validate_plan(plan: dict[str, Any], base: Path, check_files: bool = False) -> list[str]:
    require(plan.get("version") == PLAN_VERSION, f"version must be {PLAN_VERSION}")
    for key in ("plan_id", "job_id", "project_id"):
        require(nonempty(plan.get(key)), f"{key} is required")
    engine = plan.get("source_engine")
    require(isinstance(engine, dict), "source_engine is required")
    require(engine.get("name") == "fast_aicut_sidecar", "source_engine.name is invalid")
    require(engine.get("contract") == FAST_AICUT_CONTRACT, "source_engine.contract is invalid")
    require(engine.get("mode") in {"external_sidecar", "structural_simulation"}, "source_engine.mode is invalid")
    timeline = plan.get("timeline")
    require(isinstance(timeline, dict), "timeline is required")
    for key in ("width", "height", "fps", "duration_ms"):
        require(positive_int(timeline.get(key)), f"timeline.{key} must be a positive integer")
    primary = plan.get("primary_audio")
    require(isinstance(primary, dict), "primary_audio is required")
    require(primary.get("role") in {"voiceover", "dialogue"}, "primary_audio.role is invalid")
    require(primary.get("duration_ms") == timeline["duration_ms"], "primary audio duration must match timeline")
    require(nonempty(primary.get("path")), "primary_audio.path is required")
    if "segments" in primary:
        require(isinstance(primary.get("segments"), list), "primary_audio.segments must be an array")
        validate_segments(primary["segments"], timeline["duration_ms"])
    if check_files:
        require(resolve_media_path(base, primary["path"]).is_file(), "primary audio file is missing")

    validate_mix_policy(plan.get("mix_policy", default_mix_policy()))
    audio_tracks = plan.get("audio_tracks", [])
    track_checks = validate_audio_tracks(
        audio_tracks,
        timeline["duration_ms"],
        base,
        check_files=check_files,
    )
    if audio_tracks:
        require(
            nonempty(plan.get("audio_cue_sheet_path")),
            "audio_cue_sheet_path is required when audio_tracks are present",
        )

    clips = plan.get("clips")
    require(isinstance(clips, list) and clips, "clips must not be empty")
    expected_start = 0
    seen_beats: set[str] = set()
    for index, clip in enumerate(clips):
        prefix = f"clips[{index}]"
        require(clip.get("timeline_in_ms") == expected_start, f"{prefix} does not continue the timeline")
        source_in = clip.get("source_in_ms")
        source_out = clip.get("source_out_ms")
        timeline_in = clip.get("timeline_in_ms")
        timeline_out = clip.get("timeline_out_ms")
        require(nonnegative_int(source_in), f"{prefix}.source_in_ms is invalid")
        require(positive_int(source_out) and source_out > source_in, f"{prefix} source range is invalid")
        require(positive_int(timeline_out) and timeline_out > timeline_in, f"{prefix} timeline range is invalid")
        require(source_out - source_in == timeline_out - timeline_in, f"{prefix} source/timeline duration mismatch")
        beat_id = clip.get("visual_beat_id")
        require(nonempty(beat_id) and beat_id not in seen_beats, f"{prefix}.visual_beat_id is invalid")
        require(clip.get("transition") == "cut", f"{prefix} uses an unsupported transition")
        require(nonempty(clip.get("path")), f"{prefix}.path is required")
        require(nonempty(clip.get("take_id")), f"{prefix}.take_id is required")
        require(
            clip.get("review_status") in {"accepted", "structural_simulation"},
            f"{prefix}.review_status is invalid",
        )
        require(nonempty(clip.get("review_evidence_path")), f"{prefix}.review_evidence_path is required")
        require(isinstance(clip.get("has_audio"), bool), f"{prefix}.has_audio must be boolean")
        require(isinstance(clip.get("use_original_audio"), bool), f"{prefix}.use_original_audio must be boolean")
        if clip["use_original_audio"]:
            require(clip["has_audio"], f"{prefix} cannot use missing original audio")
        if check_files:
            require(resolve_media_path(base, clip["path"]).is_file(), f"{prefix} media file is missing")
            if clip["review_status"] == "accepted":
                require(
                    resolve_media_path(base, clip["review_evidence_path"]).is_file(),
                    f"{prefix} review evidence is missing",
                )
        seen_beats.add(beat_id)
        expected_start = timeline_out
    require(expected_start == timeline["duration_ms"], "clips do not cover timeline duration")

    cues = plan.get("subtitle_cues")
    require(isinstance(cues, list), "subtitle_cues must be an array")
    for index, cue in enumerate(cues):
        require(nonnegative_int(cue.get("start_ms")), f"subtitle_cues[{index}].start_ms is invalid")
        require(
            positive_int(cue.get("end_ms"))
            and cue["end_ms"] > cue["start_ms"]
            and cue["end_ms"] <= timeline["duration_ms"],
            f"subtitle_cues[{index}] has an invalid time range",
        )
        require(nonempty(cue.get("text")), f"subtitle_cues[{index}].text is required")
    policy = plan.get("render_policy")
    require(isinstance(policy, dict) and policy.get("renderer") == "ffmpeg", "render_policy.renderer is invalid")
    require(policy.get("require_probe_pass") is True, "ffprobe validation is required")
    if "export_stems" in policy:
        require(isinstance(policy.get("export_stems"), bool), "render_policy.export_stems must be boolean")
    if policy.get("export_stems"):
        require(policy.get("stem_format") in {"mp3", "wav"}, "render_policy.stem_format is invalid")
    validation = plan.get("validation")
    require(isinstance(validation, dict) and validation.get("status") == "passed", "plan deterministic validation has not passed")
    review = plan.get("review")
    require(isinstance(review, dict), "review state is required")
    checks = [
        "source_engine_contract",
        "continuous_timeline",
        "source_timeline_duration_match",
        "media_binding",
        "subtitle_bounds",
        "probe_required",
    ]
    if audio_tracks:
        checks.extend(track_checks)
    return checks


def run_command(args: list[str], cwd: Path | None = None) -> str:
    completed = subprocess.run(
        args,
        cwd=cwd,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if completed.returncode != 0:
        tail = completed.stdout[-8000:]
        raise ContractError(f"command failed ({completed.returncode}): {' '.join(args)}\n{tail}")
    return completed.stdout


def milliseconds_as_seconds(value: int) -> str:
    return f"{value / 1000:.3f}"


def srt_timestamp(value: int) -> str:
    hours, remainder = divmod(value, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"


def write_srt(path: Path, cues: list[dict[str, Any]]) -> None:
    lines: list[str] = []
    for index, cue in enumerate(cues, 1):
        text = str(cue["text"]).replace("\r", " ").replace("\n", " ").strip()
        lines.extend(
            [
                str(index),
                f"{srt_timestamp(cue['start_ms'])} --> {srt_timestamp(cue['end_ms'])}",
                text,
                "",
            ]
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def ffmpeg_has_filter(name: str) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    completed = subprocess.run(
        [ffmpeg, "-hide_banner", "-filters"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return any(
        line.split() and line.split()[1] == name
        for line in completed.stdout.splitlines()
        if len(line.split()) >= 2
    )


def probe_media(path: Path) -> dict[str, Any]:
    raw = run_command(
        [
            shutil.which("ffprobe") or "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size:stream=codec_type,width,height",
            "-of",
            "json",
            str(path),
        ]
    )
    info = json.loads(raw)
    streams = info.get("streams", [])
    video = next((item for item in streams if item.get("codec_type") == "video"), {})
    has_audio = any(item.get("codec_type") == "audio" for item in streams)
    has_subtitles = any(item.get("codec_type") == "subtitle" for item in streams)
    return {
        "path": str(path),
        "duration_ms": round(float(info.get("format", {}).get("duration", 0)) * 1000),
        "file_size_bytes": int(info.get("format", {}).get("size", 0)),
        "width": int(video.get("width", 0)),
        "height": int(video.get("height", 0)),
        "has_audio": has_audio,
        "has_subtitles": has_subtitles,
    }


def audio_track_filter(
    track: dict[str, Any],
    input_index: int,
    output_label: str,
    full_duration_ms: int,
) -> str:
    source_duration_ms = track["source_out_ms"] - track["source_in_ms"]
    parts = [
        f"[{input_index}:a:0]",
        f"atrim=start={milliseconds_as_seconds(track['source_in_ms'])}:"
        f"duration={milliseconds_as_seconds(source_duration_ms)}",
        "asetpts=PTS-STARTPTS",
        "aresample=48000",
        "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo",
        f"volume={float(track['gain_db']):.3f}dB",
    ]
    fade_in = int(track.get("fade_in_ms", 0))
    fade_out = int(track.get("fade_out_ms", 0))
    if fade_in:
        parts.append(f"afade=t=in:st=0:d={milliseconds_as_seconds(fade_in)}")
    if fade_out:
        fade_start = max(0, source_duration_ms - fade_out)
        parts.append(
            f"afade=t=out:st={milliseconds_as_seconds(fade_start)}:"
            f"d={milliseconds_as_seconds(fade_out)}"
        )
    if track["timeline_in_ms"]:
        parts.append(f"adelay={track['timeline_in_ms']}:all=1")
    parts.extend(
        [
            "apad",
            f"atrim=duration={milliseconds_as_seconds(full_duration_ms)}",
            f"asetpts=PTS-STARTPTS[{output_label}]",
        ]
    )
    return parts[0] + ",".join(parts[1:])


def audio_output_codec_args(stem_format: str) -> list[str]:
    if stem_format == "wav":
        return ["-c:a", "pcm_s24le", "-ar", "48000", "-ac", "2"]
    return ["-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "2"]


def render_track_bus(
    tracks: list[dict[str, Any]],
    output: Path,
    base: Path,
    duration_ms: int,
    *,
    true_peak_db: float,
) -> dict[str, Any]:
    if not tracks:
        return {"status": "not_created", "reason": "no_resolved_tracks"}
    ffmpeg = shutil.which("ffmpeg")
    require(ffmpeg is not None, "ffmpeg is required for stem rendering")
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    for track in tracks:
        args.extend(["-i", str(resolve_media_path(base, track["path"]))])
    filters: list[str] = []
    labels: list[str] = []
    for index, track in enumerate(tracks):
        label = f"stem_track_{index}"
        filters.append(audio_track_filter(track, index, label, duration_ms))
        labels.append(f"[{label}]")
    limiter = max(0.0625, min(1.0, 10 ** (float(true_peak_db) / 20)))
    if len(labels) == 1:
        filters.append(f"{labels[0]}alimiter=limit={limiter:.6f}[stem]")
    else:
        filters.append(
            f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:"
            f"dropout_transition=0:normalize=0,alimiter=limit={limiter:.6f}[stem]"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    args.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[stem]",
            "-t",
            milliseconds_as_seconds(duration_ms),
            *audio_output_codec_args(output.suffix.lower().lstrip(".")),
            str(output),
        ]
    )
    run_command(args)
    probe = probe_media(output)
    require(probe["has_audio"] and probe["file_size_bytes"] > 0, f"stem render failed: {output}")
    return {"status": "created", "path": str(output), "probe": probe}


def render_audio_stems(
    plan: dict[str, Any],
    final_output: Path,
    stem_dir: Path,
    base: Path,
) -> dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    require(ffmpeg is not None, "ffmpeg is required for stem rendering")
    stem_dir.mkdir(parents=True, exist_ok=True)
    stem_format = str(plan["render_policy"].get("stem_format") or "mp3")
    extension = "wav" if stem_format == "wav" else "mp3"
    duration_ms = int(plan["timeline"]["duration_ms"])
    mix_policy = plan.get("mix_policy") or default_mix_policy()
    true_peak_db = float(mix_policy["true_peak_db"])
    result: dict[str, Any] = {}

    final_mix = stem_dir / f"final_mix.{extension}"
    extract_args = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(final_output),
        "-vn",
        "-map",
        "0:a:0",
        *audio_output_codec_args(extension),
        str(final_mix),
    ]
    run_command(extract_args)
    result["final_mix"] = {
        "status": "created",
        "path": str(final_mix),
        "probe": probe_media(final_mix),
    }

    primary = plan["primary_audio"]
    dialogue_voice = stem_dir / f"dialogue_voice.{extension}"
    primary_args = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(resolve_media_path(base, primary["path"])),
        "-af",
        (
            "aresample=48000,"
            "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"apad,atrim=duration={milliseconds_as_seconds(duration_ms)},asetpts=PTS-STARTPTS"
        ),
        *audio_output_codec_args(extension),
        str(dialogue_voice),
    ]
    run_command(primary_args)
    result["dialogue_voice"] = {
        "status": "created",
        "path": str(dialogue_voice),
        "probe": probe_media(dialogue_voice),
    }

    tracks = [track for track in plan.get("audio_tracks", []) if isinstance(track, dict)]
    result["bgm"] = render_track_bus(
        [track for track in tracks if track.get("layer") == "music"],
        stem_dir / f"bgm_only.{extension}",
        base,
        duration_ms,
        true_peak_db=true_peak_db,
    )
    result["sound_effects"] = render_track_bus(
        [track for track in tracks if track.get("layer") in {"foley", "atmos", "vfx"}],
        stem_dir / f"sfx_only.{extension}",
        base,
        duration_ms,
        true_peak_db=true_peak_db,
    )
    result["classification"] = "editable audio buses; final creative approval pending"
    return result


def render_plan(
    plan: dict[str, Any],
    output: Path,
    work_dir: Path,
    base: Path | None = None,
    stem_dir: Path | None = None,
) -> dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    require(ffmpeg is not None and ffprobe is not None, "ffmpeg and ffprobe are required")
    media_base = base or Path.cwd()
    validate_plan(plan, media_base, check_files=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)

    clips = plan["clips"]
    timeline = plan["timeline"]
    audio_tracks = [track for track in plan.get("audio_tracks", []) if isinstance(track, dict)]
    mix_policy = plan.get("mix_policy") or default_mix_policy()
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    for clip in clips:
        args.extend(
            [
                "-ss",
                milliseconds_as_seconds(clip["source_in_ms"]),
                "-t",
                milliseconds_as_seconds(clip["source_out_ms"] - clip["source_in_ms"]),
                "-i",
                str(resolve_media_path(media_base, clip["path"])),
            ]
        )
    args.extend(["-i", str(resolve_media_path(media_base, plan["primary_audio"]["path"]))])
    for track in audio_tracks:
        args.extend(["-i", str(resolve_media_path(media_base, track["path"]))])

    filters: list[str] = []
    video_inputs: list[str] = []
    original_audio_inputs: list[str] = []
    has_original = any(item["use_original_audio"] and item["has_audio"] for item in clips)
    for index, clip in enumerate(clips):
        duration = milliseconds_as_seconds(clip["source_out_ms"] - clip["source_in_ms"])
        filters.append(
            f"[{index}:v:0]trim=start=0:duration={duration},setpts=PTS-STARTPTS,"
            f"scale={timeline['width']}:{timeline['height']}:force_original_aspect_ratio=increase,"
            f"crop={timeline['width']}:{timeline['height']},setsar=1,fps={timeline['fps']},"
            f"format=yuv420p[v{index}]"
        )
        video_inputs.append(f"[v{index}]")
        if has_original:
            if clip["use_original_audio"] and clip["has_audio"]:
                filters.append(
                    f"[{index}:a:0]atrim=start=0:duration={duration},asetpts=PTS-STARTPTS,"
                    f"aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:"
                    f"channel_layouts=stereo,volume={clip['audio_gain_db']:.3f}dB[oa{index}]"
                )
            else:
                filters.append(
                    f"anullsrc=channel_layout=stereo:sample_rate=48000,"
                    f"atrim=duration={duration},asetpts=PTS-STARTPTS[oa{index}]"
                )
            original_audio_inputs.append(f"[oa{index}]")
    filters.append(f"{''.join(video_inputs)}concat=n={len(clips)}:v=1:a=0[video]")
    video_output = "[video]"

    cues = plan["subtitle_cues"]
    subtitle_mode = "none"
    soft_subtitle_index: int | None = None
    if cues:
        subtitle_path = work_dir / "subtitles.srt"
        write_srt(subtitle_path, cues)
        if ffmpeg_has_filter("subtitles"):
            filters.append("[video]subtitles=filename=subtitles.srt[video_with_subtitles]")
            video_output = "[video_with_subtitles]"
            subtitle_mode = "burned_libass"
        else:
            args.extend(["-i", str(subtitle_path)])
            soft_subtitle_index = len(clips) + 1 + len(audio_tracks)
            subtitle_mode = "soft_mov_text"

    primary_index = len(clips)
    duration = milliseconds_as_seconds(timeline["duration_ms"])
    filters.append(
        f"[{primary_index}:a:0]aresample=48000,"
        f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"apad,atrim=duration={duration},asetpts=PTS-STARTPTS[primary_raw]"
    )
    ducking_policy = mix_policy["ducking"]
    ducked_track_indexes = [
        index
        for index, track in enumerate(audio_tracks)
        if track.get("layer") == "music"
        and track.get("duck_under_dialogue")
        and ducking_policy.get("enabled")
        and mix_policy.get("dialogue_priority")
    ]
    primary_mix_label = "primary_raw"
    sidechain_labels: dict[int, str] = {}
    if ducked_track_indexes:
        split_labels = ["primary_mix"] + [
            f"primary_sidechain_{index}" for index in ducked_track_indexes
        ]
        filters.append(
            f"[primary_raw]asplit={len(split_labels)}"
            f"{''.join(f'[{label}]' for label in split_labels)}"
        )
        primary_mix_label = "primary_mix"
        sidechain_labels = {
            track_index: f"primary_sidechain_{track_index}"
            for track_index in ducked_track_indexes
        }

    mix_inputs = [f"[{primary_mix_label}]"]
    if has_original:
        filters.append(
            f"{''.join(original_audio_inputs)}concat=n={len(clips)}:v=0:a=1[original_audio]"
        )
        mix_inputs.append("[original_audio]")

    track_input_start = len(clips) + 1
    for index, track in enumerate(audio_tracks):
        raw_label = f"audio_track_{index}_raw"
        filters.append(
            audio_track_filter(
                track,
                track_input_start + index,
                raw_label,
                timeline["duration_ms"],
            )
        )
        if index in sidechain_labels:
            output_label = f"audio_track_{index}_ducked"
            filters.append(
                f"[{raw_label}][{sidechain_labels[index]}]"
                "sidechaincompress="
                f"threshold={float(ducking_policy['threshold']):.6f}:"
                f"ratio={float(ducking_policy['ratio']):.3f}:"
                f"attack={int(ducking_policy['attack_ms'])}:"
                f"release={int(ducking_policy['release_ms'])}"
                f"[{output_label}]"
            )
            mix_inputs.append(f"[{output_label}]")
        else:
            mix_inputs.append(f"[{raw_label}]")

    limiter = max(0.0625, min(1.0, 10 ** (float(mix_policy["true_peak_db"]) / 20)))
    if len(mix_inputs) == 1:
        filters.append(f"{mix_inputs[0]}alimiter=limit={limiter:.6f}[audio]")
    else:
        filters.append(
            f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:"
            f"dropout_transition=0:normalize=0,"
            f"alimiter=limit={limiter:.6f}[audio]"
        )
    audio_output = "[audio]"

    args.extend(["-filter_complex", ";".join(filters), "-map", video_output, "-map", audio_output])
    if soft_subtitle_index is not None:
        args.extend(
            [
                "-map",
                f"{soft_subtitle_index}:s:0",
                "-c:s",
                "mov_text",
                "-metadata:s:s:0",
                "language=zho",
            ]
        )
    args.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-t",
            duration,
            "-movflags",
            "+faststart",
            str(output),
        ]
    )
    run_command(args, cwd=work_dir)
    probe = probe_media(output)
    require(probe["file_size_bytes"] > 0, "render output is empty")
    require(probe["width"] == timeline["width"], "render width does not match plan")
    require(probe["height"] == timeline["height"], "render height does not match plan")
    require(abs(probe["duration_ms"] - timeline["duration_ms"]) <= 500, "render duration differs by more than 500ms")
    require(probe["has_audio"], "render output has no audio stream")
    if cues:
        require(
            subtitle_mode == "burned_libass" or probe["has_subtitles"],
            "render output lost its subtitle cues",
        )
    probe["subtitle_mode"] = subtitle_mode
    probe["audio_mix"] = {
        "primary_role": plan["primary_audio"]["role"],
        "resolved_track_count": len(audio_tracks),
        "layers": sorted({str(track.get("layer")) for track in audio_tracks}),
        "dialogue_priority": bool(mix_policy["dialogue_priority"]),
        "ducked_music_track_count": len(ducked_track_indexes),
        "target_lufs_intent": float(mix_policy["target_lufs"]),
        "true_peak_limiter_db": float(mix_policy["true_peak_db"]),
        "loudness_certification": "not_measured_two_pass",
    }
    if plan["render_policy"].get("export_stems"):
        resolved_stem_dir = stem_dir or output.parent / f"{output.stem}_stems"
        probe["stems"] = render_audio_stems(plan, output, resolved_stem_dir, media_base)
    return probe


def first_line(command: str, *args: str) -> str:
    executable = shutil.which(command)
    if not executable:
        return ""
    completed = subprocess.run(
        [executable, *args],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return completed.stdout.splitlines()[0] if completed.stdout.splitlines() else ""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_source(source: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "path": str(source),
        "kind": "missing",
        "sha256": "",
        "path_safety": "not_checked",
        "license_file": "not_found",
        "windows_bindings": [],
        "portable_core_evidence": [],
    }
    names: list[str] = []
    file_reader: Any = None
    if source.is_file() and source.suffix.lower() == ".zip":
        result["kind"] = "zip"
        result["sha256"] = sha256_file(source)
        archive = zipfile.ZipFile(source)
        names = archive.namelist()
        unsafe = [
            name
            for name in names
            if Path(name).is_absolute() or ".." in Path(name).parts
        ]
        result["path_safety"] = "failed" if unsafe else "passed"

        def file_reader(name: str) -> str:
            try:
                return archive.read(name).decode("utf-8", errors="ignore")
            except KeyError:
                return ""

    elif source.is_dir():
        result["kind"] = "directory"
        names = [str(path.relative_to(source)) for path in source.rglob("*") if path.is_file()]
        result["path_safety"] = "passed"

        def file_reader(name: str) -> str:
            path = source / name
            return path.read_text(encoding="utf-8", errors="ignore") if path.is_file() else ""

    else:
        return result

    lower_names = [name.lower() for name in names]
    license_name = next(
        (
            names[index]
            for index, name in enumerate(lower_names)
            if Path(name).name in {"license", "license.md", "license.txt", "copying", "copying.txt"}
        ),
        "",
    )
    result["license_file"] = license_name or "not_found"
    windows_tokens = {
        "powershell_scripts": [name for name in names if name.lower().endswith(".ps1")],
        "windows_executables": [name for name in names if name.lower().endswith(".exe")],
        "windows_installer": [name for name in names if name.lower().endswith(".iss")],
    }
    result["windows_bindings"] = [
        {"kind": key, "count": len(value), "examples": value[:4]}
        for key, value in windows_tokens.items()
        if value
    ]
    go_mod_name = next((name for name in names if Path(name).name == "go.mod"), "")
    package_lock_name = next((name for name in names if name.endswith("apps/web/package-lock.json")), "")
    render_name = next((name for name in names if name.endswith("internal/ffmpeg/render.go")), "")
    if go_mod_name:
        go_mod = file_reader(go_mod_name)
        go_line = next((line.strip() for line in go_mod.splitlines() if line.startswith("go ")), "")
        result["portable_core_evidence"].append({"go_module": go_line})
    if package_lock_name:
        lock = file_reader(package_lock_name)
        result["portable_core_evidence"].append(
            {"darwin_arm64_frontend_package": "@esbuild/darwin-arm64" in lock}
        )
    if render_name:
        render_source = file_reader(render_name)
        result["portable_core_evidence"].append(
            {"ffmpeg_argument_array_execution": "exec.CommandContext" in render_source}
        )
    if source.is_file() and source.suffix.lower() == ".zip":
        archive.close()
    return result


def doctor_report(source: Path | None) -> dict[str, Any]:
    tools = {
        "go": {"available": shutil.which("go") is not None, "version": first_line("go", "version")},
        "node": {"available": shutil.which("node") is not None, "version": first_line("node", "--version")},
        "npm": {"available": shutil.which("npm") is not None, "version": first_line("npm", "--version")},
        "ffmpeg": {"available": shutil.which("ffmpeg") is not None, "version": first_line("ffmpeg", "-version")},
        "ffprobe": {"available": shutil.which("ffprobe") is not None, "version": first_line("ffprobe", "-version")},
        "docker": {"available": shutil.which("docker") is not None, "version": first_line("docker", "--version")},
    }
    is_mac = sys.platform == "darwin"
    source_report = inspect_source(source) if source else None
    blockers = []
    if not tools["ffmpeg"]["available"] or not tools["ffprobe"]["available"]:
        blockers.append("local_ffmpeg_render")
    if not tools["go"]["available"]:
        blockers.append("fast_aicut_go_services")
    if not tools["docker"]["available"]:
        blockers.append("fast_aicut_full_compose_stack")
    return {
        "report_version": "zaomeng.auto_edit_doctor.v1",
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "mac_apple_silicon": is_mac and platform.machine() == "arm64",
        },
        "tools": tools,
        "source": source_report,
        "runtime_routes": {
            "windows": {
                "role": "primary_full_stack",
                "strategy": "use the independently maintained GPL-3.0 Fast-AICut stack and Windows local agent behind the shared contract",
            },
            "macos": {
                "role": "portable_companion",
                "strategy": "reuse the shared contract and FFmpeg renderer; replace PowerShell/local-agent/CUDA ASR adapters",
                "ffmpeg_ready": tools["ffmpeg"]["available"] and tools["ffprobe"]["available"],
                "frontend_build_prerequisite_ready": tools["node"]["available"] and tools["npm"]["available"],
            },
        },
        "current_blockers": blockers,
        "license_gate": (
            "source has no detected license file; keep it as an unlicensed external sidecar and do not redistribute"
            if source_report and source_report["license_file"] == "not_found"
            else "keep detected third-party source external; review its exact license and revision before redistribution or bundling"
        ),
    }


def create_fixture_video(path: Path, color: str, duration_ms: int, with_audio: bool) -> None:
    ffmpeg = shutil.which("ffmpeg")
    require(ffmpeg is not None, "ffmpeg is required for simulation")
    duration = milliseconds_as_seconds(duration_ms)
    args = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s=320x568:r=30:d={duration}",
    ]
    if with_audio:
        args.extend(["-f", "lavfi", "-i", f"sine=frequency=220:duration={duration}"])
        args.extend(["-shortest", "-c:a", "aac", "-b:a", "96k"])
    else:
        args.append("-an")
    args.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)])
    run_command(args)


def create_fixture_audio(path: Path, duration_ms: int, frequency: int) -> None:
    ffmpeg = shutil.which("ffmpeg")
    require(ffmpeg is not None, "ffmpeg is required for simulation")
    run_command(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={frequency}:duration={milliseconds_as_seconds(duration_ms)}",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(path),
        ]
    )


def simulation_job(case_name: str, root: Path) -> dict[str, Any]:
    if case_name == "commercial":
        durations = [700, 700, 700]
        colors = ["#db5b34", "#2e78c7", "#f0c34a"]
        role = "voiceover"
        with_audio = False
        allow_original = False
        texts = ["第一眼建立产品", "第二拍展示动作", "最后一拍完成回收"]
    elif case_name == "narrative":
        durations = [900, 1100, 1000]
        colors = ["#203050", "#7b3045", "#2f6047"]
        role = "dialogue"
        with_audio = True
        allow_original = True
        texts = ["人物进入沉默空间", "冲突在中段发生", "结果镜头稳定落下"]
    else:
        raise ContractError(f"unknown simulation case: {case_name}")

    media_dir = root / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    duration_ms = sum(durations)
    primary_path = media_dir / "primary.wav"
    create_fixture_audio(primary_path, duration_ms, 440 if case_name == "commercial" else 330)
    bgm_path = media_dir / "bgm.wav"
    sfx_path = media_dir / "sfx.wav"
    create_fixture_audio(bgm_path, duration_ms, 180 if case_name == "commercial" else 140)
    sfx_duration_ms = min(400, durations[0])
    create_fixture_audio(sfx_path, sfx_duration_ms, 880 if case_name == "commercial" else 660)

    segments = []
    beats = []
    cues = []
    cursor = 0
    for index, (clip_duration, color, text) in enumerate(zip(durations, colors, texts), 1):
        path = media_dir / f"source_{index:02d}.mp4"
        create_fixture_video(path, color, clip_duration + 400, with_audio)
        start = cursor
        end = cursor + clip_duration
        segment_id = f"nar_{index:03d}"
        candidate_id = f"candidate_{index:03d}"
        segments.append({"segment_id": segment_id, "start_ms": start, "end_ms": end, "text": text})
        beats.append(
            {
                "visual_beat_id": f"beat_{index:03d}",
                "narration_segment_id": segment_id,
                "start_ms": start,
                "end_ms": end,
                "narration_text": text,
                "label": f"节拍{index}",
                "selling_point": "" if case_name == "narrative" else f"卖点{index}",
                "visual_goal": text,
                "source_type": "visual_only",
                "candidates": [
                    {
                        "candidate_id": candidate_id,
                        "asset_id": f"asset_{index:03d}",
                        "take_id": f"simulation_take_{index:03d}",
                        "review_status": "structural_simulation",
                        "review_evidence_path": "simulation_only",
                        "path": str(path),
                        "source_in_ms": 0,
                        "source_out_ms": clip_duration + 400,
                        "semantic_summary": text,
                        "semantic_score": 0.95 - index * 0.01,
                        "has_audio": with_audio,
                        "default_use_original_audio": with_audio,
                        "default_audio_gain_db": -30.0,
                    }
                ],
            }
        )
        cues.append({"start_ms": start, "end_ms": end, "text": text})
        cursor = end
    cue_sheet = {
        "version": AUDIO_CUE_SHEET_VERSION,
        "project_id": f"simulation_{case_name}",
        "duration_ms": duration_ms,
        "director_intent": {
            "core_narrative": "验证音乐、动作音效与画面节拍可被确定性编排",
            "audience_feeling": "结构测试，不代表创意样片",
            "rhythm_shape": "三段递进",
            "music_decision": "使用合成音作为BGM占位，只验证多轨管线",
            "silence_strategy": "不验证创意静音",
            "sound_priority": ["dialogue", "foley", "music"],
        },
        "mix_policy": default_mix_policy(),
        "cues": [
            {
                "cue_id": "cue_music_001",
                "track_id": "track_music_001",
                "asset_id": "simulation_bgm",
                "layer": "music",
                "path": str(bgm_path),
                "source_in_ms": 0,
                "source_out_ms": duration_ms,
                "timeline_in_ms": 0,
                "timeline_out_ms": duration_ms,
                "narrative_function": "验证全片BGM与对白避让",
                "sync_anchor": "全片",
                "gain_db": -24.0,
                "fade_in_ms": min(200, duration_ms // 4),
                "fade_out_ms": min(300, duration_ms // 4),
                "duck_under_dialogue": True,
                "status": "structural_simulation",
                "review_evidence_path": "simulation_only",
                "rights": {
                    "source_kind": "structural_simulation",
                    "usage_status": "simulation_only",
                    "source_uri": "",
                    "license_notes": "local FFmpeg sine fixture",
                },
            },
            {
                "cue_id": "cue_foley_001",
                "track_id": "track_foley_001",
                "asset_id": "simulation_sfx",
                "layer": "foley",
                "path": str(sfx_path),
                "source_in_ms": 0,
                "source_out_ms": sfx_duration_ms,
                "timeline_in_ms": durations[0] - sfx_duration_ms,
                "timeline_out_ms": durations[0],
                "narrative_function": "验证动作落点音效",
                "sync_anchor": "第一段结束",
                "gain_db": -18.0,
                "fade_in_ms": 10,
                "fade_out_ms": 50,
                "duck_under_dialogue": False,
                "status": "structural_simulation",
                "review_evidence_path": "simulation_only",
                "rights": {
                    "source_kind": "structural_simulation",
                    "usage_status": "simulation_only",
                    "source_uri": "",
                    "license_notes": "local FFmpeg sine fixture",
                },
            },
        ],
        "review": {
            "ai_review": "pending",
            "human_review": "pending",
            "review_note": "结构模拟，不执行创意审核",
        },
    }
    cue_sheet_path = root / "audio_cue_sheet.json"
    write_json(cue_sheet_path, cue_sheet)
    validate_audio_cue_sheet(cue_sheet, root, check_files=True)
    return {
        "version": JOB_VERSION,
        "job_id": f"simulation_{case_name}",
        "project_id": f"simulation_{case_name}",
        "project_name": f"{case_name} structural simulation",
        "script_text": "。".join(texts) + "。",
        "audio_cue_sheet_path": cue_sheet_path.name,
        "target": {"width": 360, "height": 640, "fps": 30, "duration_ms": duration_ms},
        "primary_audio": {
            "asset_id": "primary_audio",
            "role": role,
            "path": str(primary_path),
            "duration_ms": duration_ms,
            "segments": segments,
        },
        "visual_beats": beats,
        "mix_policy": cue_sheet["mix_policy"],
        "audio_tracks": resolved_tracks_from_cue_sheet(cue_sheet),
        "subtitle_cues": cues,
        "render_policy": {
            "renderer": "ffmpeg",
            "allowed_transitions": ["cut"],
            "allow_original_audio": allow_original,
            "export_stems": True,
            "stem_format": "mp3",
            "require_continuous_timeline": True,
            "require_probe_pass": True,
        },
    }


def simulate_case(case_name: str, root: Path) -> dict[str, Any]:
    case_dir = root / case_name
    case_dir.mkdir(parents=True, exist_ok=True)
    job = simulation_job(case_name, case_dir)
    validate_job(job, case_dir, check_files=True)
    planner_input = compile_fast_aicut_input(job)
    result = {
        "clips": [
            {
                "visual_beat_id": beat["visual_beat_id"],
                "candidate_id": beat["candidates"][0]["candidate_id"],
                "source_in_ms": beat["candidates"][0]["source_in_ms"],
                "source_out_ms": beat["candidates"][0]["source_in_ms"] + beat["end_ms"] - beat["start_ms"],
                "label": beat["label"],
                "visual_goal": beat["visual_goal"],
            }
            for beat in job["visual_beats"]
        ]
    }
    plan = accept_fast_aicut_result(job, result, case_dir, source_mode="structural_simulation")
    validate_plan(plan, case_dir, check_files=True)
    write_json(case_dir / "auto_edit_job.json", job)
    write_json(case_dir / "fast_aicut_input.json", planner_input)
    write_json(case_dir / "fast_aicut_result.json", result)
    write_json(case_dir / "edit_plan.json", plan)
    probe = render_plan(plan, case_dir / "final.mp4", case_dir / "render_work", case_dir)
    report = {
        "case": case_name,
        "classification": "zero-cost structural simulation",
        "real_provider_generation": False,
        "contract_validation": "passed",
        "ffmpeg_render": "passed",
        "ffprobe_validation": "passed",
        "output": probe,
        "human_creative_approval": "not_performed",
    }
    write_json(case_dir / "simulation_report.json", report)
    return report


def command_doctor(args: argparse.Namespace) -> None:
    report = doctor_report(Path(args.source).expanduser().resolve() if args.source else None)
    if args.output:
        write_json(Path(args.output).expanduser().resolve(), report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


def command_validate_job(args: argparse.Namespace) -> None:
    path = Path(args.job).expanduser().resolve()
    checks = validate_job(read_json(path), contract_base_for(path), check_files=args.check_files)
    print(json.dumps({"status": "passed", "checks": checks}, ensure_ascii=False, indent=2))


def command_validate_audio_cues(args: argparse.Namespace) -> None:
    path = Path(args.cue_sheet).expanduser().resolve()
    base = (
        Path(args.project_root).expanduser().resolve()
        if args.project_root
        else (path.parent.parent if path.parent.name == "03_audio" else path.parent)
    )
    checks = validate_audio_cue_sheet(read_json(path), base, check_files=args.check_files)
    print(json.dumps({"status": "passed", "checks": checks}, ensure_ascii=False, indent=2))


def command_attach_audio_cues(args: argparse.Namespace) -> None:
    job_path = Path(args.job).expanduser().resolve()
    cue_path = Path(args.cue_sheet).expanduser().resolve()
    base = contract_base_for(job_path).resolve()
    job = read_json(job_path)
    sheet = read_json(cue_path)
    validate_audio_cue_sheet(sheet, base, check_files=args.check_files)
    require(sheet["project_id"] == job["project_id"], "audio cue sheet project_id does not match job")
    require(sheet["duration_ms"] == job["target"]["duration_ms"], "audio cue sheet duration does not match job")
    try:
        relative_cue_path = cue_path.relative_to(base).as_posix()
    except ValueError as exc:
        raise ContractError("audio cue sheet must be inside the project root") from exc
    updated = dict(job)
    updated["audio_cue_sheet_path"] = relative_cue_path
    updated["mix_policy"] = dict(sheet["mix_policy"])
    updated["audio_tracks"] = resolved_tracks_from_cue_sheet(sheet)
    validate_job(updated, base, check_files=args.check_files)
    output = Path(args.output).expanduser().resolve()
    write_json(output, updated)
    print(
        json.dumps(
            {
                "status": "written",
                "output": str(output),
                "resolved_audio_tracks": len(updated["audio_tracks"]),
                "planned_or_blocked_cues_excluded": len(sheet["cues"]) - len(updated["audio_tracks"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def command_compile(args: argparse.Namespace) -> None:
    path = Path(args.job).expanduser().resolve()
    job = read_json(path)
    validate_job(job, contract_base_for(path), check_files=args.check_files)
    output = Path(args.output).expanduser().resolve()
    write_json(output, compile_fast_aicut_input(job))
    print(json.dumps({"status": "written", "output": str(output)}, ensure_ascii=False))


def command_accept(args: argparse.Namespace) -> None:
    job_path = Path(args.job).expanduser().resolve()
    result_path = Path(args.result).expanduser().resolve()
    job = read_json(job_path)
    base = contract_base_for(job_path)
    validate_job(job, base, check_files=args.check_files)
    plan = accept_fast_aicut_result(job, read_json(result_path), base)
    validate_plan(plan, base, check_files=args.check_files)
    output = Path(args.output).expanduser().resolve()
    write_json(output, plan)
    print(json.dumps({"status": "written", "output": str(output)}, ensure_ascii=False))


def command_validate_plan(args: argparse.Namespace) -> None:
    path = Path(args.plan).expanduser().resolve()
    checks = validate_plan(read_json(path), contract_base_for(path), check_files=args.check_files)
    print(json.dumps({"status": "passed", "checks": checks}, ensure_ascii=False, indent=2))


def command_render(args: argparse.Namespace) -> None:
    path = Path(args.plan).expanduser().resolve()
    plan = read_json(path)
    output = Path(args.output).expanduser().resolve()
    stem_dir = Path(args.stem_dir).expanduser().resolve() if args.stem_dir else None
    with tempfile.TemporaryDirectory(prefix="zaomeng-auto-edit-") as temp:
        probe = render_plan(plan, output, Path(temp), contract_base_for(path), stem_dir=stem_dir)
    structural_simulation = plan["source_engine"]["mode"] == "structural_simulation"
    report = {
        "report_version": "zaomeng.auto_edit_render_report.v1",
        "classification": (
            "zero-cost structural simulation render"
            if structural_simulation
            else "real local deterministic render"
        ),
        "plan_path": str(path),
        "plan_sha256": sha256_file(path),
        "output_path": str(output),
        "real_provider_generation": False,
        "deterministic_validation": "passed",
        "ffmpeg_render": "passed",
        "ffprobe_validation": "passed",
        "probe": probe,
        "ai_review": "pending",
        "human_review": "pending",
    }
    if args.report:
        write_json(Path(args.report).expanduser().resolve(), report)
    print(json.dumps({"status": "rendered", "report": report}, ensure_ascii=False, indent=2))


def command_simulate(args: argparse.Namespace) -> None:
    output = Path(args.output_dir).expanduser().resolve()
    cases = ["commercial", "narrative"] if args.case == "both" else [args.case]
    reports = [simulate_case(case_name, output) for case_name in cases]
    print(json.dumps({"status": "passed", "reports": reports}, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser("doctor", help="inspect local runtime and optional source ZIP/directory")
    doctor.add_argument("--source", help="Fast-AICut source ZIP or directory")
    doctor.add_argument("--output", help="optional JSON report path")
    doctor.set_defaults(func=command_doctor)

    validate_job_parser = subparsers.add_parser("validate-job", help="validate a Zaomeng auto-edit job")
    validate_job_parser.add_argument("job")
    validate_job_parser.add_argument("--check-files", action="store_true")
    validate_job_parser.set_defaults(func=command_validate_job)

    validate_audio_parser = subparsers.add_parser(
        "validate-audio-cues",
        help="validate a director audio cue sheet",
    )
    validate_audio_parser.add_argument("cue_sheet")
    validate_audio_parser.add_argument("--project-root")
    validate_audio_parser.add_argument("--check-files", action="store_true")
    validate_audio_parser.set_defaults(func=command_validate_audio_cues)

    attach_audio_parser = subparsers.add_parser(
        "attach-audio-cues",
        help="resolve accepted audio cues into a new auto-edit job",
    )
    attach_audio_parser.add_argument("job")
    attach_audio_parser.add_argument("cue_sheet")
    attach_audio_parser.add_argument("--output", required=True)
    attach_audio_parser.add_argument("--check-files", action="store_true")
    attach_audio_parser.set_defaults(func=command_attach_audio_cues)

    compile_parser = subparsers.add_parser("compile-fast-aicut", help="compile the Fast-AICut planner input")
    compile_parser.add_argument("job")
    compile_parser.add_argument("--output", required=True)
    compile_parser.add_argument("--check-files", action="store_true")
    compile_parser.set_defaults(func=command_compile)

    accept_parser = subparsers.add_parser("accept-fast-aicut", help="validate choices and create a render plan")
    accept_parser.add_argument("job")
    accept_parser.add_argument("result")
    accept_parser.add_argument("--output", required=True)
    accept_parser.add_argument("--check-files", action="store_true")
    accept_parser.set_defaults(func=command_accept)

    validate_plan_parser = subparsers.add_parser("validate-plan", help="validate a normalized edit plan")
    validate_plan_parser.add_argument("plan")
    validate_plan_parser.add_argument("--check-files", action="store_true")
    validate_plan_parser.set_defaults(func=command_validate_plan)

    render_parser = subparsers.add_parser("render", help="render a validated plan with local FFmpeg")
    render_parser.add_argument("plan")
    render_parser.add_argument("--output", required=True)
    render_parser.add_argument("--report", help="optional render evidence report path")
    render_parser.add_argument("--stem-dir", help="optional directory for final mix and editable stems")
    render_parser.set_defaults(func=command_render)

    simulate_parser = subparsers.add_parser("simulate", help="run provider-free structural simulations")
    simulate_parser.add_argument("--case", choices=["commercial", "narrative", "both"], default="both")
    simulate_parser.add_argument("--output-dir", required=True)
    simulate_parser.set_defaults(func=command_simulate)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except ContractError as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
