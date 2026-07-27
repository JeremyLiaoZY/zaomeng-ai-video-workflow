#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

try:
    from .generation_run_check import resolve_media_path
except ImportError:
    from generation_run_check import resolve_media_path


ACCEPTED_VERDICTS = {"accepted", "accepted_with_deviation"}
REPAIR_VERDICTS = {"repair", "rejected"}
REPAIR_ROUTES = {"IMAGE_EDIT", "REROLL", "REWRITE", "REBUILD"}
SEQUENCE_RELATIONS = {
    "standalone",
    "sequence_first_clip",
    "seamless_continuation",
    "intentional_next_shot",
    "bridge_between_known_states",
    "repair_tail",
    "reanchor_after_drift",
}
TRANSITION_STRATEGY_TO_RELATION = {
    "sequence_start": "sequence_first_clip",
    "continuous_action": "seamless_continuation",
    "elliptical_cut": "intentional_next_shot",
    "match_action_cut": "intentional_next_shot",
    "reaction_cut": "intentional_next_shot",
    "insert_cut": "intentional_next_shot",
    "sound_bridge": "intentional_next_shot",
    "occlusion_transition": "intentional_next_shot",
    "scene_cut": "intentional_next_shot",
    "known_state_bridge": "bridge_between_known_states",
    "reanchor": "reanchor_after_drift",
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def update_generation_run(runtime_dir: Path, take_review: dict) -> dict | None:
    """Attach a completed review to its registered attempt when one is supplied."""
    run_id = take_review.get("generation_run_id")
    if not run_id:
        return None
    ledger = runtime_dir / "generation_runs.jsonl"
    if not ledger.exists():
        raise SystemExit(f"generation_run_id is set but ledger is missing: {ledger}")
    records = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    matching = [record for record in records if record.get("run_id") == run_id]
    if len(matching) != 1:
        raise SystemExit(f"generation_run_id must resolve to exactly one ledger record: {run_id}")
    verdict = take_review.get("verdict")
    record = matching[0]
    if record.get("is_synthetic_fixture"):
        raise SystemExit("a synthetic generation-run fixture cannot receive a production take review")
    if record.get("result_status") not in {"generated", "reviewed"}:
        raise SystemExit("take review requires a generation run with result_status generated or reviewed")
    media_path = resolve_media_path(runtime_dir.parent, record.get("output_path"))
    if media_path is None or not media_path.is_file() or media_path.stat().st_size <= 0:
        raise SystemExit("take review requires non-empty media evidence inside the project")
    if take_review.get("source_status") != "generated":
        raise SystemExit("take_review.source_status must be generated")
    if not str(take_review.get("take_id", "")).strip():
        raise SystemExit("take review requires take_id")
    if not take_review.get("repair_route"):
        raise SystemExit("a linked take review must declare repair_route before updating the generation ledger")
    route = take_review.get("repair_route")
    if verdict == "accepted" and route != "KEEP":
        raise SystemExit("accepted verdict requires KEEP route")
    if verdict == "accepted_with_deviation" and route not in {"KEEP", "POST"}:
        raise SystemExit("accepted_with_deviation requires KEEP or POST route")
    if verdict in REPAIR_VERDICTS and route not in REPAIR_ROUTES:
        raise SystemExit("repair/rejected verdict requires IMAGE_EDIT, REROLL, REWRITE, or REBUILD route")
    record["take_id"] = take_review.get("take_id") or record.get("take_id")
    record["review_route"] = take_review.get("repair_route") or record.get("review_route", "pending")
    record["result_status"] = "accepted" if verdict in ACCEPTED_VERDICTS else ("rejected" if verdict == "rejected" else "reviewed")
    record["reviewed_at"] = datetime.now(timezone.utc).isoformat()
    ledger.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records), encoding="utf-8")
    return record


