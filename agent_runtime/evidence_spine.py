"""Additive project-identity and trace sidecars for legacy project packages.

The module intentionally never rewrites a project's manifest, packet, review or
generation ledger.  It creates a separate runtime sidecar that can be disabled
without changing the existing package surface.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SIDECAR_VERSION = "0.1"
SIDECAR_DIRNAME = "evidence_spine"
LEGACY_PROJECT_ID = "project_001"
IDENTITY_RE = re.compile(r"^project_[0-9a-f]{20}$")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"missing required file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def resolve_project_dir(project_dir: Path, work_root: Path) -> Path:
    resolved_project = project_dir.resolve()
    resolved_work_root = work_root.resolve()
    if not resolved_project.is_relative_to(resolved_work_root):
        raise ValueError("project must be inside the configured work root")
    if not resolved_project.is_dir():
        raise ValueError("project directory does not exist")
    manifest_path = resolved_project / "05_runtime" / "project_manifest.json"
    if not manifest_path.is_file():
        raise ValueError("project manifest is missing")
    return resolved_project


def manifest_path(project_dir: Path) -> Path:
    return project_dir / "05_runtime" / "project_manifest.json"


def sidecar_dir(project_dir: Path) -> Path:
    return project_dir / "05_runtime" / SIDECAR_DIRNAME


def relative_project_key(project_dir: Path, work_root: Path) -> str:
    return project_dir.resolve().relative_to(work_root.resolve()).as_posix()


def derived_project_id(project_dir: Path, work_root: Path) -> str:
    """Derive a stable local ID for legacy packages without mutating their manifest."""
    digest = hashlib.sha256(relative_project_key(project_dir, work_root).encode("utf-8")).hexdigest()
    return f"project_{digest[:20]}"


def project_identity(project_dir: Path, work_root: Path) -> dict[str, Any]:
    manifest = read_json(manifest_path(project_dir))
    manifest_project_id = str(manifest.get("project_id") or "").strip()
    if IDENTITY_RE.fullmatch(manifest_project_id):
        canonical_id = manifest_project_id
        identity_source = "manifest"
    else:
        canonical_id = derived_project_id(project_dir, work_root)
        identity_source = "legacy_sidecar"
    return {
        "project_id": canonical_id,
        "active_project_key": f"local:{canonical_id}",
        "project_name": str(manifest.get("project_name") or project_dir.name),
        "project_path": relative_project_key(project_dir, work_root),
        "manifest_project_id": manifest_project_id,
        "identity_source": identity_source,
        "legacy_manifest_id": manifest_project_id == LEGACY_PROJECT_ID,
    }


def inventory_projects(work_root: Path) -> dict[str, Any]:
    resolved_work_root = work_root.resolve()
    if not resolved_work_root.is_dir():
        raise ValueError("work root does not exist")
    projects: list[dict[str, Any]] = []
    for candidate in sorted(path for path in resolved_work_root.iterdir() if path.is_dir()):
        if not (candidate / "05_runtime" / "project_manifest.json").is_file():
            continue
        identity = project_identity(candidate, resolved_work_root)
        identity["sidecar_exists"] = (sidecar_dir(candidate) / "project_context.json").is_file()
        projects.append(identity)
    by_manifest_id: dict[str, list[str]] = {}
    for item in projects:
        raw_id = item["manifest_project_id"] or "<missing>"
        by_manifest_id.setdefault(raw_id, []).append(item["project_path"])
    duplicates = {
        raw_id: paths
        for raw_id, paths in by_manifest_id.items()
        if len(paths) > 1 and raw_id != "<missing>"
    }
    return {
        "version": SIDECAR_VERSION,
        "work_root": str(resolved_work_root),
        "project_count": len(projects),
        "projects": projects,
        "duplicate_manifest_project_ids": duplicates,
        "legacy_project_count": sum(1 for item in projects if item["legacy_manifest_id"]),
    }


def initialize_project_context(project_dir: Path, work_root: Path, actor: str = "system") -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    identity = project_identity(resolved_project, work_root)
    context_path = sidecar_dir(resolved_project) / "project_context.json"
    if context_path.exists():
        existing = read_json(context_path)
        if existing.get("project_id") != identity["project_id"]:
            raise ValueError("existing sidecar identity does not match the project path")
        return existing
    context = {
        "version": SIDECAR_VERSION,
        "record_type": "project_context",
        **identity,
        "classification": "internal",
        "allowed_external_context": [],
        "created_at": utc_now(),
        "created_by": actor,
    }
    write_json(context_path, context)
    append_trace_event(
        resolved_project,
        work_root,
        event_type="project_context_initialized",
        actor=actor,
        subject_type="project_context",
        subject_id=context["project_id"],
        input_versions=[{"kind": "project_manifest", "path": "05_runtime/project_manifest.json"}],
    )
    return context


def load_project_context(project_dir: Path, work_root: Path) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    context_path = sidecar_dir(resolved_project) / "project_context.json"
    context = read_json(context_path)
    current_identity = project_identity(resolved_project, work_root)
    if context.get("project_id") != current_identity["project_id"]:
        raise ValueError("sidecar context does not match the current project identity")
    return context


def append_trace_event(
    project_dir: Path,
    work_root: Path,
    *,
    event_type: str,
    actor: str,
    subject_type: str,
    subject_id: str,
    input_versions: list[dict[str, str]] | None = None,
    trace_id: str | None = None,
    classification: str = "internal",
    checkpoint_id: str | None = None,
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    identity = project_identity(resolved_project, work_root)
    required = {
        "event_type": event_type,
        "actor": actor,
        "subject_type": subject_type,
        "subject_id": subject_id,
    }
    if any(not str(value).strip() for value in required.values()):
        raise ValueError("trace event requires event_type, actor and subject identity")
    if classification not in {"public", "internal", "confidential", "restricted"}:
        raise ValueError("invalid classification")
    event = {
        "version": SIDECAR_VERSION,
        "event_id": f"evt_{uuid.uuid4().hex}",
        "trace_id": trace_id or f"trc_{uuid.uuid4().hex}",
        "project_id": identity["project_id"],
        "active_project_key": identity["active_project_key"],
        "event_type": event_type,
        "actor": actor,
        "subject": {"type": subject_type, "id": subject_id},
        "input_versions": input_versions or [],
        "classification": classification,
        "checkpoint_id": checkpoint_id,
        "occurred_at": utc_now(),
    }
    ledger = sidecar_dir(resolved_project) / "trace_events.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")
    return event


def resolve_project_relative_path(project_dir: Path, relative_path: str) -> Path:
    candidate = (project_dir / relative_path).resolve()
    if not candidate.is_relative_to(project_dir.resolve()):
        raise ValueError("protected path escapes the project")
    return candidate


def create_checkpoint(
    project_dir: Path,
    work_root: Path,
    *,
    label: str,
    protected_paths: list[str],
    actor: str,
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    load_project_context(resolved_project, work_root)
    if not label.strip() or not protected_paths:
        raise ValueError("checkpoint requires a label and protected paths")
    snapshots: list[dict[str, Any]] = []
    for relative_path in protected_paths:
        target = resolve_project_relative_path(resolved_project, relative_path)
        if not target.is_file():
            raise ValueError(f"protected path is not a file: {relative_path}")
        snapshots.append({
            "path": target.relative_to(resolved_project).as_posix(),
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "size_bytes": target.stat().st_size,
        })
    checkpoint = {
        "version": SIDECAR_VERSION,
        "checkpoint_id": f"chk_{uuid.uuid4().hex}",
        "label": label.strip(),
        "project_id": project_identity(resolved_project, work_root)["project_id"],
        "actor": actor,
        "created_at": utc_now(),
        "restore_class": "sidecar_only",
        "protected_files": snapshots,
    }
    ledger = sidecar_dir(resolved_project) / "checkpoints.jsonl"
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(checkpoint, ensure_ascii=False) + "\n")
    append_trace_event(
        resolved_project,
        work_root,
        event_type="checkpoint_created",
        actor=actor,
        subject_type="checkpoint",
        subject_id=checkpoint["checkpoint_id"],
        input_versions=[{"kind": "file", "path": item["path"], "sha256": item["sha256"]} for item in snapshots],
        checkpoint_id=checkpoint["checkpoint_id"],
    )
    return checkpoint


def record_project_decision(
    project_dir: Path,
    work_root: Path,
    *,
    decision_id: str,
    actor: str,
) -> dict[str, Any]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    load_project_context(resolved_project, work_root)
    decisions_path = resolved_project / "00_script" / "project_decisions.json"
    document = read_json(decisions_path)
    decisions = document.get("decisions")
    if not isinstance(decisions, list):
        raise ValueError("project decisions list is missing")
    decision = next((item for item in decisions if isinstance(item, dict) and item.get("decision_id") == decision_id), None)
    if decision is None:
        raise ValueError("decision not found")
    selected_option_id = str(decision.get("selected_option_id") or "").strip()
    if not selected_option_id:
        raise ValueError("decision has no selected option")
    record = {
        "version": SIDECAR_VERSION,
        "record_id": f"dec_{uuid.uuid4().hex}",
        "project_id": project_identity(resolved_project, work_root)["project_id"],
        "decision_id": decision_id,
        "status": str(decision.get("status") or ""),
        "selected_option_id": selected_option_id,
        "source_path": "00_script/project_decisions.json",
        "source_sha256": hashlib.sha256(decisions_path.read_bytes()).hexdigest(),
        "recorded_by": actor,
        "recorded_at": utc_now(),
    }
    ledger = sidecar_dir(resolved_project) / "decision_records.jsonl"
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    append_trace_event(
        resolved_project,
        work_root,
        event_type="decision_recorded",
        actor=actor,
        subject_type="decision",
        subject_id=decision_id,
        input_versions=[{"kind": "project_decisions", "path": record["source_path"], "sha256": record["source_sha256"]}],
    )
    return record


def validate_checkpoint(project_dir: Path, work_root: Path, checkpoint_id: str) -> list[str]:
    """Verify that files named by a sidecar checkpoint still match its baseline."""
    resolved_project = resolve_project_dir(project_dir, work_root)
    load_project_context(resolved_project, work_root)
    ledger = sidecar_dir(resolved_project) / "checkpoints.jsonl"
    if not ledger.is_file():
        return ["checkpoint ledger is missing"]
    checkpoint: dict[str, Any] | None = None
    for line_number, line in enumerate(ledger.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            return [f"checkpoint record {line_number} is invalid JSON"]
        if item.get("checkpoint_id") == checkpoint_id:
            checkpoint = item
            break
    if checkpoint is None:
        return ["checkpoint not found"]
    errors: list[str] = []
    protected_files = checkpoint.get("protected_files")
    if not isinstance(protected_files, list):
        return ["checkpoint protected_files is invalid"]
    for item in protected_files:
        if not isinstance(item, dict):
            errors.append("checkpoint contains an invalid protected file")
            continue
        relative_path = str(item.get("path") or "")
        try:
            target = resolve_project_relative_path(resolved_project, relative_path)
        except ValueError:
            errors.append(f"checkpoint path escapes the project: {relative_path}")
            continue
        if not target.is_file():
            errors.append(f"checkpoint file is missing: {relative_path}")
            continue
        actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual_hash != item.get("sha256"):
            errors.append(f"checkpoint hash mismatch: {relative_path}")
    return errors


def validate_sidecar(project_dir: Path, work_root: Path) -> list[str]:
    resolved_project = resolve_project_dir(project_dir, work_root)
    context = load_project_context(resolved_project, work_root)
    errors: list[str] = []
    ledger = sidecar_dir(resolved_project) / "trace_events.jsonl"
    if not ledger.is_file():
        return ["trace ledger is missing"]
    for line_number, line in enumerate(ledger.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            errors.append(f"trace event {line_number} is invalid JSON")
            continue
        if event.get("project_id") != context.get("project_id"):
            errors.append(f"trace event {line_number} project_id mismatch")
        if event.get("active_project_key") != context.get("active_project_key"):
            errors.append(f"trace event {line_number} active_project_key mismatch")
        if not event.get("trace_id") or not event.get("event_type"):
            errors.append(f"trace event {line_number} lacks trace identity")
    return errors
