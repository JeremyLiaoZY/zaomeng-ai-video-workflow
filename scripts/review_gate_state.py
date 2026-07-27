#!/usr/bin/env python3
"""Truthful review-gate normalization with read-only legacy compatibility.

New manifests distinguish deterministic validation, independent semantic AI
review, and human approval. Older manifests may only contain ``ai_review``;
that field is still readable so existing approvals are not silently erased,
but new writers must populate the explicit fields.
"""

from __future__ import annotations

from typing import Any


PASSED = {"approved", "pass", "passed"}
FAILED = {"blocked", "fail", "failed", "rejected", "rework_required", "stale"}


def _status(value: Any, default: str = "pending") -> str:
    text = str(value or default).strip().lower()
    return text or default


def _normalized_validation(value: Any) -> str:
    status = _status(value)
    if status in PASSED:
        return "passed"
    if status in FAILED:
        return "failed" if status != "stale" else "stale"
    return "pending"


def _normalized_semantic(value: Any) -> str:
    status = _status(value)
    if status in PASSED:
        return "passed"
    if status in FAILED:
        return "failed" if status != "stale" else "stale"
    return "pending"


def normalize_gate(gate: dict | None) -> dict[str, Any]:
    """Return the three explicit layers and compatibility provenance.

    An explicit ``semantic_ai_review`` always wins. The old ``ai_review`` field
    is consulted only when the explicit field is absent.
    """

    source = gate if isinstance(gate, dict) else {}
    explicit_validation = "validation_pass" in source
    explicit_semantic = "semantic_ai_review" in source
    legacy_ai = _status(source.get("ai_review"))

    if explicit_validation:
        validation = _normalized_validation(source.get("validation_pass"))
        validation_source = "validation_pass"
    elif not explicit_semantic and legacy_ai in PASSED:
        validation = "passed"
        validation_source = "legacy_ai_review"
    else:
        validation = "pending"
        validation_source = "missing"

    if explicit_semantic:
        semantic = _normalized_semantic(source.get("semantic_ai_review"))
        semantic_source = "semantic_ai_review"
    else:
        semantic = _normalized_semantic(legacy_ai)
        semantic_source = "legacy_ai_review" if "ai_review" in source else "missing"

    human = _status(source.get("human_review"))
    fully_approved = validation == "passed" and semantic == "passed" and human == "approved"
    return {
        "validation_pass": validation,
        "semantic_ai_review": semantic,
        "human_review": human,
        "validation_source": validation_source,
        "semantic_source": semantic_source,
        "legacy_compatibility": semantic_source == "legacy_ai_review",
        "fully_approved": fully_approved,
    }


def gate_blockers(gate: dict | None, gate_name: str) -> list[str]:
    state = normalize_gate(gate)
    blockers: list[str] = []
    if state["validation_pass"] != "passed":
        blockers.append(f"{gate_name}.validation_pass not passed")
    if state["semantic_ai_review"] != "passed":
        blockers.append(f"{gate_name}.semantic_ai_review not passed")
    if state["human_review"] != "approved":
        blockers.append(f"{gate_name}.human_review not approved")
    return blockers


def initialize_gate(gate: dict | None = None) -> dict:
    """Populate explicit fields without converting legacy approvals."""

    target = gate if isinstance(gate, dict) else {}
    target.setdefault("validation_pass", "pending")
    target.setdefault("semantic_ai_review", "pending")
    target.setdefault("ai_review", "pending")
    target.setdefault("human_review", "pending")
    return target


def invalidate_gate(gate: dict | None, reason: str) -> dict:
    target = gate if isinstance(gate, dict) else {}
    target["validation_pass"] = "stale"
    target["semantic_ai_review"] = "stale"
    target["ai_review"] = "stale"
    target["human_review"] = "stale"
    target["stale_reason"] = reason
    return target