def update_video_manifest(project_dir: Path, clip_id: str, record: dict | None, verdict: str) -> None:
    if record is None:
        return
    path = project_dir / "04_videos" / "video_manifest.json"
    if not path.exists():
        return
    data = read_json(path)
    unit_id = clip_id.replace("clip_", "P")
    for item in data.get("items", []):
        if item.get("unit_id") != unit_id:
            continue
        item["generation_run_id"] = record.get("run_id")
        item["accepted_take_id"] = record.get("take_id") if verdict in ACCEPTED_VERDICTS else None
        item["output_path"] = record.get("output_path")
        item["status"] = "accepted" if verdict in ACCEPTED_VERDICTS else "rejected"
        item["review_route"] = record.get("review_route")
    write_json(path, data)


def merge_unique(old: list[str], new: list[str]) -> list[str]:
    merged: list[str] = []
    for item in [*old, *new]:
        if item not in merged:
            merged.append(item)
    return merged


def update_following_clips(clips: list[dict], current_index: int, completed_beats: list[str]) -> None:
    if not completed_beats:
        return
    current_seq_index = clips[current_index].get("sequence_index", 0)
    for clip in clips:
        if clip.get("sequence_index", 0) <= current_seq_index:
            continue
        clip["already_happened"] = merge_unique(clip.get("already_happened", []), completed_beats)
        clip["this_clip_only"] = [beat for beat in clip.get("this_clip_only", []) if beat not in completed_beats]
        clip["reserved_for_later"] = [beat for beat in clip.get("reserved_for_later", []) if beat not in completed_beats]


def infer_transition_strategy(next_clip: dict) -> str:
    """Choose an edit strategy without treating an accepted tail as a mandatory first frame."""
    explicit = str(next_clip.get("transition_strategy", "")).strip()
    if explicit in TRANSITION_STRATEGY_TO_RELATION:
        return explicit

    relation = str(next_clip.get("sequence_relation", "")).strip()
    if relation == "seamless_continuation":
        return "continuous_action"
    if relation == "bridge_between_known_states":
        return "known_state_bridge"
    if relation == "reanchor_after_drift":
        return "reanchor"

    generation_mode = str(next_clip.get("generation_mode", "")).strip()
    seedance_task_type = str(next_clip.get("seedance_task_type", "")).strip().upper()
    if generation_mode in {"extend_forward", "extend_backward"} or seedance_task_type == "EXTEND":
        return "continuous_action"

    transition_text = " ".join(
        str(next_clip.get(key, "")) for key in ("transition_in", "first_frame_goal", "continuity_handoff_note")
    )
    for markers, strategy in (
        (("匹配动作", "动作匹配", "match cut"), "match_action_cut"),
        (("反应镜头", "切反应", "reaction"), "reaction_cut"),
        (("插入镜头", "插入特写", "insert"), "insert_cut"),
        (("声音桥", "声桥", "sound bridge"), "sound_bridge"),
        (("遮挡转场", "遮挡切", "occlusion"), "occlusion_transition"),
        (("重新锚定", "reanchor"), "reanchor"),
        (("无缝延长", "连续延长", "seamless"), "continuous_action"),
    ):
        if any(marker.lower() in transition_text.lower() for marker in markers):
            return strategy

    return "elliptical_cut"


def resolve_successor_transition(current_clip: dict, next_clip: dict, take_review: dict) -> dict:
    """Return the internal director decision for the successor clip.

    Readback is evidence. Only a true extension copies the observed tail into
    the next planned opening; ordinary successor clips keep their authored
    first-frame goal and advance through an intentional edit.
    """
    strategy = infer_transition_strategy(next_clip)
    relation = TRANSITION_STRATEGY_TO_RELATION[strategy]
    observed_end_state = take_review.get("observed_end_state") or {}
    same_scene = current_clip.get("scene_id") == next_clip.get("scene_id")

    if relation == "seamless_continuation":
        opening_state_source = "observed_end_state"
        planned_start_state = observed_end_state or next_clip.get("planned_start_state", {})
        reason = "当前动作需要真实连续延长，保留未完成动势"
    else:
        opening_state_source = "director_inferred_start"
        planned_start_state = next_clip.get("planned_start_state", {})
        if not planned_start_state and next_clip.get("first_frame_goal"):
            planned_start_state = {"visible_opening_state": next_clip["first_frame_goal"]}
        reason = (
            "保留上一条事实状态，通过导演切镜推进动作，不重演已完成内容"
            if same_scene
            else "切换场景并从正式资产与下一镜规划重新建立开场"
        )

    return {
        "sequence_relation": relation,
        "transition_strategy": strategy,
        "transition_reason": reason,
        "opening_state_source": opening_state_source,
        "planned_start_state": planned_start_state,
        "continuity_source_state": observed_end_state,
    }


