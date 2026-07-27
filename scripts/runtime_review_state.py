#!/usr/bin/env python3

from __future__ import annotations

from datetime import datetime, timezone

try:
    from .review_gate_state import initialize_gate, invalidate_gate
except ImportError:
    from review_gate_state import initialize_gate, invalidate_gate


GATE_ORDER = ["story_packet", "asset_packet", "shot_keyframe_packet", "video_delivery_packet"]


def invalidate_review_gates(manifest: dict, from_gate: str, reason: str) -> list[str]:
    """Mark current/downstream approvals stale after a material source changes."""
    if from_gate not in GATE_ORDER:
        raise ValueError(f"unknown review gate: {from_gate}")
    changed: list[str] = []
    gates = manifest.setdefault("review_gates", {})
    history = manifest.setdefault("review_history", [])
    timestamp = datetime.now(timezone.utc).isoformat()
    for gate_name in GATE_ORDER[GATE_ORDER.index(from_gate):]:
        gate = initialize_gate(gates.setdefault(gate_name, {}))
        previous = dict(gate)
        if all(
            gate.get(field, "pending") == "pending"
            for field in ("validation_pass", "semantic_ai_review", "ai_review", "human_review")
        ):
            continue
        history.append(
            {
                "gate": gate_name,
                "invalidated_at": timestamp,
                "reason": reason,
                "previous": previous,
            }
        )
        invalidate_gate(gate, reason)
        changed.append(gate_name)
    if changed:
        manifest["status"] = "rework_required"
        manifest.setdefault("delivery", {})["status"] = "blocked"
    return changed
