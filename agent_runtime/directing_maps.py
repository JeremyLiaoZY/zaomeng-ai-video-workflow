"""Validation contracts for emotion curves and complex action boards.

These structures are planning and approval artifacts. Passing validation does
not approve creative intent, prove stunt safety, or claim media generation.
"""

from __future__ import annotations

from typing import Any, Mapping


APPROVED_STATES = {"approved", "locked"}
WORKING_STATES = {"draft", "review", *APPROVED_STATES, "rejected", "stale"}
CURVE_SCOPES = {"project", "episode", "scene", "sequence", "shot"}
ACTION_MODES = {"CHOREOGRAPHY_FIRST", "IMPACT_FIRST", "HYBRID"}


def _required_text(value: object, path: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"{path} is required")
    return text


def _required_list(value: object, path: str, minimum: int = 1) -> list[Any]:
    if not isinstance(value, list) or len(value) < minimum:
        raise ValueError(f"{path} must contain at least {minimum} item(s)")
    return value


def _unique_ids(items: list[Any], path: str) -> None:
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ValueError(f"{path}[{index}] must be an object")
        item_id = _required_text(item.get("id"), f"{path}[{index}].id")
        if item_id in seen:
            raise ValueError(f"{path} contains duplicate id: {item_id}")
        seen.add(item_id)


def _validate_approval(payload: Mapping[str, Any], revision: int, status: str) -> None:
    approval = payload.get("approval")
    if not isinstance(approval, Mapping):
        raise ValueError("approval must be an object")
    approval_state = str(approval.get("state") or "pending")
    if status in APPROVED_STATES:
        if approval_state != "human_approved":
            raise ValueError("approved/locked artifact requires human_approved evidence")
        if int(approval.get("revision") or 0) != revision:
            raise ValueError("approval revision must match artifact revision")
        _required_text(approval.get("approved_by"), "approval.approved_by")
        _required_text(approval.get("approved_at"), "approval.approved_at")


def validate_emotion_curve(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate an emotion-to-audiovisual planning artifact."""

    curve_id = _required_text(payload.get("emotion_curve_id"), "emotion_curve_id")
    scope = _required_text(payload.get("scope"), "scope")
    if scope not in CURVE_SCOPES:
        raise ValueError(f"unsupported emotion curve scope: {scope}")
    source_revision = _required_text(payload.get("source_revision"), "source_revision")
    status = str(payload.get("status") or "draft")
    if status not in WORKING_STATES:
        raise ValueError(f"unsupported status: {status}")
    revision = int(payload.get("revision") or 0)
    if revision < 1:
        raise ValueError("revision must be >= 1")
    beats = _required_list(payload.get("beats"), "beats", 2)
    _unique_ids(beats, "beats")
    previous_order = -1
    for index, beat in enumerate(beats):
        order = int(beat.get("order") if beat.get("order") is not None else -1)
        if order <= previous_order:
            raise ValueError("beats.order must be strictly increasing")
        previous_order = order
        _required_text(beat.get("trigger"), f"beats[{index}].trigger")
        _required_text(
            beat.get("audience_state_before"),
            f"beats[{index}].audience_state_before",
        )
        _required_text(
            beat.get("audience_state_after"),
            f"beats[{index}].audience_state_after",
        )
        characters = _required_list(
            beat.get("character_states"),
            f"beats[{index}].character_states",
        )
        for character_index, character in enumerate(characters):
            if not isinstance(character, Mapping):
                raise ValueError(
                    f"beats[{index}].character_states[{character_index}] must be an object"
                )
            _required_text(
                character.get("character_id"),
                f"beats[{index}].character_states[{character_index}].character_id",
            )
            behaviors = _required_list(
                character.get("observable_behaviors"),
                f"beats[{index}].character_states[{character_index}].observable_behaviors",
            )
            if len(behaviors) > 4:
                raise ValueError("each character beat allows at most 4 observable behaviors")
            for behavior_index, behavior in enumerate(behaviors):
                _required_text(
                    behavior,
                    f"beats[{index}].character_states[{character_index}]."
                    f"observable_behaviors[{behavior_index}]",
                )
        externalization = beat.get("audiovisual_externalization")
        if not isinstance(externalization, Mapping):
            raise ValueError(
                f"beats[{index}].audiovisual_externalization must be an object"
            )
        if not any(str(externalization.get(key) or "").strip() for key in (
            "camera",
            "performance",
            "lighting",
            "sound",
            "editing",
        )):
            raise ValueError(
                f"beats[{index}].audiovisual_externalization needs at least one craft choice"
            )
    _validate_approval(payload, revision, status)
    return {
        "emotion_curve_id": curve_id,
        "scope": scope,
        "source_revision": source_revision,
        "status": status,
        "revision": revision,
        "beat_count": len(beats),
        "authoritative": status in APPROVED_STATES,
    }


def validate_action_board(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a complex action/fight/chase planning artifact."""

    board_id = _required_text(payload.get("action_board_id"), "action_board_id")
    scene_id = _required_text(payload.get("scene_id"), "scene_id")
    status = str(payload.get("status") or "draft")
    if status not in WORKING_STATES:
        raise ValueError(f"unsupported status: {status}")
    revision = int(payload.get("revision") or 0)
    if revision < 1:
        raise ValueError("revision must be >= 1")
    mode = _required_text(payload.get("action_camera_mode"), "action_camera_mode")
    if mode not in ACTION_MODES:
        raise ValueError(f"unsupported action_camera_mode: {mode}")
    participants = _required_list(payload.get("participants"), "participants", 2)
    _unique_ids(participants, "participants")
    participant_ids = {str(item["id"]).strip() for item in participants}
    for index, participant in enumerate(participants):
        _required_text(participant.get("role"), f"participants[{index}].role")
        _required_text(
            participant.get("opening_state"),
            f"participants[{index}].opening_state",
        )
    stages = _required_list(payload.get("stages"), "stages", 2)
    _unique_ids(stages, "stages")
    previous_order = -1
    for index, stage in enumerate(stages):
        order = int(stage.get("order") if stage.get("order") is not None else -1)
        if order <= previous_order:
            raise ValueError("stages.order must be strictly increasing")
        previous_order = order
        actor_id = _required_text(stage.get("actor_id"), f"stages[{index}].actor_id")
        if actor_id not in participant_ids:
            raise ValueError(f"stages[{index}].actor_id is not a participant")
        target_id = str(stage.get("target_id") or "").strip()
        if target_id and target_id not in participant_ids:
            raise ValueError(f"stages[{index}].target_id is not a participant")
        for field in (
            "intent",
            "action",
            "path_or_contact",
            "reaction_or_counter",
            "physics_and_result",
            "camera_observation",
            "end_state",
        ):
            _required_text(stage.get(field), f"stages[{index}].{field}")
    continuity = payload.get("continuity")
    if not isinstance(continuity, Mapping):
        raise ValueError("continuity must be an object")
    _required_text(continuity.get("axis_rule"), "continuity.axis_rule")
    _required_text(continuity.get("contact_geometry"), "continuity.contact_geometry")
    _required_text(
        continuity.get("readable_final_state"),
        "continuity.readable_final_state",
    )
    _validate_approval(payload, revision, status)
    return {
        "action_board_id": board_id,
        "scene_id": scene_id,
        "status": status,
        "revision": revision,
        "action_camera_mode": mode,
        "participant_count": len(participants),
        "stage_count": len(stages),
        "authoritative": status in APPROVED_STATES,
    }