def build_contract_from_clip(project_id: str, clip: dict, opening_state_source: str) -> dict:
    return {
        "project_id": project_id,
        "clip_id": clip.get("clip_id", ""),
        "parent_clip_id": clip.get("parent_clip_id"),
        "scene_id": clip.get("scene_id", ""),
        "sequence_index": clip.get("sequence_index", 1),
        "narrative_job": clip.get("narrative_job", ""),
        "felt_intent": clip.get("felt_intent", ""),
        "target_duration_sec": clip.get("target_duration_sec"),
        "generation_mode": clip.get("generation_mode", ""),
        "target_video_ref": clip.get("target_video_ref", ""),
        "reference_refs": clip.get("reference_refs", []),
        "shot_structure": clip.get("shot_structure", "compact_single_take"),
        "shot_plan": clip.get("shot_plan", []),
        "sound_layers": clip.get("sound_layers", {}),
        "already_happened": clip.get("already_happened", []),
        "this_clip_only": clip.get("this_clip_only", []),
        "reserved_for_later": clip.get("reserved_for_later", []),
        "planned_start_state": clip.get("planned_start_state", {}),
        "planned_end_state": clip.get("planned_end_state", {}),
        "state_variant_dependencies": clip.get(
            "state_variant_dependencies",
            {"character_state_variants": [], "location_state_variants": [], "prop_state_variants": []},
        ),
        "composition_keyframe_dependencies": clip.get("composition_keyframe_dependencies", []),
        "first_frame_goal": clip.get("first_frame_goal", ""),
        "last_frame_goal": clip.get("last_frame_goal", ""),
        "continuity_handoff_note": clip.get("continuity_handoff_note", ""),
        "sequence_relation": clip.get("sequence_relation", "sequence_first_clip" if clip.get("sequence_index") == 1 else "intentional_next_shot"),
        "transition_strategy": clip.get("transition_strategy", "sequence_start" if clip.get("sequence_index") == 1 else "elliptical_cut"),
        "transition_reason": clip.get("transition_reason", ""),
        "continuity_source_state": clip.get("continuity_source_state", {}),
        "opening_state_source": opening_state_source,
        "continuity_locks": clip.get("continuity_locks", []),
        "allowed_changes": clip.get("allowed_changes", []),
        "status": clip.get("status", "planned"),
    }


