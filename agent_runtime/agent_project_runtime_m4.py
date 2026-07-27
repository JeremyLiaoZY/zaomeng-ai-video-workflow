"""Synthetic-only multi-agent project sidecar for M4.

The ledger models handoffs between host AI agents without granting external
execution, protected-state advancement, Take selection, or review self-approval.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_runtime.evidence_spine import project_identity, resolve_project_dir
from agent_runtime.evidence_spine_m3 import SYNTHETIC_MARKER


M4_VERSION = "0.1"
SIDECAR_DIRNAME = "agent_project_runtime"
ALLOWED_RISKS = {"T0", "T1"}
TERMINAL_HANDOFFS = {"completed", "needs_decision", "blocked", "failed"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sidecar_dir(project_dir: Path) -> Path:
    return project_dir / "05_runtime" / SIDECAR_DIRNAME


def _require_synthetic_project(project_dir: Path, work_root: Path) -> tuple[Path, dict[str, Any]]:
    resolved = resolve_project_dir(project_dir, work_root)
    if not (resolved / SYNTHETIC_MARKER).is_file():
        raise ValueError("M4 accepts synthetic fixtures only; marker is missing")
    return resolved, project_identity(resolved, work_root)


def _append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False) + "\n")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid sidecar JSONL at {path}:{line_number}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"sidecar record must be an object at {path}:{line_number}")
        records.append(value)
    return records


def evaluate_t0t1_policy(
    *,
    risk_class: str,
    external_effect: bool,
    protected_transition: bool,
    context_classification: str = "internal",
) -> dict[str, Any]:
    """Return a non-executing policy decision for the confirmed Q1-A ceiling."""
    reasons: list[str] = []
    if risk_class not in ALLOWED_RISKS:
        reasons.append("risk class is outside the confirmed T0/T1 ceiling")
    if external_effect:
        reasons.append("external effects are not allowed in M4")
    if protected_transition:
        reasons.append("protected transitions require a human decision")
    if context_classification not in {"public", "internal"}:
        reasons.append("confidential or restricted context is not allowed in synthetic M4")
    return {
        "policy": "Q1-A/COPILOT-first",
        "allowed": not reasons,
        "risk_class": risk_class,
        "reasons": reasons,
        "execution": "none" if reasons else "synthetic_sidecar_only",
    }


def create_work_item(
    project_dir: Path,
    work_root: Path,
    *,
    objective: str,
    risk_class: str,
    producer_agent: str,
    input_versions: list[str],
    stop_condition: str,
    trace_id: str | None = None,
    external_effect: bool = False,
    protected_transition: bool = False,
) -> dict[str, Any]:
    resolved, identity = _require_synthetic_project(project_dir, work_root)
    if not objective.strip() or not producer_agent.strip() or not stop_condition.strip():
        raise ValueError("work item requires objective, producer agent and stop condition")
    policy = evaluate_t0t1_policy(
        risk_class=risk_class,
        external_effect=external_effect,
        protected_transition=protected_transition,
    )
    if not policy["allowed"]:
        raise ValueError("work item is outside the M4 policy ceiling: " + "; ".join(policy["reasons"]))
    item = {
        "version": M4_VERSION,
        "record_type": "work_item",
        "work_item_id": f"wi_{uuid.uuid4().hex}",
        "project_id": identity["project_id"],
        "active_project_key": identity["active_project_key"],
        "trace_id": trace_id or f"trc_{uuid.uuid4().hex}",
        "objective": objective.strip(),
        "risk_class": risk_class,
        "producer_agent": producer_agent.strip(),
        "input_versions": list(input_versions),
        "stop_condition": stop_condition.strip(),
        "policy": policy,
        "created_at": _now(),
    }
    _append_jsonl(_sidecar_dir(resolved) / "work_items.jsonl", item)
    return item


def claim_work_item(project_dir: Path, work_root: Path, *, work_item: dict[str, Any], agent: str) -> dict[str, Any]:
    resolved, identity = _require_synthetic_project(project_dir, work_root)
    if work_item.get("project_id") != identity["project_id"]:
        raise ValueError("work item project does not match the resolved project")
    if agent != work_item.get("producer_agent"):
        raise ValueError("only the assigned producer agent may claim this work item")
    claim = {
        "version": M4_VERSION,
        "record_type": "work_claim",
        "work_item_id": work_item["work_item_id"],
        "project_id": identity["project_id"],
        "trace_id": work_item["trace_id"],
        "agent": agent,
        "claimed_at": _now(),
    }
    _append_jsonl(_sidecar_dir(resolved) / "work_claims.jsonl", claim)
    return claim


def handoff_work_item(
    project_dir: Path,
    work_root: Path,
    *,
    work_item: dict[str, Any],
    producer_agent: str,
    outcome: str,
    output_versions: list[str],
    notes: str = "",
) -> dict[str, Any]:
    resolved, identity = _require_synthetic_project(project_dir, work_root)
    if producer_agent != work_item.get("producer_agent"):
        raise ValueError("only the assigned producer agent may hand off this work item")
    if outcome not in TERMINAL_HANDOFFS:
        raise ValueError("invalid M4 handoff outcome")
    handoff = {
        "version": M4_VERSION,
        "record_type": "work_handoff",
        "work_item_id": work_item["work_item_id"],
        "project_id": identity["project_id"],
        "trace_id": work_item["trace_id"],
        "producer_agent": producer_agent,
        "outcome": outcome,
        "output_versions": list(output_versions),
        "notes": notes,
        "requires_independent_review": outcome == "completed",
        "handoff_at": _now(),
    }
    _append_jsonl(_sidecar_dir(resolved) / "work_handoffs.jsonl", handoff)
    return handoff


def record_independent_review(
    project_dir: Path,
    work_root: Path,
    *,
    handoff: dict[str, Any],
    reviewer_agent: str,
    verdict: str,
    observations: list[str],
) -> dict[str, Any]:
    resolved, identity = _require_synthetic_project(project_dir, work_root)
    if handoff.get("project_id") != identity["project_id"]:
        raise ValueError("handoff project does not match the resolved project")
    if reviewer_agent == handoff.get("producer_agent"):
        raise ValueError("producer cannot be the sole reviewer of its own work")
    if verdict not in {"advisory_pass", "advisory_rework", "blocked"}:
        raise ValueError("invalid advisory review verdict")
    review = {
        "version": M4_VERSION,
        "record_type": "independent_advisory_review",
        "work_item_id": handoff["work_item_id"],
        "project_id": identity["project_id"],
        "trace_id": handoff["trace_id"],
        "producer_agent": handoff["producer_agent"],
        "reviewer_agent": reviewer_agent,
        "verdict": verdict,
        "observations": list(observations),
        "promotion_permitted": False,
        "reviewed_at": _now(),
    }
    _append_jsonl(_sidecar_dir(resolved) / "independent_reviews.jsonl", review)
    return review


def summarize_project_runtime(project_dir: Path, work_root: Path) -> dict[str, Any]:
    resolved, identity = _require_synthetic_project(project_dir, work_root)
    root = _sidecar_dir(resolved)
    work_items = _read_jsonl(root / "work_items.jsonl")
    claims = _read_jsonl(root / "work_claims.jsonl")
    handoffs = _read_jsonl(root / "work_handoffs.jsonl")
    reviews = _read_jsonl(root / "independent_reviews.jsonl")
    all_records = work_items + claims + handoffs + reviews
    mismatch_count = sum(1 for record in all_records if record.get("project_id") != identity["project_id"])
    return {
        "version": M4_VERSION,
        "record_type": "m4_project_runtime_summary",
        "advisory_only": True,
        "promotion_permitted": False,
        "project_id": identity["project_id"],
        "work_item_count": len(work_items),
        "claim_count": len(claims),
        "handoff_count": len(handoffs),
        "independent_review_count": len(reviews),
        "project_mismatch_count": mismatch_count,
        "next_action": "human_review_required" if handoffs else "no_work_items",
    }
