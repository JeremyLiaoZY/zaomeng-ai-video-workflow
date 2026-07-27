#!/usr/bin/env python3
"""Governed evolution records, approval, application, and rollback.

This module is deliberately separate from production orchestration. It never
discovers changes by itself and never treats an API key, score, or test result
as human approval.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ALLOWED_HOMES = {"skill", "knowledge", "source_registry", "experiment"}
ALLOWED_DECISIONS = {"approved", "rejected", "changes_requested"}
ALLOWED_TEST_STATUSES = {"passed", "failed", "not_applicable"}
ALLOWED_TARGET_ROOTS = (
    ".agents/skills",
    "prompts/knowledge_v18.13",
    "knowledge_dynamic",
    "docs",
    "tests",
    "configs",
)
REQUIRED_TEST_LAYERS = {"structural", "semantic", "real_project"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_path(path: Path) -> str:
    if not path.is_file():
        return ""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: object) -> str:
    """Hash a JSON-compatible value with stable ordering and encoding."""
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def candidate_revision_sha256(candidate: dict[str, Any]) -> str:
    """Hash only the reviewable candidate contract, excluding runtime overlays."""
    fields = (
        "schema_version",
        "candidate_id",
        "title",
        "domain",
        "hypothesis",
        "proposed_home",
        "target_files",
        "signal_refs",
        "source_refs",
        "source_gap_reason",
        "sample_refs",
        "sample_gap_reason",
        "alternatives",
        "tests",
        "score_dimensions",
        "guardrails",
        "owner",
        "human_approval_required",
        "automatic_application_allowed",
    )
    return canonical_sha256({field: candidate.get(field) for field in fields})


def evidence_bundle_sha256(latest_evidence: dict[str, dict[str, Any]]) -> str:
    """Hash the latest evidence for each required layer."""
    bundle = []
    for layer in sorted(REQUIRED_TEST_LAYERS):
        record = latest_evidence.get(layer) or {}
        bundle.append(
            {
                "layer": layer,
                "evidence_id": record.get("evidence_id", ""),
                "status": record.get("status", ""),
                "evidence": record.get("evidence", ""),
                "command": record.get("command", ""),
                "recorded_at": record.get("recorded_at", ""),
            }
        )
    return canonical_sha256(bundle)


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        Path(temporary_name).replace(path)
    finally:
        temporary = Path(temporary_name)
        if temporary.exists():
            temporary.unlink()


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


def read_jsonl(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    if not path.is_file():
        return records, invalid
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            invalid.append({"line": line_number, "reason": "invalid_json"})
            continue
        if isinstance(item, dict):
            records.append(item)
        else:
            invalid.append({"line": line_number, "reason": "record_not_object"})
    return records, invalid


def _bounded_int(value: object, minimum: int, maximum: int, name: str) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if not minimum <= parsed <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return parsed


def score_candidate(dimensions: dict[str, Any]) -> dict[str, Any]:
    """Return an explainable demand priority score; it never grants approval."""
    frequency = _bounded_int(dimensions.get("frequency", 1), 1, 20, "frequency")
    impact = _bounded_int(dimensions.get("impact", 0), 0, 5, "impact")
    reuse = _bounded_int(dimensions.get("reuse", 0), 0, 5, "reuse")
    risk = _bounded_int(dimensions.get("risk", 0), 0, 5, "risk")
    parts = {
        "frequency": min(40, frequency * 8),
        "impact": impact * 7,
        "reuse": reuse * 5,
    }
    total = min(100, sum(parts.values()))
    if total >= 75:
        priority = "high"
    elif total >= 50:
        priority = "medium"
    else:
        priority = "low"
    return {
        "total": total,
        "priority": priority,
        "parts": parts,
        "risk": risk,
        "risk_gate": "strict" if risk >= 4 else "review" if risk >= 2 else "standard",
        "approval_effect": "none",
    }


def assess_candidate(candidate: dict[str, Any], tests: list[dict[str, Any]]) -> dict[str, Any]:
    """Separate demand priority, validation readiness, and change risk."""
    dimensions = candidate.get("score_dimensions") or {}
    priority = score_candidate(dimensions)
    risk_value = _bounded_int(dimensions.get("risk", candidate.get("score", {}).get("risk", 0)), 0, 5, "risk")
    if risk_value >= 4:
        risk_level = "R3"
        risk_gate = "strict"
    elif risk_value == 3:
        risk_level = "R2"
        risk_gate = "independent_review"
    elif risk_value == 2:
        risk_level = "R1"
        risk_gate = "review"
    else:
        risk_level = "R0"
        risk_gate = "standard"

    readiness_parts: dict[str, int] = {}
    blockers: list[str] = []
    alternatives = candidate.get("alternatives") or []
    readiness_parts["alternatives"] = 10 if len(alternatives) >= 2 else 0
    if not readiness_parts["alternatives"]:
        blockers.append("至少需要两个可比较方案")

    source_ready = bool(candidate.get("source_refs") or str(candidate.get("source_gap_reason") or "").strip())
    readiness_parts["external_sources"] = 20 if source_ready else 0
    if not source_ready:
        blockers.append("缺少外部权威来源或不适用说明")

    sample_ready = bool(candidate.get("sample_refs") or str(candidate.get("sample_gap_reason") or "").strip())
    readiness_parts["internal_samples"] = 20 if sample_ready else 0
    if not sample_ready:
        blockers.append("缺少内部真实样本或不适用说明")

    target_ready = bool(candidate.get("target_files"))
    readiness_parts["target_scope"] = 10 if target_ready else 0
    if not target_ready:
        blockers.append("尚未限定目标文件")

    by_layer = {str(item.get("layer") or ""): item for item in tests if isinstance(item, dict)}
    test_plan_ready = REQUIRED_TEST_LAYERS.issubset(by_layer)
    readiness_parts["test_plan"] = 15 if test_plan_ready else 0
    for layer in sorted(REQUIRED_TEST_LAYERS - set(by_layer)):
        blockers.append(f"缺少 {layer} 测试计划")

    completed = True
    for layer in sorted(REQUIRED_TEST_LAYERS):
        status = str((by_layer.get(layer) or {}).get("status") or "")
        if status not in {"passed", "not_applicable"}:
            completed = False
            if status == "failed":
                blockers.append(f"{layer} 测试失败")
            elif layer in by_layer:
                blockers.append(f"{layer} 测试尚未完成")
    readiness_parts["test_evidence"] = 25 if completed else 0
    readiness_score = sum(readiness_parts.values())
    readiness_level = "ready" if readiness_score == 100 and not blockers else "validating" if readiness_score >= 60 else "draft"
    return {
        "priority": {
            "score": priority["total"],
            "level": priority["priority"],
            "parts": priority["parts"],
            "approval_effect": "none",
        },
        "readiness": {
            "score": readiness_score,
            "level": readiness_level,
            "parts": readiness_parts,
            "blockers": blockers,
        },
        "risk": {
            "score": risk_value,
            "level": risk_level,
            "gate": risk_gate,
        },
    }


def _clean_list(value: object, name: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list")
    return value


def normalize_candidate(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("candidate must be an object")
    title = str(payload.get("title") or "").strip()
    hypothesis = str(payload.get("hypothesis") or "").strip()
    domain = str(payload.get("domain") or "").strip()
    proposed_home = str(payload.get("proposed_home") or "").strip()
    if not title or not hypothesis or not domain:
        raise ValueError("title, hypothesis, and domain are required")
    if proposed_home not in ALLOWED_HOMES:
        raise ValueError(f"proposed_home must be one of {sorted(ALLOWED_HOMES)}")
    alternatives = _clean_list(payload.get("alternatives"), "alternatives")
    if len(alternatives) < 2:
        raise ValueError("at least two alternatives are required")
    tests = _clean_list(payload.get("tests"), "tests")
    layers = {str(item.get("layer") or "") for item in tests if isinstance(item, dict)}
    if not REQUIRED_TEST_LAYERS.issubset(layers):
        raise ValueError("tests must include structural, semantic, and real_project layers")
    candidate_id = str(payload.get("candidate_id") or f"EVC-{uuid.uuid4().hex[:12]}")
    if not candidate_id.startswith("EVC-") or len(candidate_id) > 64:
        raise ValueError("candidate_id must start with EVC-")
    return {
        "schema_version": "1.0",
        "record_type": "candidate",
        "candidate_id": candidate_id,
        "created_at": str(payload.get("created_at") or utc_now()),
        "updated_at": utc_now(),
        "status": "candidate",
        "title": title,
        "domain": domain,
        "hypothesis": hypothesis,
        "proposed_home": proposed_home,
        "target_files": _clean_list(payload.get("target_files"), "target_files"),
        "signal_refs": _clean_list(payload.get("signal_refs"), "signal_refs"),
        "source_refs": _clean_list(payload.get("source_refs"), "source_refs"),
        "source_gap_reason": str(payload.get("source_gap_reason") or "").strip(),
        "sample_refs": _clean_list(payload.get("sample_refs"), "sample_refs"),
        "sample_gap_reason": str(payload.get("sample_gap_reason") or "").strip(),
        "alternatives": alternatives,
        "tests": tests,
        "score": score_candidate(payload.get("score_dimensions") or {}),
        "score_dimensions": payload.get("score_dimensions") or {},
        "guardrails": _clean_list(payload.get("guardrails"), "guardrails"),
        "owner": str(payload.get("owner") or "evolution-runner"),
        "human_approval_required": True,
        "automatic_application_allowed": False,
    }


def register_candidate(repo_root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    candidate = normalize_candidate(payload)
    existing, _invalid = read_jsonl(repo_root / "evolution" / "candidates.jsonl")
    if any(item.get("candidate_id") == candidate["candidate_id"] for item in existing):
        raise ValueError("candidate_id already exists")
    append_jsonl(repo_root / "evolution" / "candidates.jsonl", candidate)
    return candidate


def record_decision(
    repo_root: Path,
    candidate_id: str,
    decision: str,
    *,
    actor: str,
    note: str,
    evidence: str = "",
    candidate_revision: str = "",
    evidence_bundle: str = "",
) -> dict[str, Any]:
    candidates, _invalid = read_jsonl(repo_root / "evolution" / "candidates.jsonl")
    candidate = next((item for item in reversed(candidates) if item.get("candidate_id") == candidate_id), None)
    if not candidate:
        raise ValueError("candidate not found")
    if decision not in ALLOWED_DECISIONS:
        raise ValueError(f"decision must be one of {sorted(ALLOWED_DECISIONS)}")
    actor = actor.strip()
    note = note.strip()
    if not actor or not note:
        raise ValueError("actor and note are required")
    evidence_records, _invalid_evidence = read_jsonl(repo_root / "evolution" / "evidence.jsonl")
    latest_by_layer: dict[str, dict[str, Any]] = {}
    for item in evidence_records:
        if item.get("candidate_id") == candidate_id and item.get("layer") in REQUIRED_TEST_LAYERS:
            latest_by_layer[str(item["layer"])] = item
    overlaid_tests = [
        {**test, **latest_by_layer.get(str(test.get("layer") or ""), {})}
        for test in candidate.get("tests", [])
        if isinstance(test, dict)
    ]
    assessment = assess_candidate(candidate, overlaid_tests)
    current_candidate_revision = candidate_revision_sha256(candidate)
    current_evidence_bundle = evidence_bundle_sha256(latest_by_layer)
    if decision == "approved":
        blockers = assessment["readiness"]["blockers"]
        if blockers:
            raise ValueError("candidate is not ready for approval: " + "; ".join(blockers))
        if candidate_revision and candidate_revision != current_candidate_revision:
            raise ValueError("candidate revision changed; refresh before approval")
        if evidence_bundle and evidence_bundle != current_evidence_bundle:
            raise ValueError("test evidence changed; refresh before approval")
    record = {
        "schema_version": "1.0",
        "record_type": "decision",
        "decision_id": f"EVD-{uuid.uuid4().hex[:12]}",
        "candidate_id": candidate_id,
        "decision": decision,
        "actor": actor,
        "note": note,
        "evidence": evidence.strip(),
        "candidate_revision_sha256": current_candidate_revision,
        "evidence_bundle_sha256": current_evidence_bundle,
        "decided_at": utc_now(),
        "applies_rules": False,
    }
    append_jsonl(repo_root / "evolution" / "decisions.jsonl", record)
    return record


def latest_decisions(repo_root: Path) -> dict[str, dict[str, Any]]:
    records, _invalid = read_jsonl(repo_root / "evolution" / "decisions.jsonl")
    latest: dict[str, dict[str, Any]] = {}
    for item in records:
        candidate_id = str(item.get("candidate_id") or "")
        if candidate_id:
            latest[candidate_id] = item
    return latest


def record_test_evidence(
    repo_root: Path,
    candidate_id: str,
    layer: str,
    status: str,
    *,
    evidence: str,
    command: str = "",
) -> dict[str, Any]:
    candidates, _invalid = read_jsonl(repo_root / "evolution" / "candidates.jsonl")
    if not any(item.get("candidate_id") == candidate_id for item in candidates):
        raise ValueError("candidate not found")
    if layer not in REQUIRED_TEST_LAYERS:
        raise ValueError(f"layer must be one of {sorted(REQUIRED_TEST_LAYERS)}")
    if status not in ALLOWED_TEST_STATUSES:
        raise ValueError(f"status must be one of {sorted(ALLOWED_TEST_STATUSES)}")
    evidence = evidence.strip()
    if not evidence:
        raise ValueError("evidence is required")
    record = {
        "schema_version": "1.0",
        "record_type": "test_evidence",
        "evidence_id": f"EVE-{uuid.uuid4().hex[:12]}",
        "candidate_id": candidate_id,
        "layer": layer,
        "status": status,
        "evidence": evidence,
        "command": command.strip(),
        "recorded_at": utc_now(),
        "grants_approval": False,
    }
    append_jsonl(repo_root / "evolution" / "evidence.jsonl", record)
    return record


def _legacy_pending_count(path: Path) -> int:
    if not path.is_file():
        return 0
    text = path.read_text(encoding="utf-8", errors="ignore")
    return text.count("- status: pending")


def governance_snapshot(repo_root: Path) -> dict[str, Any]:
    candidates, invalid_candidates = read_jsonl(repo_root / "evolution" / "candidates.jsonl")
    decisions, invalid_decisions = read_jsonl(repo_root / "evolution" / "decisions.jsonl")
    versions, invalid_versions = read_jsonl(repo_root / "evolution" / "versions.jsonl")
    evidence_records, invalid_evidence = read_jsonl(repo_root / "evolution" / "evidence.jsonl")
    latest = latest_decisions(repo_root)
    latest_evidence: dict[tuple[str, str], dict[str, Any]] = {}
    for record in evidence_records:
        key = (str(record.get("candidate_id") or ""), str(record.get("layer") or ""))
        if all(key):
            latest_evidence[key] = record
    enriched = []
    for candidate in reversed(candidates):
        item = dict(candidate)
        candidate_id = str(candidate.get("candidate_id") or "")
        decision = latest.get(str(candidate.get("candidate_id") or ""))
        item["latest_decision"] = decision
        item["effective_status"] = decision.get("decision") if decision else candidate.get("status", "candidate")
        item["tests"] = [
            {
                **test,
                **latest_evidence.get(
                    (str(candidate.get("candidate_id") or ""), str(test.get("layer") or "")),
                    {},
                ),
            }
            for test in candidate.get("tests", [])
            if isinstance(test, dict)
        ]
        item["assessment"] = assess_candidate(candidate, item["tests"])
        candidate_hash = candidate_revision_sha256(candidate)
        candidate_evidence = {
            layer: latest_evidence[(candidate_id, layer)]
            for layer in REQUIRED_TEST_LAYERS
            if (candidate_id, layer) in latest_evidence
        }
        evidence_hash = evidence_bundle_sha256(candidate_evidence)
        approval_is_current = bool(
            decision
            and decision.get("decision") == "approved"
            and decision.get("candidate_revision_sha256") == candidate_hash
            and decision.get("evidence_bundle_sha256") == evidence_hash
            and item["assessment"]["readiness"]["level"] == "ready"
        )
        readiness_blockers = list(item["assessment"]["readiness"]["blockers"])
        if readiness_blockers:
            next_blocker = readiness_blockers[0]
        elif not decision:
            next_blocker = "等待用户基于当前候选与证据做出裁决"
        elif decision.get("decision") == "approved" and not approval_is_current:
            next_blocker = "历史批准未绑定当前候选与证据，需要重新批准"
        elif decision.get("decision") == "changes_requested":
            next_blocker = "按人工意见修订候选并重新测试"
        elif decision.get("decision") == "rejected":
            next_blocker = "候选已拒绝；如需继续应新建修订候选"
        else:
            applied = any(
                version.get("candidate_id") == candidate_id and version.get("status") == "applied"
                for version in versions
            )
            next_blocker = "监控已应用版本并保留回滚证据" if applied else "准备精确变更集，应用前再次校验哈希"
        item["approval_binding"] = {
            "candidate_revision_sha256": candidate_hash,
            "evidence_bundle_sha256": evidence_hash,
            "ready_to_approve": item["assessment"]["readiness"]["level"] == "ready",
            "approval_is_current": approval_is_current,
            "legacy_or_stale_approval": bool(decision and decision.get("decision") == "approved" and not approval_is_current),
        }
        item["next_blocker"] = next_blocker
        enriched.append(item)
    source_registry_path = repo_root / "docs" / "knowledge_source_registry.json"
    source_registry = {}
    if source_registry_path.is_file():
        source_registry = json.loads(source_registry_path.read_text(encoding="utf-8"))
    return {
        "ok": True,
        "schema_version": "1.0",
        "generated_at": utc_now(),
        "summary": {
            "candidate_count": len(candidates),
            "approved_count": sum(1 for item in latest.values() if item.get("decision") == "approved"),
            "current_approval_count": sum(
                1 for item in enriched if item["approval_binding"]["approval_is_current"]
            ),
            "stale_approval_count": sum(
                1 for item in enriched if item["approval_binding"]["legacy_or_stale_approval"]
            ),
            "pending_count": sum(1 for item in candidates if str(item.get("candidate_id")) not in latest),
            "version_count": len(versions),
            "legacy_pending_proposal_count": _legacy_pending_count(repo_root / "evolution" / "proposals.md"),
            "invalid_record_count": len(invalid_candidates) + len(invalid_decisions) + len(invalid_versions) + len(invalid_evidence),
        },
        "candidates": enriched,
        "decisions": list(reversed(decisions)),
        "test_evidence": list(reversed(evidence_records)),
        "versions": list(reversed(versions)),
        "source_registry": source_registry,
        "truth_boundary": {
            "score_grants_approval": False,
            "approval_applies_rules": False,
            "real_project_evidence_required_or_explicitly_not_applicable": True,
            "publication_allowed": False,
            "paid_execution_allowed": False,
        },
    }


def _safe_repo_relative(repo_root: Path, value: object, *, allowed_roots: tuple[str, ...]) -> tuple[str, Path]:
    relative = Path(str(value or ""))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("path must be repository-relative")
    normalized = relative.as_posix()
    while normalized.startswith("./"):
        normalized = normalized[2:]
    if not any(normalized == root or normalized.startswith(root + "/") for root in allowed_roots):
        raise ValueError(f"path outside allowed roots: {normalized}")
    target = (repo_root / normalized).resolve()
    if not target.is_relative_to(repo_root.resolve()):
        raise ValueError("path escapes repository")
    return normalized, target


def validate_change_set(repo_root: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    candidate_id = str(manifest.get("candidate_id") or "")
    change_set_id = str(manifest.get("change_set_id") or "")
    if not candidate_id or not change_set_id.startswith("EVCS-"):
        raise ValueError("candidate_id and EVCS- change_set_id are required")
    decisions = latest_decisions(repo_root)
    approval = decisions.get(candidate_id)
    if not approval or approval.get("decision") != "approved":
        raise ValueError("candidate lacks explicit human approval")
    candidates, _invalid_candidates = read_jsonl(repo_root / "evolution" / "candidates.jsonl")
    candidate = next((item for item in reversed(candidates) if item.get("candidate_id") == candidate_id), None)
    if not candidate:
        raise ValueError("candidate not found")
    evidence_records, _invalid_evidence = read_jsonl(repo_root / "evolution" / "evidence.jsonl")
    latest_by_layer: dict[str, dict[str, Any]] = {}
    for item in evidence_records:
        if item.get("candidate_id") == candidate_id and item.get("layer") in REQUIRED_TEST_LAYERS:
            latest_by_layer[str(item["layer"])] = item
    current_candidate_revision = candidate_revision_sha256(candidate)
    current_evidence_bundle = evidence_bundle_sha256(latest_by_layer)
    if approval.get("candidate_revision_sha256") != current_candidate_revision:
        raise ValueError("approval is stale for current candidate revision")
    if approval.get("evidence_bundle_sha256") != current_evidence_bundle:
        raise ValueError("approval is stale for current test evidence")
    if manifest.get("approval_evidence_bundle_sha256") != current_evidence_bundle:
        raise ValueError("change set is not bound to the approved evidence bundle")
    tests = manifest.get("test_evidence")
    if not isinstance(tests, list):
        raise ValueError("test_evidence must be a list")
    layer_status = {
        str(item.get("layer") or ""): str(item.get("status") or "")
        for item in tests
        if isinstance(item, dict)
    }
    if any(layer_status.get(layer) not in {"passed", "not_applicable"} for layer in REQUIRED_TEST_LAYERS):
        raise ValueError("all test layers require passed or not_applicable status")
    operations = manifest.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ValueError("at least one operation is required")
    normalized_operations = []
    change_root = repo_root / "evolution" / "change_sets" / change_set_id
    for operation in operations:
        if not isinstance(operation, dict) or operation.get("kind") != "replace_file":
            raise ValueError("only replace_file operations are supported")
        target_relative, target = _safe_repo_relative(
            repo_root, operation.get("target_path"), allowed_roots=ALLOWED_TARGET_ROOTS
        )
        candidate_relative, candidate_path = _safe_repo_relative(
            repo_root,
            operation.get("candidate_path"),
            allowed_roots=(f"evolution/change_sets/{change_set_id}/candidate",),
        )
        if not candidate_path.is_file():
            raise ValueError(f"candidate file missing: {candidate_relative}")
        expected_before = str(operation.get("before_sha256") or "")
        actual_before = sha256_path(target)
        if expected_before != actual_before:
            raise ValueError(f"before hash mismatch: {target_relative}")
        expected_after = str(operation.get("after_sha256") or "")
        actual_after = sha256_path(candidate_path)
        if expected_after != actual_after:
            raise ValueError(f"after hash mismatch: {target_relative}")
        normalized_operations.append(
            {
                "kind": "replace_file",
                "target_path": target_relative,
                "candidate_path": candidate_relative,
                "before_sha256": actual_before,
                "after_sha256": actual_after,
                "target_existed": target.is_file(),
                "backup_path": (change_root / "backup" / target_relative).relative_to(repo_root).as_posix(),
            }
        )
    result = dict(manifest)
    result["operations"] = normalized_operations
    result["approval_decision_id"] = approval["decision_id"]
    result["candidate_revision_sha256"] = current_candidate_revision
    result["approval_evidence_bundle_sha256"] = current_evidence_bundle
    return result


def apply_change_set(repo_root: Path, manifest_path: Path) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest = validate_change_set(repo_root, manifest)
    change_set_id = manifest["change_set_id"]
    applied: list[dict[str, Any]] = []
    try:
        for operation in manifest["operations"]:
            target = repo_root / operation["target_path"]
            candidate = repo_root / operation["candidate_path"]
            backup = repo_root / operation["backup_path"]
            if target.is_file():
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup)
            atomic_write(target, candidate.read_bytes())
            applied.append(operation)
    except Exception:
        for operation in reversed(applied):
            target = repo_root / operation["target_path"]
            backup = repo_root / operation["backup_path"]
            if operation["target_existed"] and backup.is_file():
                atomic_write(target, backup.read_bytes())
            elif target.is_file() and sha256_path(target) == operation["after_sha256"]:
                target.unlink()
        raise
    record = {
        "schema_version": "1.0",
        "record_type": "version",
        "version_id": f"EVV-{uuid.uuid4().hex[:12]}",
        "candidate_id": manifest["candidate_id"],
        "change_set_id": change_set_id,
        "approval_decision_id": manifest["approval_decision_id"],
        "status": "applied",
        "applied_at": utc_now(),
        "operations": manifest["operations"],
        "test_evidence": manifest["test_evidence"],
        "rollback_available": True,
    }
    append_jsonl(repo_root / "evolution" / "versions.jsonl", record)
    return record


def rollback_version(repo_root: Path, version_id: str, *, actor: str, note: str) -> dict[str, Any]:
    versions, _invalid = read_jsonl(repo_root / "evolution" / "versions.jsonl")
    applied = next(
        (item for item in reversed(versions) if item.get("version_id") == version_id and item.get("status") == "applied"),
        None,
    )
    if not applied:
        raise ValueError("applied version not found")
    if any(item.get("rolled_back_version_id") == version_id for item in versions):
        raise ValueError("version already rolled back")
    actor = actor.strip()
    note = note.strip()
    if not actor or not note:
        raise ValueError("actor and note are required")
    for operation in applied["operations"]:
        target_relative, target = _safe_repo_relative(
            repo_root, operation["target_path"], allowed_roots=ALLOWED_TARGET_ROOTS
        )
        if sha256_path(target) != operation["after_sha256"]:
            raise ValueError(f"current file drift blocks rollback: {target_relative}")
        backup = repo_root / operation["backup_path"]
        if operation["target_existed"]:
            if not backup.is_file() or sha256_path(backup) != operation["before_sha256"]:
                raise ValueError(f"backup evidence missing: {target_relative}")
            atomic_write(target, backup.read_bytes())
        else:
            target.unlink()
    record = {
        "schema_version": "1.0",
        "record_type": "version",
        "version_id": f"EVV-{uuid.uuid4().hex[:12]}",
        "status": "rolled_back",
        "rolled_back_version_id": version_id,
        "candidate_id": applied["candidate_id"],
        "change_set_id": applied["change_set_id"],
        "actor": actor,
        "note": note,
        "rolled_back_at": utc_now(),
        "rollback_available": False,
    }
    append_jsonl(repo_root / "evolution" / "versions.jsonl", record)
    return record