def build_prompt_spec_from_clip(project_id: str, clip: dict, opening_state_source: str, sequence_relation: str) -> dict:
    first_goal = clip.get('first_frame_goal', '') or '当前起始状态'
    last_goal = clip.get('last_frame_goal', '') or clip.get('continuity_handoff_note', '') or '当前尾态'
    natural_prompt = clip.get("compiled_prompt_preview", "") or (
        f"开场先接住{first_goal}，本条只完成{clip.get('narrative_job', '当前动作')}，"
        f"停在{last_goal}。"
    )
    return {
        "project_id": project_id,
        "clip_id": clip.get("clip_id", ""),
        "prompt_version": clip.get("prompt_version", "v1"),
        "sequence_relation": sequence_relation,
        "transition_strategy": clip.get("transition_strategy", "elliptical_cut"),
        "transition_reason": clip.get("transition_reason", ""),
        "continuity_source_state": clip.get("continuity_source_state", {}),
        "generation_mode": clip.get("generation_mode", ""),
        "target_video_ref": clip.get("target_video_ref", ""),
        "reference_refs": clip.get("reference_refs", []),
        "uploaded_references": clip.get("uploaded_references", []),
        "reference_bindings": clip.get("reference_bindings", []),
        "reference_roles": [],
        "shot_plan": clip.get("shot_plan", []),
        "sound_layers": clip.get("sound_layers", {}),
        "opening_state_source": opening_state_source,
        "current_clip_action": clip.get("narrative_job", ""),
        "endpoint": clip.get("last_frame_goal", "") or clip.get("continuity_handoff_note", ""),
        "state_variant_dependencies": clip.get(
            "state_variant_dependencies",
            {"character_state_variants": [], "location_state_variants": [], "prop_state_variants": []},
        ),
        "composition_keyframe_dependencies": clip.get("composition_keyframe_dependencies", []),
        "first_frame_goal": clip.get("first_frame_goal", ""),
        "last_frame_goal": clip.get("last_frame_goal", ""),
        "continuity_handoff_note": clip.get("continuity_handoff_note", ""),
        "completed_beat_exclusions": clip.get("already_happened", []),
        "reserved_future_exclusions": clip.get("reserved_for_later", []),
        "natural_language_prompt": natural_prompt,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply a take review back into sequence state and advance the next clip.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    seq_path = project_dir / "05_runtime" / "sequence_project_state.json"
    take_review_path = project_dir / "05_runtime" / "take_review.json"
    contract_path = project_dir / "05_runtime" / "clip_contract.json"
    prompt_spec_path = project_dir / "05_runtime" / "prompt_spec.json"
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"

    sequence_state = read_json(seq_path)
    take_review = read_json(take_review_path)
    manifest = read_json(manifest_path)
    project_id = sequence_state.get("project_id", "")

    clip_id = take_review.get("clip_id", "")
    verdict = take_review.get("verdict", "")
    if not clip_id:
        raise SystemExit("take_review.json missing clip_id")
    if verdict not in ACCEPTED_VERDICTS | REPAIR_VERDICTS:
        raise SystemExit(f"take_review.json verdict must be one of {sorted(ACCEPTED_VERDICTS | REPAIR_VERDICTS)}")

    clips = sequence_state.get("clips", [])
    clip_index = next((idx for idx, clip in enumerate(clips) if clip.get("clip_id") == clip_id), None)
    if clip_index is None:
        raise SystemExit(f"clip_id {clip_id} not found in sequence_project_state.json")

    reviewed_run = update_generation_run(project_dir / "05_runtime", take_review)

    current_clip = clips[clip_index]
    current_clip["status"] = verdict
    current_clip["observed_start_state"] = take_review.get("observed_start_state")
    current_clip["observed_end_state"] = take_review.get("observed_end_state")
    current_clip["continuity_breaks"] = take_review.get("continuity_breaks", [])
    current_clip["accepted_deviations"] = take_review.get("accepted_deviations", [])
    current_clip["state_variant_dependencies"] = take_review.get(
        "confirmed_state_variant_dependencies", current_clip.get("state_variant_dependencies", {})
    )
    current_clip["composition_keyframe_dependencies"] = take_review.get(
        "confirmed_composition_keyframe_dependencies", current_clip.get("composition_keyframe_dependencies", [])
    )

    completed_now = merge_unique(
        take_review.get("completed_beats", []),
        take_review.get("unexpected_completed_beats", []),
    )
    incomplete_now = take_review.get("incomplete_beats", [])

    for beat in sequence_state.get("beats", []):
        beat_id = beat.get("beat_id")
        if beat_id in completed_now:
            beat["status"] = "completed"
        elif beat_id in incomplete_now and beat.get("assigned_clip_id") == clip_id:
            beat["status"] = "current"

    sequence_state.setdefault("take_history", []).append(
        {
            "take_id": take_review.get("take_id", ""),
            "clip_id": clip_id,
            "verdict": verdict,
            "completed_beats": take_review.get("completed_beats", []),
            "unexpected_completed_beats": take_review.get("unexpected_completed_beats", []),
            "continuity_breaks": take_review.get("continuity_breaks", []),
            "accepted_deviations": take_review.get("accepted_deviations", []),
            "recommended_state_variant_updates": take_review.get("recommended_state_variant_updates", []),
            "recommended_composition_updates": take_review.get("recommended_composition_updates", []),
        }
    )

    result = {
        "ok": True,
        "clip_id": clip_id,
        "verdict": verdict,
        "next_clip_id": None,
    }
    update_video_manifest(project_dir, clip_id, reviewed_run, verdict)

    if verdict in ACCEPTED_VERDICTS:
        sequence_state["canon_revision"] = int(sequence_state.get("canon_revision", 1)) + 1
        update_following_clips(clips, clip_index, completed_now)

        next_clip = clips[clip_index + 1] if clip_index + 1 < len(clips) else None
        if next_clip:
            transition = resolve_successor_transition(current_clip, next_clip, take_review)
            next_clip.update({key: value for key, value in transition.items() if key != "opening_state_source"})
            next_clip["transition_in"] = transition["transition_strategy"]
            sequence_state["current_clip_id"] = next_clip.get("clip_id", "")
            result["next_clip_id"] = next_clip.get("clip_id", "")
            result["sequence_relation"] = transition["sequence_relation"]
            result["transition_strategy"] = transition["transition_strategy"]
            write_json(contract_path, build_contract_from_clip(project_id, next_clip, transition["opening_state_source"]))
            write_json(
                prompt_spec_path,
                build_prompt_spec_from_clip(
                    project_id,
                    next_clip,
                    transition["opening_state_source"],
                    transition["sequence_relation"],
                ),
            )
            take_review.update(
                {
                    "clip_id": next_clip.get("clip_id", ""),
                    "take_id": "",
                    "generation_run_id": None,
                    "source_status": "",
                    "verdict": "",
                    "repair_route": "",
                    "observed_start_state": {},
                    "observed_end_state": {},
                    "confirmed_state_variant_dependencies": next_clip.get(
                        "state_variant_dependencies",
                        {"character_state_variants": [], "location_state_variants": [], "prop_state_variants": []},
                    ),
                    "confirmed_composition_keyframe_dependencies": next_clip.get("composition_keyframe_dependencies", []),
                    "completed_beats": [],
                    "incomplete_beats": [],
                    "unexpected_completed_beats": [],
                    "continuity_breaks": [],
                    "accepted_deviations": [],
                    "recommended_state_variant_updates": [],
                    "recommended_composition_updates": [],
                    "observation_confidence": "",
                    "uncertainties": [],
                    "requires_user_confirmation": False,
                }
            )
        else:
            sequence_state["current_clip_id"] = clip_id
            write_json(contract_path, build_contract_from_clip(project_id, current_clip, "observed_end_state"))
            write_json(
                prompt_spec_path,
                build_prompt_spec_from_clip(project_id, current_clip, "observed_end_state", "intentional_next_shot"),
            )
        manifest["status"] = "planning"
        manifest["current_stage"] = f"sequence_runtime:{sequence_state.get('current_clip_id', clip_id)}:ready"
    else:
        sequence_state["current_clip_id"] = clip_id
        write_json(contract_path, build_contract_from_clip(project_id, current_clip, "source_clip"))
        relation = "repair_tail" if verdict == "repair" else "reanchor_after_drift"
        write_json(prompt_spec_path, build_prompt_spec_from_clip(project_id, current_clip, "source_clip", relation))
        manifest["status"] = "repair_required"
        manifest["current_stage"] = f"sequence_runtime:{clip_id}:{verdict}"

    write_json(seq_path, sequence_state)
    write_json(take_review_path, take_review)
    write_json(manifest_path, manifest)

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Take Review Applied\n\n"
            f"- clip_id: {clip_id}\n"
            f"- verdict: {verdict}\n"
            f"- next_clip_id: {result['next_clip_id'] or '[none]'}\n"
        )

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
