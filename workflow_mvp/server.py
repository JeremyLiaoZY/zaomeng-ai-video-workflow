#!/usr/bin/env python3

from __future__ import annotations

import json
import base64
import hashlib
import math
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import tomllib
import uuid
import zipfile
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib import error as urllib_error
from urllib import request as urllib_request


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_runtime.production_orchestrator import (
    load_run as load_production_run,
    pause_run as pause_production_run,
    public_status as production_public_status,
    resume_run as resume_production_run,
    state_path as production_state_path,
)
from agent_runtime.cost_authorization import (
    paid_image_authorization_status,
    require_paid_image_authorization,
)
from agent_runtime.system_health import render_health_markdown, run_system_health
from agent_runtime.provider_execution import (
    prepare_execution_queue,
    public_execution_snapshot,
)
from agent_runtime.provider_worker import run_zero_cost_pipeline_acceptance
from agent_runtime.evolution_governance import (
    governance_snapshot,
    record_decision as record_evolution_decision,
    register_candidate as register_evolution_candidate,
)
from agent_runtime.scene_blocking_map import load_scene_blocking_maps
from scripts.review_gate_state import invalidate_gate

STATIC_DIR = REPO_ROOT / "workflow_mvp" / "static"
TASK_TEMPLATE_PATH = REPO_ROOT / "agent_runtime" / "task.template.json"
TASKS_DIR = REPO_ROOT / ".tmp" / "tasks"
EXPORTS_DIR = REPO_ROOT / ".tmp" / "workbench_exports"
RUNNER_PATH = REPO_ROOT / "scripts" / "run_agent_mvp.sh"
REVIEW_PREP_PATH = REPO_ROOT / "scripts" / "prepare_review_request.py"
REVIEW_RUN_PATH = REPO_ROOT / "scripts" / "run_packet_review_mvp.py"
EVOLUTION_RUN_PATH = REPO_ROOT / "scripts" / "evolution_runner_mvp.py"
PROMPT_COMPILER_PATH = REPO_ROOT / "scripts" / "compile_shot_artifacts_mvp.py"
AI_DIRECTOR_SCHEMA_PATH = REPO_ROOT / "workflow_mvp" / "ai_director_response.schema.json"
ASSET_AI_REVIEW_SCHEMA_PATH = REPO_ROOT / "workflow_mvp" / "asset_ai_review_response.schema.json"
HOST = "127.0.0.1"
PORT = int(os.environ.get("WORKFLOW_MVP_PORT", "8765"))
MAX_REQUEST_BYTES = 64 * 1024
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_AUDIO_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_VIDEO_UPLOAD_BYTES = 512 * 1024 * 1024
MAX_VOICE_REFERENCE_SECONDS = 180.0
MAX_SUBPROCESS_OUTPUT = 100_000
IMAGE_GENERATION_MODEL = os.environ.get("WORKFLOW_IMAGE_MODEL", "gpt-image-2")
IMAGE_GENERATION_TIMEOUT = int(os.environ.get("WORKFLOW_IMAGE_TIMEOUT", "240"))
DEFAULT_REWORK_ATTEMPT_BUDGET = 3
ALLOWED_PACKET_TYPES = {"story_packet", "asset_packet", "shot_keyframe_packet", "video_delivery_packet"}
ALLOWED_TASK_TYPES = {"script_to_shot_package", "scriptwriting", "script_breakdown", "auto"}
ALLOWED_WORKFLOW_MODES = {"manual_render", "full_auto_render"}
ALLOWED_ENTRY_STAGES = {"auto", "universal_intake", "scriptwriting", "script_breakdown"}
ALLOWED_SEQUENCE_STATE_MODES = {"auto", "off", "required"}
ALLOWED_RENDER_STRATEGIES = {"auto", "one_prompt_multishot", "shot_per_clip"}
ALLOWED_TARGET_MODELS = {"seedance_2_0", "kling"}
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
PROJECT_ID_RE = re.compile(r"^project_[0-9a-f]{20}$")
REWORK_QUEUE_LOCK = threading.RLock()
REWORK_WORKERS: dict[str, threading.Thread] = {}
CANVAS_LAYOUT_VERSION = "1.0"
CANVAS_LAYOUT_MODES = {"workflow", "assets", "shots"}
CANVAS_LAYOUT_FILENAME = "workbench_canvas_layout.json"
MAX_CANVAS_NODES = 600
MAX_CANVAS_EDGES = 1200


def ensure_workspace_path(value: object, *, must_exist: bool = False) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("path is required")
    candidate = Path(value)
    resolved = candidate.resolve() if candidate.is_absolute() else (REPO_ROOT / candidate).resolve()
    try:
        resolved.relative_to(REPO_ROOT.resolve())
    except ValueError as exc:
        raise ValueError("path must stay inside the repository workspace") from exc
    if must_exist and not resolved.exists():
        raise ValueError(f"path does not exist: {resolved}")
    return resolved


def ensure_project_output_path(value: object) -> Path:
    resolved = ensure_workspace_path(value)
    allowed_roots = [(REPO_ROOT / "work").resolve(), (REPO_ROOT / "output").resolve()]
    if not any(resolved != root and resolved.is_relative_to(root) for root in allowed_roots):
        raise ValueError("target_project_dir must be a child of work/ or output/")
    return resolved


def validate_payload_object(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("JSON body must be an object")
    return payload


def bounded_text(value: object, field: str, maximum: int) -> str:
    text = str(value or "").strip()
    if len(text) > maximum:
        raise ValueError(f"{field} exceeds {maximum} characters")
    return text


def validate_content_length(raw_value: object, *, maximum: int = MAX_REQUEST_BYTES) -> int:
    try:
        length = int(str(raw_value or "0"))
    except ValueError as exc:
        raise ValueError("invalid Content-Length") from exc
    if length < 0:
        raise ValueError("invalid Content-Length")
    if length > maximum:
        raise OverflowError("request_too_large")
    return length


def build_evolution_command(payload: dict, expected_token: str | None = None) -> list[str]:
    mode = str(payload.get("mode") or "preview")
    cmd = [str(EVOLUTION_RUN_PATH)]
    if mode == "commit_proposals":
        expected = expected_token if expected_token is not None else os.environ.get("WORKFLOW_EVOLUTION_TOKEN", "")
        supplied = str(payload.get("approval_token") or "")
        if not expected or not secrets.compare_digest(expected, supplied):
            raise PermissionError("evolution_commit_not_authorized")
        cmd.append("--commit-proposals")
    elif mode != "preview":
        raise ValueError("unsupported evolution mode")
    return cmd


def load_task_template() -> dict:
    return json.loads(TASK_TEMPLATE_PATH.read_text(encoding="utf-8"))


def read_json_if_exists(path: Path, default: object) -> object:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def read_text_if_exists(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore") if path.exists() else ""


def load_image_api_config() -> tuple[str, str]:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    base_url = os.environ.get("OPENAI_BASE_URL", "").strip()
    if not key:
        auth_path = Path.home() / ".codex" / "auth.json"
        auth = read_json_if_exists(auth_path, {})
        if isinstance(auth, dict):
            key = str(auth.get("OPENAI_API_KEY") or "").strip()
    if not base_url:
        config_path = Path.home() / ".codex" / "config.toml"
        if config_path.is_file():
            config = tomllib.loads(config_path.read_text(encoding="utf-8"))
            provider_name = str(config.get("model_provider") or "")
            provider = (config.get("model_providers") or {}).get(provider_name, {})
            if isinstance(provider, dict):
                base_url = str(provider.get("base_url") or "").strip()
    if not key:
        raise RuntimeError("未找到图片生成 API 密钥")
    return key, (base_url or "https://api.openai.com").rstrip("/")


def image_generation_capability(project_dir: Path | None = None, authorization_id: str = "") -> dict:
    try:
        _key, base_url = load_image_api_config()
    except (OSError, ValueError, RuntimeError, tomllib.TOMLDecodeError):
        result = {"configured": False, "model": IMAGE_GENERATION_MODEL, "paid_authorized": False}
        if project_dir is not None:
            result["authorization"] = paid_image_authorization_status(
                project_dir, model=IMAGE_GENERATION_MODEL, authorization_id=authorization_id
            )
        return result
    result = {
        "configured": True,
        "model": IMAGE_GENERATION_MODEL,
        "provider": urlparse(base_url).hostname or "configured-provider",
        "paid_authorized": False,
    }
    if project_dir is not None:
        authorization = paid_image_authorization_status(
            project_dir, model=IMAGE_GENERATION_MODEL, authorization_id=authorization_id
        )
        result["authorization"] = authorization
        result["paid_authorized"] = authorization["allowed"]
    return result


def request_origin_allowed(origin: object, sec_fetch_site: object, host_header: object) -> bool:
    fetch_site = str(sec_fetch_site or "").strip().lower()
    if fetch_site and fetch_site not in {"same-origin", "none"}:
        return False
    origin_text = str(origin or "").strip()
    if not origin_text:
        return True
    parsed = urlparse(origin_text)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        return False
    request_host = str(host_header or "").strip().lower()
    return not request_host or parsed.netloc.lower() == request_host


def multipart_body(fields: dict[str, str], files: list[tuple[str, Path]]) -> tuple[bytes, str]:
    boundary = f"----Zaomengcang{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(),
            str(value).encode("utf-8"),
            b"\r\n",
        ])
    for field_name, path in files:
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="{field_name}"; filename="{path.name}"\r\n'.encode(),
            f"Content-Type: {content_type}\r\n\r\n".encode(),
            path.read_bytes(),
            b"\r\n",
        ])
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def persist_generated_image(payload: dict, output_path: Path, *, size: str) -> dict:
    item = (payload.get("data") or [{}])[0]
    encoded = item.get("b64_json")
    if not encoded:
        raise RuntimeError("图片生成接口未返回图片数据")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".generating")
    temporary.write_bytes(base64.b64decode(encoded))
    temporary.replace(output_path)
    return {
        "model": str(payload.get("model") or IMAGE_GENERATION_MODEL),
        "quality": str(payload.get("quality") or "low"),
        "size": str(payload.get("size") or size),
        "usage": payload.get("usage") if isinstance(payload.get("usage"), dict) else {},
        "revised_prompt": str(item.get("revised_prompt") or ""),
    }


def image_api_error(exc: urllib_error.HTTPError) -> RuntimeError:
    raw = exc.read().decode("utf-8", errors="replace")
    try:
        detail = json.loads(raw).get("error", {}).get("message") or raw
    except json.JSONDecodeError:
        detail = raw
    return RuntimeError(f"图片生成接口返回 {exc.code}：{str(detail)[:1200]}")


def call_gpt_image_generate(prompt: str, output_path: Path, *, size: str) -> dict:
    key, base_url = load_image_api_config()
    body = json.dumps({
        "model": IMAGE_GENERATION_MODEL,
        "prompt": prompt,
        "size": size,
        "quality": "low",
        "output_format": "png",
    }, ensure_ascii=False).encode("utf-8")
    request = urllib_request.Request(
        f"{base_url}/v1/images/generations",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib_request.urlopen(request, timeout=IMAGE_GENERATION_TIMEOUT) as response:
            payload = json.loads(response.read())
    except urllib_error.HTTPError as exc:
        raise image_api_error(exc) from exc
    except urllib_error.URLError as exc:
        raise RuntimeError(f"图片生成接口连接失败：{exc.reason}") from exc
    return persist_generated_image(payload, output_path, size=size)


def call_gpt_image_edit(prompt: str, reference_paths: list[Path], output_path: Path, *, size: str) -> dict:
    key, base_url = load_image_api_config()
    valid_references = [path for path in reference_paths if path.is_file()][:8]
    if not valid_references:
        raise RuntimeError("当前返工任务没有可用的图片参考")
    body, content_type = multipart_body(
        {
            "model": IMAGE_GENERATION_MODEL,
            "prompt": prompt,
            "size": size,
            "quality": "low",
            "output_format": "png",
        },
        [("image[]", path) for path in valid_references],
    )
    request = urllib_request.Request(
        f"{base_url}/v1/images/edits",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": content_type},
        method="POST",
    )
    try:
        with urllib_request.urlopen(request, timeout=IMAGE_GENERATION_TIMEOUT) as response:
            payload = json.loads(response.read())
    except urllib_error.HTTPError as exc:
        raise image_api_error(exc) from exc
    except urllib_error.URLError as exc:
        raise RuntimeError(f"图片生成接口连接失败：{exc.reason}") from exc
    return persist_generated_image(payload, output_path, size=size)


def resolve_work_project(project_name: str) -> Path:
    if not PROJECT_NAME_RE.fullmatch(project_name):
        raise ValueError("invalid project name")
    project_dir = (REPO_ROOT / "work" / project_name).resolve()
    work_root = (REPO_ROOT / "work").resolve()
    if not project_dir.is_relative_to(work_root) or not project_dir.is_dir():
        raise ValueError("project not found")
    return project_dir


def workbench_project_identity(project_dir: Path) -> dict[str, str]:
    """Return a stable per-directory runtime identity without rewriting legacy manifests."""
    work_root = (REPO_ROOT / "work").resolve()
    resolved_project = project_dir.resolve()
    try:
        relative_key = resolved_project.relative_to(work_root).as_posix()
    except ValueError:
        # Tests and maintenance tools may inject a temporary project directory.
        # Its resolved path is still stable for that runtime and cannot collide
        # with a registered work/ project through the normal resolver.
        relative_key = resolved_project.as_posix()
    manifest = read_json_if_exists(project_dir / "05_runtime" / "project_manifest.json", {})
    manifest_id = str(manifest.get("project_id") or "").strip()
    if PROJECT_ID_RE.fullmatch(manifest_id):
        project_id = manifest_id
        source = "manifest"
    else:
        digest = hashlib.sha256(relative_key.encode("utf-8")).hexdigest()
        project_id = f"project_{digest[:20]}"
        source = "derived_from_project_key"
    return {
        "project_id": project_id,
        "active_project_key": f"local:{project_id}",
        "identity_source": source,
    }


def _canvas_number(value: object, field: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a number") from exc
    if not math.isfinite(number) or number < minimum or number > maximum:
        raise ValueError(f"{field} is outside the allowed range")
    return round(number, 3)


def _canvas_id(value: object, field: str) -> str:
    text = str(value or "").strip()
    if not text or len(text) > 180 or any(ord(char) < 32 for char in text):
        raise ValueError(f"invalid {field}")
    return text


def default_canvas_layout(project_dir: Path) -> dict:
    return {
        "version": CANVAS_LAYOUT_VERSION,
        "project_id": workbench_project_identity(project_dir)["project_id"],
        "revision": 0,
        "updated_at": "",
        "modes": {
            mode: {
                "viewport": {"x": 80.0, "y": 80.0, "zoom": 1.0},
                "nodes": {},
                "manual_edges": [],
            }
            for mode in sorted(CANVAS_LAYOUT_MODES)
        },
    }


def sanitize_canvas_mode(value: object) -> dict:
    payload = value if isinstance(value, dict) else {}
    viewport = payload.get("viewport") if isinstance(payload.get("viewport"), dict) else {}
    sanitized_viewport = {
        "x": _canvas_number(viewport.get("x", 80), "viewport.x", -100_000, 100_000),
        "y": _canvas_number(viewport.get("y", 80), "viewport.y", -100_000, 100_000),
        "zoom": _canvas_number(viewport.get("zoom", 1), "viewport.zoom", 0.2, 2.5),
    }

    raw_nodes = payload.get("nodes") if isinstance(payload.get("nodes"), dict) else {}
    if len(raw_nodes) > MAX_CANVAS_NODES:
        raise ValueError(f"canvas nodes exceed {MAX_CANVAS_NODES}")
    nodes: dict[str, dict] = {}
    for raw_id, raw_position in raw_nodes.items():
        node_id = _canvas_id(raw_id, "node id")
        if not isinstance(raw_position, dict):
            raise ValueError(f"invalid position for {node_id}")
        nodes[node_id] = {
            "x": _canvas_number(raw_position.get("x"), f"nodes.{node_id}.x", -100_000, 100_000),
            "y": _canvas_number(raw_position.get("y"), f"nodes.{node_id}.y", -100_000, 100_000),
        }

    raw_edges = payload.get("manual_edges") if isinstance(payload.get("manual_edges"), list) else []
    if len(raw_edges) > MAX_CANVAS_EDGES:
        raise ValueError(f"canvas edges exceed {MAX_CANVAS_EDGES}")
    edges: list[dict] = []
    edge_ids: set[str] = set()
    for raw_edge in raw_edges:
        if not isinstance(raw_edge, dict):
            raise ValueError("invalid canvas edge")
        source = _canvas_id(raw_edge.get("source"), "edge source")
        target = _canvas_id(raw_edge.get("target"), "edge target")
        edge_id = _canvas_id(raw_edge.get("id") or f"manual:{source}:{target}", "edge id")
        if source == target or edge_id in edge_ids:
            continue
        edge_ids.add(edge_id)
        edges.append({"id": edge_id, "source": source, "target": target, "kind": "manual"})
    return {"viewport": sanitized_viewport, "nodes": nodes, "manual_edges": edges}


def load_canvas_layout(project_dir: Path) -> dict:
    default = default_canvas_layout(project_dir)
    path = project_dir / "05_runtime" / CANVAS_LAYOUT_FILENAME
    raw = read_json_if_exists(path, default)
    if not isinstance(raw, dict) or raw.get("project_id") != default["project_id"]:
        return default
    raw_modes = raw.get("modes") if isinstance(raw.get("modes"), dict) else {}
    return {
        "version": CANVAS_LAYOUT_VERSION,
        "project_id": default["project_id"],
        "revision": max(0, int(raw.get("revision") or 0)),
        "updated_at": str(raw.get("updated_at") or ""),
        "modes": {
            mode: sanitize_canvas_mode(raw_modes.get(mode, default["modes"][mode]))
            for mode in sorted(CANVAS_LAYOUT_MODES)
        },
    }


def save_canvas_layout(project_name: str, payload: dict) -> dict:
    project_dir = resolve_work_project(project_name)
    current = load_canvas_layout(project_dir)
    mode = str(payload.get("mode") or "").strip()
    if mode not in CANVAS_LAYOUT_MODES:
        raise ValueError("unsupported canvas mode")
    try:
        expected_revision = int(payload.get("expected_revision"))
    except (TypeError, ValueError) as exc:
        raise ValueError("expected_revision is required") from exc
    if expected_revision != current["revision"]:
        raise RuntimeError("canvas_layout_conflict")

    current["modes"][mode] = sanitize_canvas_mode(payload)
    current["revision"] += 1
    current["updated_at"] = datetime.now(timezone.utc).isoformat()
    path = project_dir / "05_runtime" / CANVAS_LAYOUT_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.saving")
    temporary.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return current


def _chinese_episode_number(value: str) -> int | None:
    match = re.search(r"第\s*([0-9]+|[零〇一二两三四五六七八九十百]+)\s*集", value)
    if not match:
        return None
    token = match.group(1)
    if token.isdigit():
        return int(token)
    digits = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if token == "十":
        return 10
    if "百" in token:
        left, right = token.split("百", 1)
        return digits.get(left, 1) * 100 + (_chinese_episode_number(f"第{right}集") or 0)
    if "十" in token:
        left, right = token.split("十", 1)
        return digits.get(left, 1) * 10 + digits.get(right, 0)
    number = 0
    for char in token:
        number = number * 10 + digits.get(char, 0)
    return number or None


def workbench_project_hierarchy(project_dir: Path, manifest: dict) -> dict:
    """Infer series/episode display metadata without rewriting project files."""
    library = read_json_if_exists(project_dir / "01_assets" / "asset_library_manifest.json", {})
    project_name = str(manifest.get("project_name") or library.get("project_name") or project_dir.name).strip()
    parts = [part.strip() for part in re.split(r"[｜|]", project_name, maxsplit=1)]
    inferred_series_name = parts[0] if parts else project_name
    inferred_episode_name = parts[1] if len(parts) > 1 else ""
    library_name = str(library.get("project_name") or "").strip()
    series_name = str(manifest.get("series_name") or (library_name if len(parts) == 1 and library_name else inferred_series_name) or project_name).strip()
    episode_name = str(manifest.get("episode_name") or inferred_episode_name).strip()
    episode_number = manifest.get("episode_number")
    if not isinstance(episode_number, int) or episode_number < 1:
        episode_number = _chinese_episode_number(episode_name or project_name)
    if episode_number is None:
        key_match = re.search(r"(?:^|[_-])ep(?:isode)?[_-]?0*([0-9]+)(?:$|[_-])", project_dir.name, re.I)
        episode_number = int(key_match.group(1)) if key_match else None
    episode_label = f"第{episode_number}集" if episode_number else (episode_name or "单篇")
    series_digest = hashlib.sha256(series_name.casefold().encode("utf-8")).hexdigest()[:16]
    return {
        "series_id": str(manifest.get("series_id") or f"series_{series_digest}"),
        "series_name": series_name,
        "episode_id": str(manifest.get("episode_id") or (f"EP{episode_number:02d}" if episode_number else "SINGLE")),
        "episode_number": episode_number,
        "episode_name": episode_name or episode_label,
        "episode_label": episode_label,
        "hierarchy_source": "manifest" if manifest.get("series_id") and manifest.get("episode_id") else "manifest_and_read_only_inference",
    }


def media_url(project_name: str, relative_path: str) -> str:
    return f"/media/{project_name}/{relative_path}"


def extract_asset_prompt_section(text: str, asset_id: object) -> str:
    """Return the matching Markdown asset card instead of the whole prompt packet."""
    token = str(asset_id or "").strip().upper()
    if not text or not token:
        return text
    lines = text.splitlines()
    start = -1
    level = 0
    for index, line in enumerate(lines):
        match = re.match(r"^(#{2,6})\s+(.+)$", line.strip())
        if match and token in match.group(2).upper():
            start = index
            level = len(match.group(1))
            break
    if start < 0:
        return text
    end = len(lines)
    for index in range(start + 1, len(lines)):
        match = re.match(r"^(#{2,6})\s+", lines[index].strip())
        if match and len(match.group(1)) <= level:
            end = index
            break
    return "\n".join(lines[start:end]).strip() + "\n"


def asset_prompt_data(project_dir: Path, asset: dict, output_path: str) -> tuple[str, str]:
    output_name = Path(output_path).name
    candidates: list[str] = []
    output_paths = asset.get("output_paths", [])
    output_paths = output_paths if isinstance(output_paths, list) else []
    try:
        output_index = [str(value) for value in output_paths].index(output_path)
    except ValueError:
        output_index = -1
    # File names are intentionally human-readable.  Resolve their prompt card
    # through the asset manifest first instead of relying on old ID fragments
    # such as `look01` or `state-wet` in the file name.
    look_assets = [item for item in asset.get("look_assets", []) if isinstance(item, dict)]
    state_variants = [item for item in asset.get("state_variants", []) if isinstance(item, dict)]
    if output_index > 0 and output_index <= len(look_assets):
        candidates.append(str(look_assets[output_index - 1].get("prompt_path") or ""))
    elif state_variants and output_index >= max(1, len(output_paths) - len(state_variants)):
        candidates.extend(str(item.get("prompt_path") or item.get("card_path") or "") for item in state_variants)
    if "spatial-master-wide" in output_name:
        candidates.append(str(asset.get("spatial_master_path") or ""))
    if "camera-coverage" in output_name:
        candidates.append(str(asset.get("camera_coverage_path") or ""))
    if "nine-grid" in output_name or "nine_grid" in output_name:
        candidates.append(str(asset.get("nine_grid_path") or ""))
    if "master" in output_name and "spatial-master-wide" not in output_name:
        candidates.append(str(asset.get("master_scene_path") or ""))
    if "look" in output_name:
        candidates.extend(
            str(item.get("prompt_path") or "")
            for item in asset.get("look_assets", [])
            if isinstance(item, dict)
        )
    if "state" in output_name:
        for item in asset.get("state_variants", []):
            if not isinstance(item, dict):
                continue
            candidates.append(str(item.get("prompt_path") or item.get("card_path") or ""))
    candidates.extend(
        str(asset.get(key) or "")
        for key in (
            "base_prompt_path",
            "master_scene_path",
            "nine_grid_path",
            "palette_path",
            "card_path",
        )
    )
    for relative in candidates:
        if not relative:
            continue
        text = read_text_if_exists(project_dir / relative)
        if text:
            return extract_asset_prompt_section(text, asset.get("asset_id")), relative
    return "", ""


def asset_prompt(project_dir: Path, asset: dict, output_path: str) -> str:
    return asset_prompt_data(project_dir, asset, output_path)[0]


def asset_groups(library: dict) -> list[tuple[str, list[dict]]]:
    return [
        ("character", library.get("characters", [])),
        ("scene", library.get("locations", [])),
        ("prop", library.get("props", [])),
        ("palette", library.get("color_palettes", [])),
        ("composition", library.get("composition_keyframes", [])),
    ]


def render_manifest_items(render_manifest: dict) -> list[dict]:
    items: list[dict] = []
    if isinstance(render_manifest.get("items"), list):
        items.extend(item for item in render_manifest["items"] if isinstance(item, dict))
    for wave in render_manifest.get("waves", []) if isinstance(render_manifest, dict) else []:
        if isinstance(wave, dict) and isinstance(wave.get("items"), list):
            items.extend(item for item in wave["items"] if isinstance(item, dict))
    return items


def find_render_manifest_item(render_manifest: dict, asset_id: str, output_path: str) -> dict | None:
    items = render_manifest_items(render_manifest)
    for item in items:
        if str(item.get("asset_id")) == asset_id and str(item.get("output_path")) == output_path:
            return item
    # A library parent can expose several output variants while the render
    # manifest gives each variant its own asset ID. The project-local output
    # path remains the stable one-to-one key for importing and reviewing it.
    for item in items:
        if str(item.get("output_path")) == output_path:
            return item
    return None


def normalized_asset_review(render_item: dict | None) -> dict:
    if isinstance(render_item, dict) and isinstance(render_item.get("review"), dict):
        review = render_item["review"]
        ai = dict(review.get("ai") or {"status": "pending", "note": "", "reviewed_at": ""})
        ai["note"] = clean_ai_review_text(ai.get("note"))
        return {
            "ai": ai,
            "human": dict(review.get("human") or {"status": "pending", "note": "", "reviewed_at": ""}),
        }
    reviewer = str((render_item or {}).get("reviewed_by") or "")
    reviewed_at = str((render_item or {}).get("reviewed_at") or "")
    return {
        "ai": {"status": "approved" if reviewer == "Codex asset review" else "pending", "note": "", "reviewed_at": reviewed_at if reviewer == "Codex asset review" else ""},
        "human": {"status": "approved" if reviewer == "项目负责人" else "pending", "note": "", "reviewed_at": reviewed_at if reviewer == "项目负责人" else ""},
    }


def clean_ai_review_text(value: object) -> str:
    text = str(value or "").strip()
    marker = "本次审核对象"
    marker_index = text.find(marker)
    return text[marker_index:].strip() if marker_index >= 0 else text


def append_asset_review_history(render_item: dict, entry: dict) -> None:
    history = render_item.setdefault("review_history", [])
    if not isinstance(history, list):
        history = []
        render_item["review_history"] = history
    history.append(entry)
    del history[:-20]


def active_rework_task(project_dir: Path, asset_key: str) -> tuple[Path, dict, dict | None]:
    queue_path = project_dir / "05_runtime" / "asset_rework_queue.json"
    queue = read_json_if_exists(queue_path, {"version": "1.0", "items": []})
    if not isinstance(queue, dict):
        queue = {"version": "1.0", "items": []}
    items = queue.setdefault("items", [])
    if not isinstance(items, list):
        items = []
        queue["items"] = items
    active_states = {
        "awaiting_rework", "awaiting_ai_discussion", "ai_rework_ready", "queued", "generating",
        "candidate_generated", "ai_reviewing", "retry_queued", "awaiting_human_approval",
        "ai_review_failed", "generation_failed", "needs_human_intervention",
        "awaiting_cost_authorization", "candidate_imported",
    }
    existing = next(
        (
            item for item in reversed(items)
            if isinstance(item, dict)
            and str(item.get("asset_key")) == asset_key
            and str(item.get("status")) in active_states
        ),
        None,
    )
    return queue_path, queue, existing


def upsert_asset_rework_task(
    project_dir: Path,
    *,
    asset_key: str,
    asset_id: str,
    source_path: str,
    trigger: str,
    reason: str,
    ai_review: dict | None = None,
    visual_target_contract: dict | None = None,
) -> dict:
    queue_path, queue, task = active_rework_task(project_dir, asset_key)
    timestamp = datetime.now(timezone.utc).isoformat()
    if task is None:
        task = {
            "task_id": f"asset-rework-{asset_id}-{uuid.uuid4().hex[:8]}",
            "asset_key": asset_key,
            "asset_id": asset_id,
            "source_path": source_path,
            "created_at": timestamp,
        }
        queue["items"].append(task)
    task.update({
        "status": "ai_rework_ready" if trigger == "ai" else "awaiting_rework",
        "last_updated_at": timestamp,
        "last_trigger": trigger,
        "revised_prompt": str(task.get("revised_prompt") or ""),
        "attempt_index": int(task.get("attempt_index") or 0),
        "attempt_budget": int(task.get("attempt_budget") or DEFAULT_REWORK_ATTEMPT_BUDGET),
        "generation_origin": str(task.get("generation_origin") or "rework"),
        "next_action": "造梦舱将自动生成新的候选图片；旧图和审核记录会保留。新候选会先经过AI初审，通过后再等待人工批准。",
    })
    if visual_target_contract:
        task["visual_target_contract"] = visual_target_contract
    if trigger == "ai":
        task.update({
            "ai_rejection_reason": reason,
            "ai_review_summary": str((ai_review or {}).get("summary") or ""),
            "ai_blocking_issues": list((ai_review or {}).get("blocking_issues") or []),
            "rework_direction": str((ai_review or {}).get("rework_direction") or ""),
            "revised_prompt": str((ai_review or {}).get("rework_prompt") or task.get("revised_prompt") or ""),
        })
    else:
        task["human_rejection_reason"] = reason
    queue_path.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return task


def find_registered_asset(project_name: str, asset_key: object) -> tuple[Path, dict, str, dict, dict, dict]:
    project_dir = resolve_work_project(project_name)
    library_path = project_dir / "01_assets" / "asset_library_manifest.json"
    render_path = project_dir / "01_assets" / "render_manifest.json"
    library = read_json_if_exists(library_path, {})
    render_manifest = read_json_if_exists(render_path, {})
    if not isinstance(library, dict) or not isinstance(render_manifest, dict):
        raise ValueError("asset manifests are invalid")
    flattened = flatten_assets(project_name, project_dir, library, render_manifest)
    target = next((asset for asset in flattened if asset["id"] == asset_key), None)
    # Asset cards used to embed the source filename in their key.  Human
    # readable file renames must not strand an older review/rework record.
    if target is None:
        parts = str(asset_key or "").split(":", 2)
        if len(parts) >= 2 and parts[1].isdigit():
            legacy_prefix = f"{parts[0]}:{parts[1]}:"
            target = next((asset for asset in flattened if asset["id"].startswith(legacy_prefix)), None)
    if not target:
        raise ValueError("registered asset not found")
    for _asset_type, items in asset_groups(library):
        for asset in items if isinstance(items, list) else []:
            if not isinstance(asset, dict) or str(asset.get("asset_id")) != target["asset_id"]:
                continue
            output_paths = [str(asset.get("output_path"))] if asset.get("output_path") else [str(path) for path in asset.get("output_paths", [])]
            if target["path"] in output_paths:
                return project_dir, library, target["path"], asset, render_manifest, target
    raise ValueError("registered asset output not found")


def update_asset_output_path(asset: dict, old_relative: str, new_relative: str) -> None:
    if str(asset.get("output_path") or "") == old_relative:
        asset["output_path"] = new_relative
    outputs = asset.get("output_paths")
    if isinstance(outputs, list):
        asset["output_paths"] = [new_relative if str(path) == old_relative else path for path in outputs]
    statuses = asset.get("output_statuses")
    if isinstance(statuses, dict) and old_relative in statuses:
        statuses[new_relative] = statuses.pop(old_relative)


def update_asset_output_status(asset: dict, relative: str, status: str, reason: str) -> None:
    if asset.get("output_path"):
        asset["status"] = status
    else:
        statuses = asset.setdefault("output_statuses", {})
        if not isinstance(statuses, dict):
            statuses = {}
            asset["output_statuses"] = statuses
        statuses[relative] = status
        outputs = [str(path) for path in asset.get("output_paths", [])]
        current = [str(statuses.get(path, asset.get("status", "planned"))) for path in outputs]
        if current and all(value == "approved" for value in current):
            asset["status"] = "approved"
        elif status == "needs_regeneration":
            asset["status"] = "needs_regeneration"
        else:
            asset["status"] = "needs_review"
    asset["status_reason"] = reason


def invalidate_review_for_asset_update(project_dir: Path, reason: str) -> list[str]:
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    manifest = read_json_if_exists(manifest_path, {})
    if not isinstance(manifest, dict):
        return []
    gates = ["asset_packet", "shot_keyframe_packet", "video_delivery_packet"]
    review_gates = manifest.setdefault("review_gates", {})
    history = manifest.setdefault("review_history", [])
    timestamp = datetime.now(timezone.utc).isoformat()
    for gate_name in gates:
        previous = dict(review_gates.get(gate_name, {}))
        review_gates[gate_name] = invalidate_gate(review_gates.get(gate_name, {}), reason)
        history.append({"gate": gate_name, "invalidated_at": timestamp, "reason": reason, "previous": previous})
    manifest["current_stage"] = "asset_update_pending_review"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return gates


def image_suffix(content: bytes) -> str:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return ".webp"
    raise ValueError("only PNG, JPEG, and WebP images are supported")


def parse_multipart_upload(content_type: str, raw: bytes) -> tuple[str, str, bytes, dict[str, str]]:
    if "multipart/form-data" not in content_type.lower():
        raise ValueError("multipart/form-data is required")
    message = BytesParser(policy=policy.default).parsebytes(
        (f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n").encode("utf-8") + raw
    )
    fields: dict[str, str] = {}
    file_name = ""
    file_data = b""
    for part in message.walk():
        if part.is_multipart() or part.get_content_disposition() != "form-data":
            continue
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        if name == "file":
            file_name = part.get_filename() or "imported-image"
            file_data = payload
        elif name:
            fields[name] = payload.decode("utf-8", errors="replace").strip()
    if not fields.get("asset_key") or not file_data:
        raise ValueError("asset_key and image file are required")
    return fields["asset_key"], file_name, file_data, fields


def parse_multipart_file(content_type: str, raw: bytes, *, required_field: str, default_name: str) -> tuple[str, bytes, dict[str, str]]:
    """Parse one uploaded file plus small string fields without trusting its name."""
    if "multipart/form-data" not in content_type.lower():
        raise ValueError("multipart/form-data is required")
    message = BytesParser(policy=policy.default).parsebytes(
        (f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n").encode("utf-8") + raw
    )
    fields: dict[str, str] = {}
    file_name = ""
    file_data = b""
    for part in message.walk():
        if part.is_multipart() or part.get_content_disposition() != "form-data":
            continue
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        if name == "file":
            file_name = part.get_filename() or default_name
            file_data = payload
        elif name:
            fields[name] = payload.decode("utf-8", errors="replace").strip()
    if not fields.get(required_field) or not file_data:
        raise ValueError(f"{required_field} and file are required")
    return file_name, file_data, fields


def audio_suffix(file_name: str) -> str:
    suffix = Path(file_name).suffix.lower()
    if suffix not in {".mp3", ".wav", ".m4a"}:
        raise ValueError("仅支持 MP3、WAV 或 M4A 音频")
    return suffix


def video_suffix(file_name: str) -> str:
    """Keep the real container suffix instead of pretending every upload is MP4."""
    suffix = Path(file_name).suffix.lower()
    if suffix not in {".mp4", ".mov", ".webm"}:
        raise ValueError("仅支持 MP4、MOV 或 WebM 视频")
    return suffix


def probe_audio_file(path: Path) -> dict:
    """Verify a reference is real audio and collect only portable metadata."""
    try:
        completed = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "format=format_name,duration:stream=codec_type,codec_name,sample_rate,channels",
                "-of", "json", str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("未安装 ffprobe，无法验证导入音频") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("音频检测超时，请导入更短或更小的文件") from exc
    if completed.returncode != 0:
        raise ValueError("文件不是可读取的音频，或音频已损坏")
    try:
        probe = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError("无法读取音频元数据") from exc
    streams = probe.get("streams") if isinstance(probe, dict) else []
    audio_stream = next((item for item in streams if isinstance(item, dict) and item.get("codec_type") == "audio"), None)
    if not isinstance(audio_stream, dict):
        raise ValueError("文件中没有可用的音频轨道")
    format_data = probe.get("format") if isinstance(probe, dict) else {}
    try:
        duration_seconds = float((format_data or {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration_seconds = 0.0
    if duration_seconds <= 0:
        raise ValueError("无法读取音频时长")
    if duration_seconds > MAX_VOICE_REFERENCE_SECONDS:
        raise ValueError(f"音色参考最长支持 {int(MAX_VOICE_REFERENCE_SECONDS)} 秒，请先裁剪后导入")
    return {
        "format": str((format_data or {}).get("format_name") or "unknown"),
        "duration_seconds": round(duration_seconds, 3),
        "codec": str(audio_stream.get("codec_name") or "unknown"),
        "sample_rate": str(audio_stream.get("sample_rate") or ""),
        "channels": int(audio_stream.get("channels") or 0),
    }


def probe_video_file(path: Path) -> dict:
    """Reject renamed or broken uploads before they become a project video take."""
    try:
        completed = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "format=format_name,duration:stream=codec_type,codec_name,width,height",
                "-of", "json", str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("未安装 ffprobe，无法验证导入视频") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("视频检测超时，请导入更短或更小的文件") from exc
    if completed.returncode != 0:
        raise ValueError("文件不是可读取的视频，或视频已损坏")
    try:
        probe = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError("无法读取视频元数据") from exc
    streams = probe.get("streams") if isinstance(probe, dict) else []
    video_stream = next((item for item in streams if isinstance(item, dict) and item.get("codec_type") == "video"), None)
    if not isinstance(video_stream, dict):
        raise ValueError("文件中没有可用的视频轨道")
    format_data = probe.get("format") if isinstance(probe, dict) else {}
    try:
        duration_seconds = float((format_data or {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration_seconds = 0.0
    if duration_seconds <= 0:
        raise ValueError("无法读取视频时长")
    return {
        "format": str((format_data or {}).get("format_name") or "unknown"),
        "duration_seconds": round(duration_seconds, 3),
        "codec": str(video_stream.get("codec_name") or "unknown"),
        "width": int(video_stream.get("width") or 0),
        "height": int(video_stream.get("height") or 0),
    }


def parse_voice_reference_dimensions(value: object) -> list[str]:
    allowed = {"voice_timbre", "dialogue_rhythm"}
    raw = value if isinstance(value, list) else json.loads(str(value or "[]"))
    if not isinstance(raw, list):
        raise ValueError("reference_dimensions must be a list")
    dimensions = [str(item).strip() for item in raw if str(item).strip() in allowed]
    return list(dict.fromkeys(dimensions)) or ["voice_timbre"]


def write_generation_run(project_dir: Path, record: dict) -> None:
    ledger = project_dir / "05_runtime" / "generation_runs.jsonl"
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def mark_rework_candidate_imported(project_dir: Path, asset_key: str, candidate_path: str) -> dict | None:
    queue_path, queue, task = active_rework_task(project_dir, asset_key)
    if task is None:
        return None
    timestamp = datetime.now(timezone.utc).isoformat()
    task.update({
        "status": "candidate_imported",
        "candidate_path": candidate_path,
        "candidate_imported_at": timestamp,
        "next_action": "候选图已回到造梦舱，等待AI初审；通过后再由人工决定是否批准为当前版本。",
    })
    queue_path.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return task


def export_asset_media(project_name: str, asset_keys: object) -> dict:
    if not isinstance(asset_keys, list) or not asset_keys or len(asset_keys) > 30:
        raise ValueError("asset_keys must contain 1 to 30 selected assets")
    project_dir = resolve_work_project(project_name)
    library = read_json_if_exists(project_dir / "01_assets" / "asset_library_manifest.json", {})
    render_manifest = read_json_if_exists(project_dir / "01_assets" / "render_manifest.json", {})
    assets = flatten_assets(project_name, project_dir, library if isinstance(library, dict) else {}, render_manifest if isinstance(render_manifest, dict) else {})
    selected = [asset for asset in assets if asset["id"] in set(str(key) for key in asset_keys)]
    if len(selected) != len(set(str(key) for key in asset_keys)):
        raise ValueError("one or more selected assets are not registered")
    media = [asset for asset in selected if asset.get("media_exists") and not asset.get("is_text_asset")]
    if not media:
        raise ValueError("no generated image assets selected")
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    token = f"assets-{uuid.uuid4().hex}.zip"
    archive_path = EXPORTS_DIR / token
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for asset in media:
            source = (project_dir / asset["path"]).resolve()
            if not source.is_file() or not source.is_relative_to(project_dir):
                raise ValueError("asset media is missing")
            archive.write(source, arcname=asset["path"])
    return {"download_url": f"/exports/{token}", "asset_count": len(media)}


def prompt_reference_authority(asset: dict) -> tuple[str, str]:
    """Return the narrow final-prompt authority and definition mode for an asset."""
    asset_type = str(asset.get("type") or "").strip()
    path = str(asset.get("path") or "")
    if asset_type == "character":
        if str(asset.get("reference_profile") or "").strip().upper() == "FIELD_VERIFIED_FOUR_VIEW":
            return "角色身份、五官特征、发型、服装配色与身体比例", "field_verified_four_view"
        identity = " ".join(
            str(asset.get(key) or "")
            for key in ("asset_id", "name", "variant", "path")
        ).casefold()
        if "/states/" in path or "state" in identity or "状态" in identity:
            return "该人物当前妆造、服装、发型、干湿状态与可见状态细节", "define_subject"
        if "look" in identity or "装造" in identity:
            return "该人物当前服装、发型、体型轮廓与妆造状态，不替换身份脸", "define_subject"
        return "该人物身份、脸部、发型、体型与基础服装特征", "define_subject"
    if asset_type == "scene":
        return "该场景空间结构、入口出口、主要设施、固定光源位置与纵深关系", "define_subject"
    if asset_type == "prop":
        return "道具外形、材质、比例与当前状态", "define_subject"
    if asset_type == "composition":
        return "构图、人物站位、视线、接触关系与机位，不参考人物身份、服装或未点名场景", "reference_only"
    if asset_type == "palette":
        return "色彩关系、明暗对比与材质色彩倾向，不参考画面构图", "reference_only"
    return "已点名的稳定视觉属性", "reference_only"


def asset_physical_path(project_dir: Path, asset: dict) -> Path:
    """Resolve a local or inherited asset to the real registered file."""
    source_key = str(asset.get("source_project_key") or "").strip()
    source_dir = resolve_work_project(source_key) if source_key else project_dir
    return (source_dir / str(asset.get("path") or "")).resolve()


def asset_reference_path(project_dir: Path, asset: dict) -> str:
    """Return the path a project manifest can use for a local or sibling asset."""
    return Path(os.path.relpath(asset_physical_path(project_dir, asset), project_dir.resolve())).as_posix()


def resolve_video_reference_asset_keys(project_dir: Path, image_refs: object, assets: list[dict]) -> list[str]:
    """Map manifest image paths back to workbench asset keys without guessing."""
    if not isinstance(image_refs, list):
        return []
    by_path: dict[Path, str] = {}
    by_name: dict[str, list[str]] = {}
    for asset in assets:
        if asset.get("is_text_asset") or not asset.get("media_exists"):
            continue
        asset_id = str(asset.get("id") or "")
        if not asset_id:
            continue
        physical = asset_physical_path(project_dir, asset)
        by_path[physical] = asset_id
        by_name.setdefault(physical.name, []).append(asset_id)

    resolved: list[str] = []
    for raw_ref in image_refs:
        relative = str(raw_ref or "").strip()
        if not relative:
            continue
        physical = (project_dir / relative).resolve()
        asset_id = by_path.get(physical)
        if not asset_id:
            name_matches = by_name.get(physical.name, [])
            asset_id = name_matches[0] if len(name_matches) == 1 else ""
        if asset_id and asset_id not in resolved:
            resolved.append(asset_id)
    return resolved


def prompt_reference_entity_name(asset: dict) -> str:
    """Build a readable stable entity name without leaking candidate filenames."""
    name = str(asset.get("name") or asset.get("reference_name") or asset.get("asset_id") or "参考主体").strip()
    name = re.split(r"[｜|]", name, maxsplit=1)[0].strip()
    return name or "参考主体"


def compile_staged_reference_block(selected: list[dict]) -> tuple[str, list[dict], list[dict]]:
    uploaded: list[dict] = []
    bindings: list[dict] = []
    definitions: list[str] = []
    for index, asset in enumerate(selected, start=1):
        upload_ref = f"@图片{index}"
        authority, definition_mode = prompt_reference_authority(asset)
        display_name = str(asset.get("reference_name") or asset.get("name") or "")
        entity_name = prompt_reference_entity_name(asset)
        uploaded.append({
            "upload_ref": upload_ref,
            "kind": "image",
            "staged_for_upload": True,
            "asset_path": str(asset.get("path") or ""),
            "display_name": display_name,
        })
        bindings.append({
            "asset_id": asset.get("asset_id"),
            "asset_key": asset.get("id"),
            "upload_ref": upload_ref,
            "asset_path": str(asset.get("path") or ""),
            "display_name": display_name,
            "entity_name": entity_name,
            "authority": authority,
            "definition_mode": definition_mode,
        })
        if definition_mode == "field_verified_four_view":
            definitions.append(
                f"参考{upload_ref}（{display_name}）中的“{entity_name}”同一角色设计，"
                f"提取其{authority}，定义为“{entity_name}”；只提取单一角色设计，"
                "不生成四视图、拼贴或重复人物。"
            )
        elif definition_mode == "define_subject":
            definitions.append(f"{upload_ref}（{display_name}）定义“{entity_name}”，只锁定{authority}。")
        else:
            definitions.append(f"{upload_ref}（{display_name}）只参考{authority}。")
    definitions.append("除上述明确职责外，不继承参考图中的白底、板式、文字、Logo、无关人物或未点名场景。")
    return "\n".join(definitions), uploaded, bindings


def rewrite_seedance_reference_block(prompt: str, reference_block: str) -> str:
    marker = "[Seedance 2.0 视频生成指令]"
    if marker not in prompt:
        raise ValueError("selected video unit has no Seedance 2.0 instruction marker")
    pattern = re.compile(r"(?ms)^参考素材与主体定义\s*\n.*?(?=^镜头1：)")
    replacement = f"参考素材与主体定义\n{reference_block}\n\n"
    if pattern.search(prompt):
        return pattern.sub(replacement, prompt, count=1)
    shot_match = re.search(r"(?m)^镜头1：", prompt)
    if not shot_match:
        raise ValueError("selected video unit has no 镜头1 body")
    return prompt[:shot_match.start()] + replacement + prompt[shot_match.start():]


def stage_prompt_references(project_name: str, asset_keys: object, unit_id: object = None) -> dict:
    """Persist the workbench reference tray as an ordered Seedance attachment plan.

    Local selections are real project files, but they are not magically uploaded
    to Seedance.  ``staged_for_upload`` makes that distinction explicit while
    still allowing the final prompt to show the required @图片N slots.
    """
    if not isinstance(asset_keys, list) or not asset_keys or len(asset_keys) > 9:
        raise ValueError("asset_keys must contain 1 to 9 selected reference assets")
    project_dir = resolve_work_project(project_name)
    project_manifest = read_json_if_exists(project_dir / "05_runtime" / "project_manifest.json", {})
    library = read_json_if_exists(project_dir / "01_assets" / "asset_library_manifest.json", {})
    render_manifest = read_json_if_exists(project_dir / "01_assets" / "render_manifest.json", {})
    local_assets = flatten_assets(project_name, project_dir, library if isinstance(library, dict) else {}, render_manifest if isinstance(render_manifest, dict) else {})
    assets = inherited_series_assets(project_manifest if isinstance(project_manifest, dict) else {}) + local_assets
    by_key = {str(asset.get("id") or ""): asset for asset in assets}
    selected: list[dict] = []
    seen_selection: set[str] = set()
    for raw_key in asset_keys:
        key = str(raw_key or "")
        if not key or key in seen_selection or key not in by_key:
            raise ValueError("one or more selected references are not registered")
        asset = by_key[key]
        if not asset.get("media_exists") or asset.get("is_text_asset") or asset.get("type") == "voice":
            raise ValueError(f"selected reference is not a usable image asset: {asset.get('reference_name') or key}")
        selected.append(asset)
        seen_selection.add(key)

    # One platform slot per logical asset keeps the generated definitions
    # unambiguous.  The workbench can still show every version in the library;
    # the user chooses the one state to bind for this submission.
    logical_ids = [str(asset.get("asset_id") or "") for asset in selected]
    duplicates = sorted({asset_id for asset_id in logical_ids if logical_ids.count(asset_id) > 1})
    if duplicates:
        labels = [next((str(asset.get("name") or asset_id) for asset in selected if str(asset.get("asset_id") or "") == asset_id), asset_id) for asset_id in duplicates]
        raise ValueError("同一主体请只保留一个当前版本后再同步：" + "、".join(labels))

    reference_block, uploaded, bindings = compile_staged_reference_block(selected)

    video_manifest_path = project_dir / "04_videos" / "video_manifest.json"
    video_manifest = read_json_if_exists(video_manifest_path, {})
    video_items = video_manifest.get("items") if isinstance(video_manifest, dict) else None
    if isinstance(video_items, list) and video_items:
        requested_unit = bounded_text(unit_id, "unit_id", 64)
        if not requested_unit:
            if len(video_items) != 1:
                raise ValueError("请选择要写入参考的具体视频单元")
            requested_unit = str(video_items[0].get("unit_id") or "")
        item = next((candidate for candidate in video_items if isinstance(candidate, dict) and str(candidate.get("unit_id") or "") == requested_unit), None)
        if item is None:
            raise ValueError("selected video unit is not registered")
        prompt_relative, prompt_path = project_relative_file(project_dir, item.get("prompt_source") or item.get("prompt_path") or "")
        if not prompt_path or not prompt_path.is_file():
            raise ValueError("selected video unit prompt file is missing")

        previous_prompt = prompt_path.read_text(encoding="utf-8")
        compiled_prompt = rewrite_seedance_reference_block(previous_prompt, reference_block)
        timestamp = datetime.now(timezone.utc).isoformat()
        stamp = re.sub(r"[^0-9]", "", timestamp)[:14]
        archive_dir = project_dir / "05_runtime" / "prompt_versions" / requested_unit
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_path = archive_dir / f"{prompt_path.stem}__before_reference_binding_{stamp}_{uuid.uuid4().hex[:6]}{prompt_path.suffix}"
        archive_path.write_text(previous_prompt, encoding="utf-8")

        for uploaded_item, asset in zip(uploaded, selected):
            uploaded_item["asset_path"] = asset_reference_path(project_dir, asset)
        for binding, asset in zip(bindings, selected):
            binding["asset_path"] = asset_reference_path(project_dir, asset)
        item["image_refs"] = [item["asset_path"] for item in uploaded]
        item["reference_asset_keys"] = [str(asset.get("id") or "") for asset in selected]
        item["reference_bindings"] = bindings
        item["reference_upload_status"] = "staged_in_workbench"
        item["reference_upload_instruction"] = "复制前按@图片编号顺序，把本次生成参考盘中的同名图片拖入Seedance。"
        item["formal_prompt_status"] = "compiled_with_staged_references"
        item["prompt_sha256"] = hashlib.sha256(compiled_prompt.encode("utf-8")).hexdigest()
        item["prompt_version_archive"] = archive_path.relative_to(project_dir).as_posix()
        item["prompt_updated_at"] = timestamp
        try:
            prompt_path.write_text(compiled_prompt, encoding="utf-8")
            video_manifest_path.write_text(json.dumps(video_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError:
            prompt_path.write_text(previous_prompt, encoding="utf-8")
            raise
        return {
            "unit_id": requested_unit,
            "prompt_path": prompt_relative,
            "prompt_version_archive": item["prompt_version_archive"],
            "reference_count": len(selected),
            "references": [
                {"upload_ref": uploaded_item["upload_ref"], "reference_name": uploaded_item["display_name"]}
                for uploaded_item in uploaded
            ],
            "upload_instruction": item["reference_upload_instruction"],
        }

    # Legacy single-shot packages still use the project-level compiler.
    prompt_spec_path = project_dir / "05_runtime" / "prompt_spec.json"
    prompt_spec = read_json_if_exists(prompt_spec_path, {})
    if not isinstance(prompt_spec, dict):
        raise ValueError("prompt_spec.json is invalid")
    prompt_spec["reference_refs"] = [item["upload_ref"] for item in uploaded]
    prompt_spec["uploaded_references"] = uploaded
    prompt_spec["reference_bindings"] = bindings
    prompt_spec["reference_upload_status"] = "staged_in_workbench"
    prompt_spec["reference_upload_instruction"] = "复制前按@图片编号顺序，把本次生成参考盘中的同名图片拖入Seedance。"
    prompt_spec["formal_prompt_status"] = "stale_reference_plan_updated"
    prompt_spec_path.write_text(json.dumps(prompt_spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    completed = subprocess.run(
        [sys.executable, str(PROMPT_COMPILER_PATH), str(project_dir), "--shot-id", "shot_001"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout or "提示词重新编译失败").strip())
    return {
        "reference_count": len(selected),
        "references": [
            {"upload_ref": item["upload_ref"], "reference_name": item["display_name"]}
            for item in uploaded
        ],
        "upload_instruction": prompt_spec["reference_upload_instruction"],
    }


def import_asset_media(project_name: str, asset_key: object, original_filename: str, content: bytes, *, external_ai_reviewed: bool = False) -> dict:
    suffix = image_suffix(content)
    project_dir, library, relative, asset, render_manifest, target = find_registered_asset(project_name, asset_key)
    old_relative = relative
    new_relative = str(Path(relative).with_suffix(suffix))
    timestamp = datetime.now(timezone.utc).isoformat()
    archived_previous = ""
    previous_path = (project_dir / old_relative).resolve()
    if previous_path.is_file() and previous_path.is_relative_to(project_dir):
        archive_dir = project_dir / "01_assets" / "archive" / str(asset.get("asset_id") or "asset")
        archive_dir.mkdir(parents=True, exist_ok=True)
        stamp = re.sub(r"[^0-9]", "", timestamp)[:14]
        archive_path = archive_dir / f"{previous_path.stem}__replaced_{stamp}_{uuid.uuid4().hex[:6]}{previous_path.suffix.lower()}"
        shutil.copy2(previous_path, archive_path)
        archived_previous = archive_path.relative_to(project_dir).as_posix()
    if new_relative != old_relative:
        update_asset_output_path(asset, old_relative, new_relative)
        render_item = find_render_manifest_item(render_manifest, str(asset.get("asset_id")), old_relative)
        if render_item:
            render_item["output_path"] = new_relative
        reference_index = project_dir / "01_assets" / "reference-index.md"
        if reference_index.exists():
            reference_index.write_text(reference_index.read_text(encoding="utf-8").replace(old_relative, new_relative), encoding="utf-8")
        relative = new_relative
    destination = (project_dir / relative).resolve()
    if not destination.is_relative_to(project_dir) or destination.parts[len(project_dir.parts)] != "01_assets":
        raise ValueError("asset import destination is invalid")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if old_relative != relative and previous_path.exists():
        previous_path.unlink()
    temporary = destination.with_name(destination.name + ".uploading")
    temporary.write_bytes(content)
    temporary.replace(destination)
    render_item = find_render_manifest_item(render_manifest, str(asset.get("asset_id")), relative)
    if render_item is None:
        raise ValueError("render manifest entry is missing")
    previous_review = normalized_asset_review(render_item)
    if archived_previous:
        append_asset_review_history(render_item, {
            "event": "candidate_replaced",
            "recorded_at": timestamp,
            "candidate_path": old_relative,
            "archived_path": archived_previous,
            "review": previous_review,
            "status": str(render_item.get("status") or ""),
            "note": str(render_item.get("review_note") or ""),
        })
    review = {
        "ai": {
            "status": "approved" if external_ai_reviewed else "pending",
            "note": "外部AI审核通过后导入" if external_ai_reviewed else "已进入造梦舱，等待AI审核",
            "reviewed_at": timestamp if external_ai_reviewed else "",
        },
        "human": {"status": "pending", "note": "等待人工审核", "reviewed_at": ""},
    }
    render_item.update({
        "status": "needs_review",
        "hidden_from_library": False,
        "generation_run_id": f"asset-import-{asset.get('asset_id')}-{uuid.uuid4().hex[:8]}",
        "reviewed_by": "",
        "reviewed_at": "",
        "review_note": f"从工作台导入：{Path(original_filename).name}",
        "review": review,
    })
    update_asset_output_status(
        asset,
        relative,
        "needs_review",
        "外部AI已审核通过，等待人工审核" if external_ai_reviewed else "已进入造梦舱，等待AI审核",
    )
    (project_dir / "01_assets" / "asset_library_manifest.json").write_text(json.dumps(library, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project_dir / "01_assets" / "render_manifest.json").write_text(json.dumps(render_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_generation_run(project_dir, {
        "run_id": render_item["generation_run_id"], "project_id": workbench_project_identity(project_dir)["project_id"], "clip_id": f"asset:{asset.get('asset_id')}",
        "attempt_index": 1, "created_at": timestamp, "surface": "manual_workbench_import", "prompt_version": "external-import",
        "input_mode": "user_supplied", "reference_tags": [], "previous_run_id": None, "take_id": None, "variation_id": None,
        "selection_criterion": "", "change_kind": "external_asset_import", "changed_variable": "source_image",
        "failure_signature": "", "attempt_budget": 3, "good_enough_criteria": "人工审核通过" if external_ai_reviewed else "等待造梦舱AI审核",
        "review_route": "external_ai_passed_human_pending" if external_ai_reviewed else "workbench_ai_review_pending", "evidence": f"Imported from workbench: {Path(original_filename).name}" + ("; external AI review passed" if external_ai_reviewed else "") + (f"; archived previous version: {archived_previous}" if archived_previous else ""),
        "is_synthetic_fixture": False, "output_path": relative,
    })
    rework_task = mark_rework_candidate_imported(project_dir, str(target["id"]), relative)
    invalidated = invalidate_review_for_asset_update(project_dir, f"工作台导入了 {relative}，需要重新审核")
    return {
        "relative_path": relative,
        "archived_previous": archived_previous,
        "invalidated_gates": invalidated,
        "asset_id": target["id"],
        "rework_task": rework_task,
    }


def remove_asset_media(project_name: str, asset_key: object) -> dict:
    project_dir, library, relative, asset, render_manifest, target = find_registered_asset(project_name, asset_key)
    if target.get("is_text_asset"):
        raise ValueError("text assets cannot be removed here")
    source = (project_dir / relative).resolve()
    if not source.is_relative_to(project_dir) or not source.is_file():
        raise ValueError("asset media is already missing")
    timestamp = datetime.now(timezone.utc).isoformat()
    archive_dir = project_dir / "01_assets" / "archive" / str(asset.get("asset_id") or "asset")
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = re.sub(r"[^0-9]", "", timestamp)[:14]
    archived = archive_dir / f"{source.stem}__removed_{stamp}_{uuid.uuid4().hex[:6]}{source.suffix.lower()}"
    shutil.move(str(source), archived)
    render_item = find_render_manifest_item(render_manifest, str(asset.get("asset_id")), relative)
    if render_item is None:
        raise ValueError("render manifest entry is missing")
    render_item.update({
        "status": "planned",
        "hidden_from_library": True,
        "reviewed_by": "",
        "reviewed_at": "",
        "review_note": "当前图片已从造梦舱移除，可重新生成或导入。",
        "review": {
            "ai": {"status": "pending", "note": "等待下一张图片进入审核", "reviewed_at": ""},
            "human": {"status": "pending", "note": "等待下一张图片进入审核", "reviewed_at": ""},
        },
    })
    update_asset_output_status(asset, relative, "planned", "当前图片已移除，可重新生成或导入")
    (project_dir / "01_assets" / "asset_library_manifest.json").write_text(json.dumps(library, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project_dir / "01_assets" / "render_manifest.json").write_text(json.dumps(render_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_generation_run(project_dir, {
        "run_id": f"asset-remove-{asset.get('asset_id')}-{uuid.uuid4().hex[:8]}", "project_id": workbench_project_identity(project_dir)["project_id"],
        "clip_id": f"asset:{asset.get('asset_id')}", "attempt_index": 1, "created_at": timestamp,
        "surface": "workbench_remove", "prompt_version": "not_applicable", "input_mode": "removed",
        "reference_tags": [], "previous_run_id": None, "take_id": None, "variation_id": None,
        "selection_criterion": "", "change_kind": "asset_media_removed", "changed_variable": "source_image",
        "failure_signature": "", "attempt_budget": 0, "good_enough_criteria": "", "result_status": "removed",
        "review_route": "awaiting_next_candidate", "evidence": f"Archived to {archived.relative_to(project_dir).as_posix()}",
        "is_synthetic_fixture": False, "output_path": relative,
    })
    invalidated = invalidate_review_for_asset_update(project_dir, f"工作台移除了 {relative}，需要重新审核")
    return {"asset_id": target["id"], "archived_previous": archived.relative_to(project_dir).as_posix(), "invalidated_gates": invalidated}


def promote_rework_candidate(
    project_name: str,
    asset_key: object,
    task: dict,
    *,
    human_override: bool = False,
    human_note: str = "",
) -> dict:
    project_dir, library, relative, asset, render_manifest, target = find_registered_asset(project_name, asset_key)
    candidate_relative = str(task.get("candidate_path") or "")
    candidate_path = (project_dir / candidate_relative).resolve()
    if not candidate_relative or not candidate_path.is_file() or not candidate_path.is_relative_to(project_dir):
        raise ValueError("待批准候选图不存在")
    destination = (project_dir / relative).resolve()
    timestamp = datetime.now(timezone.utc).isoformat()
    archived_previous = ""
    if destination.is_file():
        archive_dir = project_dir / "01_assets" / "archive" / str(asset.get("asset_id") or "asset")
        archive_dir.mkdir(parents=True, exist_ok=True)
        stamp = re.sub(r"[^0-9]", "", timestamp)[:14]
        archive_path = archive_dir / f"{destination.stem}__replaced_{stamp}_{uuid.uuid4().hex[:6]}{destination.suffix.lower()}"
        shutil.copy2(destination, archive_path)
        archived_previous = archive_path.relative_to(project_dir).as_posix()
    temporary = destination.with_name(destination.name + ".promoting")
    shutil.copy2(candidate_path, temporary)
    temporary.replace(destination)
    render_item = find_render_manifest_item(render_manifest, str(asset.get("asset_id")), relative)
    if render_item is None:
        raise ValueError("render manifest entry is missing")
    previous_review = normalized_asset_review(render_item)
    candidate_review = dict(task.get("candidate_ai_review") or {})
    approval_note = human_note or (
        "AI初审通过，人工批准候选版本"
        if not human_override
        else "AI审核服务未返回结论；项目负责人查看候选后确认采用。"
    )
    ai_note = (
        str(candidate_review.get("summary") or "AI初审通过")
        if not human_override
        else "AI审核服务超时，未产生通过或退回结论；此版本仅由项目负责人最终批准。"
    )
    append_asset_review_history(render_item, {
        "event": "candidate_promoted",
        "recorded_at": timestamp,
        "candidate_path": candidate_relative,
        "archived_previous": archived_previous,
        "previous_review": previous_review,
        "approval_mode": "human_override_after_ai_review_failure" if human_override else "ai_then_human_approval",
        "human_note": approval_note,
    })
    render_item.update({
        "status": "approved",
        "hidden_from_library": False,
        "generation_run_id": f"{task.get('task_id')}-promoted",
        "reviewed_by": "项目负责人",
        "reviewed_at": timestamp,
        "review_note": approval_note,
        "review": {
            "ai": {
                "status": "unavailable" if human_override else "approved",
                "note": ai_note,
                "reviewed_at": str(task.get("ai_reviewed_at") or ""),
                "passed_checks": [] if human_override else list(candidate_review.get("passed_checks") or []),
                "blocking_issues": [],
                "rework_direction": "",
                "rework_prompt": "",
            },
            "human": {"status": "approved", "note": approval_note, "reviewed_at": timestamp},
        },
    })
    update_asset_output_status(asset, relative, "approved", approval_note)
    (project_dir / "01_assets" / "asset_library_manifest.json").write_text(json.dumps(library, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project_dir / "01_assets" / "render_manifest.json").write_text(json.dumps(render_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    update_rework_task(
        project_dir, str(task["task_id"]), status="human_override_approved" if human_override else "approved", approved_at=timestamp,
        promoted_to=relative, archived_previous=archived_previous,
        human_approval_note=approval_note,
        next_action="候选图已由人工最终批准并提升为当前正式版本；下游审核已标记为需要复核。" if human_override else "候选图已人工批准并提升为当前正式版本。",
    )
    write_generation_run(project_dir, {
        "run_id": f"{task.get('task_id')}-promoted", "project_id": workbench_project_identity(project_dir)["project_id"],
        "clip_id": f"asset:{asset.get('asset_id')}", "attempt_index": int(task.get("attempt_index") or 1),
        "created_at": timestamp, "surface": "zaomengcang_human_approval", "prompt_version": "automatic-rework-v1",
        "input_mode": "candidate_promotion", "reference_tags": [], "previous_run_id": None,
        "take_id": None, "variation_id": None,
        "selection_criterion": "项目负责人最终批准（AI审核服务失败）" if human_override else "AI初审通过且人工批准",
        "change_kind": "candidate_promoted", "changed_variable": "current_asset_version", "failure_signature": "",
        "attempt_budget": int(task.get("attempt_budget") or DEFAULT_REWORK_ATTEMPT_BUDGET),
        "good_enough_criteria": "人工最终确认候选可用" if human_override else "AI与人工均通过",
        "result_status": "approved", "review_route": "human_final_override" if human_override else "completed",
        "evidence": f"Promoted {candidate_relative} to {relative}; {approval_note}", "is_synthetic_fixture": False, "output_path": relative,
    })
    invalidated = invalidate_review_for_asset_update(project_dir, f"候选图已批准并替换 {relative}，下游需要重新确认")
    return {
        "asset_id": target["id"], "decision": "approved", "promoted": candidate_relative,
        "archived_previous": archived_previous, "human_override": human_override,
        "invalidated_gates": invalidated,
    }


def reveal_asset_media(project_name: str, asset_key: object, candidate_path: object = "") -> dict:
    project_dir, _library, relative, _asset, _render_manifest, target = find_registered_asset(project_name, asset_key)
    requested = str(candidate_path or "").strip() or relative
    path = (project_dir / requested).resolve()
    if not path.is_relative_to(project_dir) or not path.is_file():
        raise ValueError("要显示的文件不存在")
    allowed = requested == relative or requested.startswith("01_assets/candidates/") or requested.startswith("01_assets/archive/")
    if not allowed:
        raise ValueError("只能显示已登记资产或候选文件")
    result = subprocess.run(["open", "-R", str(path)], capture_output=True, text=True, timeout=10, check=False)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or "无法在访达中显示文件")[-1000:])
    return {"asset_id": target["id"], "relative_path": requested}


VIDEO_MEDIA_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm", ".avi"}


def invalidate_review_for_video_import(project_dir: Path, relative_path: str) -> list[str]:
    """A real clip enters review; importing it must never silently approve delivery."""
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    manifest = read_json_if_exists(manifest_path, {})
    if not isinstance(manifest, dict):
        return []
    timestamp = datetime.now(timezone.utc).isoformat()
    reason = f"工作台导入了真实视频 {relative_path}，等待视频审核"
    review_gates = manifest.setdefault("review_gates", {})
    history = manifest.setdefault("review_history", [])
    previous = dict(review_gates.get("video_delivery_packet", {}))
    review_gates["video_delivery_packet"] = {
        "validation_pass": "pending",
        "semantic_ai_review": "pending",
        "ai_review": "pending",
        "human_review": "pending",
        "stale_reason": reason,
    }
    history.append({
        "gate": "video_delivery_packet",
        "invalidated_at": timestamp,
        "reason": reason,
        "previous": previous,
    })
    manifest["current_stage"] = "video_imported_pending_review"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ["video_delivery_packet"]


def import_video_media(project_name: str, unit_id: object, original_filename: str, content: bytes) -> dict:
    """Register a user-supplied rendered take against its planned video unit.

    This is deliberately an import, not approval.  A replacement is preserved
    under ``04_videos/archive`` so a take can be compared or restored later.
    """
    requested_unit_id = bounded_text(unit_id, "unit_id", 64)
    if not SAFE_ID_RE.fullmatch(requested_unit_id):
        raise ValueError("unit_id contains unsupported characters")
    suffix = video_suffix(original_filename)
    project_dir = resolve_work_project(project_name)
    manifest_path = project_dir / "04_videos" / "video_manifest.json"
    video_manifest = read_json_if_exists(manifest_path, {})
    items = video_manifest.get("items") if isinstance(video_manifest, dict) else None
    if not isinstance(items, list):
        raise ValueError("video manifest is invalid")
    item = next((candidate for candidate in items if isinstance(candidate, dict) and str(candidate.get("unit_id") or "") == requested_unit_id), None)
    if item is None:
        raise ValueError("视频任务不存在，不能导入到未登记的输出位")

    old_relative = str(item.get("output_path") or "").strip()
    if not old_relative:
        raise ValueError("视频任务没有输出位置")
    old_path = (project_dir / old_relative).resolve()
    videos_dir = (project_dir / "04_videos").resolve()
    if not old_path.is_relative_to(videos_dir):
        raise ValueError("视频导入目标无效")
    new_relative = Path(old_relative).with_suffix(suffix).as_posix()
    destination = (project_dir / new_relative).resolve()
    if not destination.is_relative_to(videos_dir):
        raise ValueError("视频导入目标无效")
    destination.parent.mkdir(parents=True, exist_ok=True)

    temporary = destination.with_name(f"{destination.stem}.uploading{destination.suffix}")
    try:
        temporary.write_bytes(content)
        metadata = probe_video_file(temporary)

        timestamp = datetime.now(timezone.utc).isoformat()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        archive_dir = videos_dir / "archive" / requested_unit_id
        archived_previous: list[str] = []
        for previous_path in {old_path, destination}:
            if previous_path == temporary or not previous_path.is_file() or not previous_path.is_relative_to(videos_dir):
                continue
            archive_dir.mkdir(parents=True, exist_ok=True)
            archive_path = archive_dir / f"{previous_path.stem}__replaced_{stamp}_{uuid.uuid4().hex[:6]}{previous_path.suffix.lower()}"
            shutil.move(str(previous_path), archive_path)
            archived_previous.append(archive_path.relative_to(project_dir).as_posix())
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()

    run_id = f"video-import-{requested_unit_id}-{uuid.uuid4().hex[:8]}"
    item.update({
        "output_path": new_relative,
        "status": "needs_review",
        "submit_id": run_id,
        "reason_if_blocked": "",
        "generation_run_id": run_id,
        "accepted_take_id": None,
        "review_route": "workbench_video_review_pending",
        "import_metadata": {
            **metadata,
            "original_filename": Path(original_filename).name,
            "imported_at": timestamp,
            "source_type": "user_supplied_video",
        },
    })
    manifest_path.write_text(json.dumps(video_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_generation_run(project_dir, {
        "run_id": run_id,
        "project_id": workbench_project_identity(project_dir)["project_id"],
        "clip_id": f"video:{requested_unit_id}",
        "attempt_index": 1,
        "created_at": timestamp,
        "surface": "manual_workbench_video_import",
        "prompt_version": str(item.get("prompt_sha256") or "external-import"),
        "input_mode": "user_supplied",
        "reference_tags": [],
        "previous_run_id": None,
        "take_id": None,
        "variation_id": None,
        "selection_criterion": "等待视频审核",
        "change_kind": "external_video_import",
        "changed_variable": "source_video",
        "failure_signature": "",
        "attempt_budget": 0,
        "good_enough_criteria": "通过 AI 审核与人工审核",
        "result_status": "generated",
        "review_route": "workbench_video_review_pending",
        "evidence": f"Imported from workbench: {Path(original_filename).name}",
        "is_synthetic_fixture": False,
        "output_path": new_relative,
    })
    invalidated = invalidate_review_for_video_import(project_dir, new_relative)
    return {
        "unit_id": requested_unit_id,
        "relative_path": new_relative,
        "metadata": metadata,
        "archived_previous": archived_previous,
        "invalidated_gates": invalidated,
    }


def flatten_media_library(project_name: str, project_dir: Path, video_manifest: dict) -> list[dict]:
    """Expose real generated video files separately from production assets.

    `01_assets` remains the reusable production asset library.  `04_videos`
    is the material library: planned entries are visible as placeholders and
    only real files receive a playable URL.
    """
    videos_dir = project_dir / "04_videos"
    indexed_paths: set[str] = set()
    entries: list[dict] = []
    items = video_manifest.get("items", []) if isinstance(video_manifest, dict) else []
    for index, item in enumerate(items if isinstance(items, list) else [], start=1):
        if not isinstance(item, dict):
            continue
        relative = str(item.get("output_path") or "").strip()
        if not relative:
            continue
        file_path = (project_dir / relative).resolve()
        if not file_path.is_relative_to(videos_dir.resolve()):
            continue
        indexed_paths.add(relative)
        exists = file_path.is_file()
        entries.append({
            "id": f"video:{str(item.get('unit_id') or index)}",
            "unit_id": str(item.get("unit_id") or ""),
            "name": str(item.get("unit_id") or f"视频 {index}"),
            "variant": str(item.get("episode_name") or "生成视频"),
            "path": relative,
            "media_url": media_url(project_name, relative) if exists else "",
            "media_exists": exists,
            "status": str(item.get("status") or ("generated" if exists else "planned")),
            "duration_seconds": item.get("duration_seconds"),
            "target_model": str(item.get("target_model") or ""),
            "generation_run_id": item.get("generation_run_id"),
            "registered": True,
        })
    if videos_dir.exists():
        for path in sorted(videos_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in VIDEO_MEDIA_EXTENSIONS:
                continue
            relative = path.relative_to(project_dir).as_posix()
            if relative in indexed_paths:
                continue
            entries.append({
                "id": f"video:file:{path.stem}", "name": path.stem, "variant": "未登记生成素材",
                "unit_id": "",
                "path": relative, "media_url": media_url(project_name, relative), "media_exists": True,
                "status": "unregistered", "duration_seconds": None, "target_model": "",
                "generation_run_id": None, "registered": False,
            })
    return entries


def reveal_project_media(project_name: str, relative_path: object = "") -> dict:
    project_dir = resolve_work_project(project_name)
    videos_dir = (project_dir / "04_videos").resolve()
    requested = str(relative_path or "").strip()
    path = (project_dir / requested).resolve() if requested else videos_dir
    if not path.is_relative_to(videos_dir):
        raise ValueError("只能显示 04_videos 中的生成素材")
    target = path if path.is_file() else videos_dir
    if not target.exists():
        raise ValueError("素材目录不存在")
    command = ["open", "-R", str(target)] if target.is_file() else ["open", str(target)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=10, check=False)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or "无法在访达中显示素材")[-1000:])
    return {"relative_path": requested or "04_videos", "exists": path.is_file()}


def review_asset_media(project_name: str, asset_key: object, decision: object, note: object) -> dict:
    if decision not in {"approved", "rejected"}:
        raise ValueError("decision must be approved or rejected")
    note_text = bounded_text(note, "note", 1500)
    if decision == "rejected" and not note_text:
        raise ValueError("rejection reason is required")
    project_dir, library, relative, asset, render_manifest, target = find_registered_asset(project_name, asset_key)
    _queue_path, _queue, active_task = active_rework_task(project_dir, str(target["id"]))
    active_status = str((active_task or {}).get("status") or "")
    if active_task and active_status in {"awaiting_human_approval", "ai_review_failed", "needs_human_intervention"}:
        if decision == "approved":
            return promote_rework_candidate(
                project_name,
                asset_key,
                active_task,
                human_override=active_status == "ai_review_failed",
                human_note=note_text,
            )
        candidate_review = dict(active_task.get("candidate_ai_review") or {})
        existing_direction = str(candidate_review.get("rework_direction") or active_task.get("rework_direction") or "")
        update_rework_task(
            project_dir, str(active_task["task_id"]), status="awaiting_rework",
            human_rejection_reason=note_text,
            rework_direction=(existing_direction + "\n人工补充要求：" + note_text).strip(),
            revised_prompt="",
            attempt_index=0,
            repeated_failure_count=0,
            last_review_signature="",
            requires_human_attention=False,
            human_review_cycle=int(active_task.get("human_review_cycle") or 0) + 1,
            next_action="人工已审核并补充修改意见，正在开启新的三次候选循环。",
        )
        task = schedule_rework_generation_if_authorized(project_name, str(active_task["task_id"]), force=True)
        return {"asset_id": target["id"], "decision": "rejected", "rework": task, "invalidated_gates": []}
    render_item = find_render_manifest_item(render_manifest, str(asset.get("asset_id")), relative)
    if render_item is None:
        raise ValueError("render manifest entry is missing")
    timestamp = datetime.now(timezone.utc).isoformat()
    review = normalized_asset_review(render_item)
    review["human"] = {"status": decision, "note": note_text, "reviewed_at": timestamp}
    render_item["review"] = review
    append_asset_review_history(render_item, {
        "event": "human_review",
        "recorded_at": timestamp,
        "decision": decision,
        "note": note_text or "人工审核通过",
    })
    render_item["reviewed_by"] = "项目负责人"
    render_item["reviewed_at"] = timestamp
    render_item["review_note"] = note_text or "人工审核通过"
    result_status = "approved" if decision == "approved" else "needs_regeneration"
    render_item["status"] = result_status
    update_asset_output_status(asset, relative, result_status, "人工审核通过" if decision == "approved" else f"人工退回：{note_text}")
    rework: dict | None = None
    human_override: dict | None = None
    if decision == "approved" and active_task:
        human_override = update_rework_task(
            project_dir,
            str(active_task["task_id"]),
            status="human_override_approved",
            human_approved_at=timestamp,
            human_approval_note=note_text or "人工审核通过，作为最终裁决",
            next_action="人工已批准当前正式版本；保留AI意见与候选历史，不再自动返工。",
        )
    if decision == "rejected":
        prompt_text, _prompt_source = asset_prompt_data(project_dir, asset, relative)
        references = asset_generation_references(project_name, project_dir, target)
        rework = upsert_asset_rework_task(
            project_dir,
            asset_key=str(target["id"]),
            asset_id=str(asset.get("asset_id") or "asset"),
            source_path=relative,
            trigger="human",
            reason=note_text,
            visual_target_contract=build_visual_target_contract(
                target, prompt_text, references, generation_origin="human_requested_rework"
            ),
        )
    (project_dir / "01_assets" / "asset_library_manifest.json").write_text(json.dumps(library, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project_dir / "01_assets" / "render_manifest.json").write_text(json.dumps(render_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    invalidated = invalidate_review_for_asset_update(project_dir, f"人工审核更新了 {relative}，需要重新审核")
    if rework:
        schedule_rework_generation_if_authorized(project_name, str(rework["task_id"]))
    return {"asset_id": target["id"], "decision": decision, "rework": rework, "human_override": human_override, "invalidated_gates": invalidated}


def review_voice_asset(project_name: str, voice_id: object, decision: object, note: object) -> dict:
    """Record the human decision for a Voice Bible asset.

    This deliberately does not reuse image review or image rework machinery:
    a voice direction is approved as metadata and any real reference audio is
    handled by the audio workflow, not the image candidate queue.
    """
    if decision not in {"approved", "rejected"}:
        raise ValueError("decision must be approved or rejected")
    note_text = bounded_text(note, "note", 1500)
    if decision == "rejected" and not note_text:
        raise ValueError("rejection reason is required")
    requested_id = bounded_text(voice_id, "voice_id", 160)
    project_dir = resolve_work_project(project_name)
    path = project_dir / "03_audio" / "voice_bible.json"
    voice_bible = read_json_if_exists(path, {})
    voices = voice_bible.get("voices") if isinstance(voice_bible, dict) else None
    if not isinstance(voices, list):
        raise ValueError("voice bible is invalid")
    voice = next((item for item in voices if isinstance(item, dict) and str(item.get("voice_id") or "") == requested_id), None)
    if voice is None:
        raise ValueError("voice asset not found")
    timestamp = datetime.now(timezone.utc).isoformat()
    approval = voice.setdefault("approval", {})
    if not isinstance(approval, dict):
        approval = {}
        voice["approval"] = approval
    approval["human_review"] = decision
    voice["human_reviewed_at"] = timestamp
    voice["human_review_note"] = note_text or "人工确认音色方向"
    voice["status"] = "approved" if decision == "approved" else "needs_revision"
    history = voice.setdefault("review_history", [])
    if not isinstance(history, list):
        history = []
        voice["review_history"] = history
    history.append({
        "event": "human_voice_review",
        "recorded_at": timestamp,
        "decision": decision,
        "note": note_text or "人工确认音色方向",
    })
    del history[:-20]
    path.write_text(json.dumps(voice_bible, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "voice_id": requested_id,
        "decision": decision,
        "status": voice["status"],
        "invalidated_gates": [],
    }


def import_voice_reference_audio(
    project_name: str,
    voice_id: object,
    original_filename: str,
    content: bytes,
    reference_dimensions: object,
) -> dict:
    """Register a user-supplied audio reference without claiming it is generated audio.

    The original file becomes a project-local reference asset.  It is not an
    ``@音频N`` handle: that only exists after the user uploads it to a target
    platform.  Replacing a reference intentionally resets human approval.
    """
    requested_id = bounded_text(voice_id, "voice_id", 64)
    if not SAFE_ID_RE.fullmatch(requested_id):
        raise ValueError("voice_id contains unsupported characters")
    suffix = audio_suffix(original_filename)
    dimensions = parse_voice_reference_dimensions(reference_dimensions)
    project_dir = resolve_work_project(project_name)
    voice_path = project_dir / "03_audio" / "voice_bible.json"
    manifest_path = project_dir / "03_audio" / "audio_manifest.json"
    voice_bible = read_json_if_exists(voice_path, {})
    audio_manifest = read_json_if_exists(manifest_path, {})
    voices = voice_bible.get("voices") if isinstance(voice_bible, dict) else None
    if not isinstance(voices, list):
        raise ValueError("voice bible is invalid")
    if not isinstance(audio_manifest, dict):
        raise ValueError("audio manifest is invalid")
    items = audio_manifest.setdefault("items", [])
    if not isinstance(items, list):
        raise ValueError("audio manifest items are invalid")
    voice = next((item for item in voices if isinstance(item, dict) and str(item.get("voice_id") or "") == requested_id), None)
    if voice is None:
        raise ValueError("voice asset not found")

    references_dir = project_dir / "03_audio" / "references" / requested_id
    references_dir.mkdir(parents=True, exist_ok=True)
    destination = (references_dir / f"reference{suffix}").resolve()
    if not destination.is_relative_to(project_dir):
        raise ValueError("voice reference destination is invalid")
    temporary = destination.with_name(f"{destination.stem}.uploading{destination.suffix}")
    try:
        temporary.write_bytes(content)
        metadata = probe_audio_file(temporary)
        archived_previous = ""
        old_relative = str(voice.get("reference_audio") or "").strip()
        if old_relative:
            old_path = (project_dir / old_relative).resolve()
            if old_path.is_relative_to(project_dir) and old_path.is_file():
                archive_dir = project_dir / "03_audio" / "archive" / requested_id
                archive_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
                archive_path = archive_dir / f"{old_path.stem}__replaced_{stamp}_{uuid.uuid4().hex[:6]}{old_path.suffix.lower()}"
                shutil.move(str(old_path), archive_path)
                archived_previous = archive_path.relative_to(project_dir).as_posix()
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()

    timestamp = datetime.now(timezone.utc).isoformat()
    relative_path = destination.relative_to(project_dir).as_posix()
    approval = voice.setdefault("approval", {})
    if not isinstance(approval, dict):
        approval = {}
        voice["approval"] = approval
    approval["ai_review"] = "pending"
    approval["human_review"] = "pending"
    voice.update({
        "source_type": "user_reference_audio",
        "reference_audio": relative_path,
        "reference_dimensions": dimensions,
        "reference_audio_metadata": {
            **metadata,
            "original_filename": Path(original_filename).name,
            "imported_at": timestamp,
        },
        "status": "needs_review",
        "human_reviewed_at": "",
        "human_review_note": "参考音频已更新，等待人工确认音色方向。",
        "review_note": "已导入用户提供的真实参考音频；等待人工试听与确认，不将其伪装成已上传的 @音频N。",
    })
    history = voice.setdefault("review_history", [])
    if not isinstance(history, list):
        history = []
        voice["review_history"] = history
    history.append({
        "event": "voice_reference_imported",
        "recorded_at": timestamp,
        "original_filename": Path(original_filename).name,
        "reference_audio": relative_path,
        "reference_dimensions": dimensions,
        "archived_previous": archived_previous,
    })
    del history[:-20]

    linked_shots = sorted({
        str(shot)
        for item in items
        if isinstance(item, dict) and str(item.get("voice_id") or item.get("voice_lock") or "") == requested_id
        for shot in (item.get("used_in") if isinstance(item.get("used_in"), list) else [])
        if str(shot).strip()
    })
    reference_item = next(
        (
            item for item in items
            if isinstance(item, dict)
            and item.get("layer") == "voice_reference"
            and str(item.get("voice_id") or "") == requested_id
        ),
        None,
    )
    if reference_item is None:
        reference_item = {"audio_id": f"audio-{requested_id}-reference"}
        items.append(reference_item)
    reference_item.update({
        "layer": "voice_reference",
        "content": f"{str(voice.get('character_name') or requested_id)}音色参考音频",
        "speaker": str(voice.get("character_name") or ""),
        "voice_id": requested_id,
        "reference_dimensions": dimensions,
        "upload_ref": "",
        "prompt_source": "03_audio/voice_bible.json",
        "source_path": relative_path,
        "generator": "user_supplied",
        "duration_seconds": metadata["duration_seconds"],
        "used_in": linked_shots,
        "output_path": relative_path,
        "status": "imported",
        "reason_if_blocked": "尚未上传到目标平台；不得在 Seedance 正文中虚构 @音频N。",
        "imported_at": timestamp,
    })
    voice_path.write_text(json.dumps(voice_bible, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest_path.write_text(json.dumps(audio_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    invalidated = invalidate_review_for_text_edit(project_dir, "03_audio/voice_bible.json")
    return {
        "voice_id": requested_id,
        "relative_path": relative_path,
        "metadata": metadata,
        "reference_dimensions": dimensions,
        "archived_previous": archived_previous,
        "invalidated_gates": invalidated,
    }


def resolve_project_text_path(project_name: str, relative_path: object, *, must_exist: bool = True) -> tuple[Path, Path]:
    project_dir = resolve_work_project(project_name)
    relative = Path(str(relative_path or ""))
    if relative.is_absolute() or not relative.parts:
        raise ValueError("invalid project text path")
    if relative.parts[0] not in {"00_script", "01_assets", "02_shots", "03_audio", "04_exports", "05_runtime"}:
        raise ValueError("project text path is outside editable folders")
    if relative.suffix.lower() not in {".md", ".txt"}:
        raise ValueError("only .md and .txt project files are editable")
    resolved = (project_dir / relative).resolve()
    if not resolved.is_relative_to(project_dir):
        raise ValueError("project text path escapes project")
    if must_exist and not resolved.is_file():
        raise ValueError("project text file not found")
    return project_dir, resolved


def invalidate_review_for_text_edit(project_dir: Path, relative_path: str) -> list[str]:
    manifest_path = project_dir / "05_runtime" / "project_manifest.json"
    manifest = read_json_if_exists(manifest_path, {})
    if not isinstance(manifest, dict):
        return []
    root = Path(relative_path).parts[0]
    gate_map = {
        "00_script": ["story_packet", "asset_packet", "shot_keyframe_packet", "video_delivery_packet"],
        "01_assets": ["asset_packet", "shot_keyframe_packet", "video_delivery_packet"],
        "02_shots": ["shot_keyframe_packet", "video_delivery_packet"],
        "03_audio": ["video_delivery_packet"],
        "04_exports": ["video_delivery_packet"],
        "05_runtime": ["video_delivery_packet"],
    }
    gates = gate_map.get(root, [])
    review_gates = manifest.setdefault("review_gates", {})
    history = manifest.setdefault("review_history", [])
    timestamp = datetime.now(timezone.utc).isoformat()
    reason = f"工作台手动编辑了 {relative_path}，需要重新审核"
    for gate_name in gates:
        previous = dict(review_gates.get(gate_name, {}))
        review_gates[gate_name] = invalidate_gate(review_gates.get(gate_name, {}), reason)
        history.append({"gate": gate_name, "invalidated_at": timestamp, "reason": reason, "previous": previous})
    if gates:
        manifest["current_stage"] = "text_edit_pending_review"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return gates


def update_project_text(project_name: str, relative_path: object, content: object, expected_content: object) -> dict:
    project_dir, path = resolve_project_text_path(project_name, relative_path)
    if not isinstance(content, str) or not isinstance(expected_content, str):
        raise ValueError("content and expected_content must be strings")
    current = path.read_text(encoding="utf-8")
    if current != expected_content:
        raise RuntimeError("edit_conflict")
    path.write_text(content, encoding="utf-8")
    relative = path.relative_to(project_dir).as_posix()
    return {"relative_path": relative, "invalidated_gates": invalidate_review_for_text_edit(project_dir, relative)}


def update_project_decision(project_name: str, payload: dict) -> dict:
    """Persist one four-path creative decision without flattening it into prose."""
    project_dir = resolve_work_project(project_name)
    decisions_path = project_dir / "00_script" / "project_decisions.json"
    data = read_json_if_exists(decisions_path, {"version": "1.0", "decisions": []})
    decisions = data.get("decisions") if isinstance(data, dict) else None
    if not isinstance(decisions, list):
        raise ValueError("project_decisions.json must contain a decisions list")
    decision_id = bounded_text(payload.get("decision_id"), "decision_id", 128)
    option_id = bounded_text(payload.get("option_id"), "option_id", 64)
    custom_value = bounded_text(payload.get("custom_value") or "", "custom_value", 2000)
    target = next((item for item in decisions if isinstance(item, dict) and str(item.get("decision_id")) == decision_id), None)
    if target is None:
        raise ValueError("decision not found")
    options = target.get("options") if isinstance(target.get("options"), list) else []
    option = next((item for item in options if isinstance(item, dict) and str(item.get("option_id")) == option_id), None)
    if option is None:
        raise ValueError("option not found")
    allows_custom = bool(option.get("allows_custom_text"))
    if allows_custom and not custom_value:
        raise ValueError("custom option requires text")
    if not allows_custom:
        custom_value = ""
    target["selected_option_id"] = option_id
    target["custom_value"] = custom_value
    target["status"] = "selected"
    target["selected_at"] = datetime.now(timezone.utc).isoformat()
    decisions_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    invalidated = invalidate_review_for_text_edit(project_dir, "00_script/project_decisions.json")
    return {"decision": target, "invalidated_gates": invalidated}


def canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def update_storyboard(project_name: str, payload: dict) -> dict:
    project_dir = resolve_work_project(project_name)
    prompt_spec_path = project_dir / "05_runtime" / "prompt_spec.json"
    prompt_spec = read_json_if_exists(prompt_spec_path, {})
    current_plan = prompt_spec.get("shot_plan") if isinstance(prompt_spec, dict) else None
    expected_plan = payload.get("expected_shot_plan")
    submitted_plan = payload.get("shot_plan")
    if not isinstance(current_plan, list) or not isinstance(expected_plan, list) or not isinstance(submitted_plan, list):
        raise ValueError("expected_shot_plan and shot_plan are required")
    if canonical_json(current_plan) != canonical_json(expected_plan):
        raise RuntimeError("edit_conflict")
    if len(submitted_plan) != len(current_plan):
        raise ValueError("shot count cannot change in storyboard editor")
    current_by_number = {item.get("shot_number"): item for item in current_plan if isinstance(item, dict)}
    updated_plan: list[dict] = []
    allowed_fields = {
        "scene_number": 80,
        "duration_note": 300,
        "shot_purpose": 1000,
        "subject_priority": 600,
        "shot_size": 300,
        "camera_angle": 600,
        "camera_movement": 600,
        "composition": 1200,
        "camera": 1800,
        "opening_state": 1800,
        "action": 1800,
        "performance": 1800,
        "end_state": 1800,
        "sound_design": 1200,
        "transition": 800,
        "spatial_relationship": 1200,
        "contact_relationship": 1200,
        "continuity_requirements": 1200,
        "asset_references": 1200,
        "first_frame_requirement": 1200,
        "last_frame_requirement": 1200,
        "generation_constraints": 1200,
        "storyboard_notes": 1200,
    }
    for submitted in submitted_plan:
        if not isinstance(submitted, dict):
            raise ValueError("every storyboard shot must be an object")
        number = submitted.get("shot_number")
        if not isinstance(number, int) or number not in current_by_number:
            raise ValueError("unknown shot_number")
        updated = dict(current_by_number[number])
        for field, limit in allowed_fields.items():
            if field in submitted:
                updated[field] = bounded_text(submitted[field], field, limit)
        if "dialogue" in submitted:
            dialogue = bounded_text(submitted["dialogue"], "dialogue", 500)
            sound_layers = dict(updated.get("sound_layers") or {})
            dialogue_items = [item for item in sound_layers.get("dialogue", []) if isinstance(item, dict)]
            if dialogue_items:
                dialogue_items[0] = {**dialogue_items[0], "text": dialogue}
            elif dialogue:
                dialogue_items = [{"text": dialogue, "speaker": "", "delivery": "", "mouth_visibility": "visible"}]
            sound_layers["dialogue"] = dialogue_items
            updated["sound_layers"] = sound_layers
        updated_plan.append(updated)
    prompt_spec["shot_plan"] = sorted(updated_plan, key=lambda shot: shot["shot_number"])
    prompt_spec["storyboard_revision"] = int(prompt_spec.get("storyboard_revision") or 0) + 1
    prompt_spec["storyboard_updated_at"] = datetime.now(timezone.utc).isoformat()
    prompt_spec["formal_prompt_status"] = "stale"
    prompt_spec_path.write_text(json.dumps(prompt_spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    invalidated = invalidate_review_for_text_edit(project_dir, "02_shots/storyboard_execution_data.json")
    return {
        "shot_plan": prompt_spec["shot_plan"],
        "storyboard_revision": prompt_spec["storyboard_revision"],
        "invalidated_gates": invalidated,
    }


def ai_director_discussion(project_name: str, payload: dict) -> dict:
    relative_path = bounded_text(payload.get("relative_path"), "relative_path", 500)
    document_type = bounded_text(payload.get("document_type"), "document_type", 30)
    user_message = bounded_text(payload.get("user_message"), "user_message", 3000)
    selected_text = bounded_text(payload.get("selected_text"), "selected_text", 8000)
    if document_type not in {"director", "formal", "asset", "script"}:
        raise ValueError("unsupported document_type")
    if not user_message:
        raise ValueError("user_message is required")
    project_dir, source_path = resolve_project_text_path(project_name, relative_path)
    source_text = source_path.read_text(encoding="utf-8")
    if document_type in {"director", "formal"}:
        marker = "[Seedance 2.0 视频生成指令]"
        marker_index = source_text.find(marker)
        if document_type == "director":
            source_text = source_text[:marker_index].strip() if marker_index >= 0 else source_text
        elif marker_index >= 0:
            source_text = source_text[marker_index:].strip()
    conversation = payload.get("conversation", [])
    history_lines: list[str] = []
    if isinstance(conversation, list):
        for item in conversation[-8:]:
            if not isinstance(item, dict):
                continue
            role = "用户" if item.get("role") == "user" else "AI导演"
            content = bounded_text(item.get("content"), "conversation.content", 2000)
            if content:
                history_lines.append(f"{role}：{content}")
    prompt = f"""你是本项目的AI导演协作修改助手。只分析和改写文本，不运行工具，不修改任何文件。

当前文档类型：{document_type}
当前项目文件：{relative_path}

用户指出的问题：
{user_message}

用户选中的文本：
{selected_text or '未单独选择，讨论整份当前文本'}

此前讨论：
{chr(10).join(history_lines) or '无'}

当前完整文本：
---
{source_text}
---

先判断用户指出的问题是否成立，再给出具体原因和可执行建议。revised_text必须返回修改后的完整当前文档段落，而不是只返回被改的几句；如果信息不足以安全修改，则revised_text原样返回当前完整文本，并在diagnosis说明缺少什么。保持项目既有Seedance格式、真实素材绑定和镜头顺序，不虚构引用。所有字段使用中文。
"""
    output_path = ""
    try:
        (REPO_ROOT / ".tmp").mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix="ai-director-", suffix=".json", dir=REPO_ROOT / ".tmp", delete=False) as output_file:
            output_path = output_file.name
        cmd = [
            str(Path("/Applications/ChatGPT.app/Contents/Resources/codex")),
            "exec",
            "--ephemeral",
            "--sandbox", "read-only",
            "--skip-git-repo-check",
            "-C", str(project_dir),
            "--output-schema", str(AI_DIRECTOR_SCHEMA_PATH),
            "--output-last-message", output_path,
            "-",
        ]
        result = subprocess.run(cmd, input=prompt, cwd=str(project_dir), capture_output=True, text=True, timeout=180, check=False)
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "AI导演调用失败")[-2000:])
        response = json.loads(Path(output_path).read_text(encoding="utf-8"))
        revised_text = str(response.get("revised_text") or "").strip()
        if revised_text.startswith("---\n") and revised_text.endswith("\n---"):
            revised_text = revised_text[4:-4].strip()
        if revised_text.startswith("```") and revised_text.endswith("```"):
            revised_text = re.sub(r"^```[^\n]*\n", "", revised_text)
            revised_text = revised_text[:-3].strip()
        response["revised_text"] = revised_text
        return response
    finally:
        if output_path:
            Path(output_path).unlink(missing_ok=True)


def compact_review_text(value: object, maximum: int = 5000) -> str:
    text = str(value or "").strip()
    return text if len(text) <= maximum else text[:maximum] + "\n[内容已截断]"


def normalized_reference_key(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")


def dependency_matches_asset(dependency: str, candidate: dict) -> bool:
    asset_id = normalized_reference_key(candidate.get("asset_id"))
    stem = normalized_reference_key(Path(str(candidate.get("path") or "")).stem)
    return bool(dependency and (dependency == asset_id or dependency == stem))


def asset_review_references(project_name: str, project_dir: Path, target: dict) -> list[dict]:
    if target.get("type") == "composition":
        return asset_generation_references(project_name, project_dir, target)
    library = read_json_if_exists(project_dir / "01_assets" / "asset_library_manifest.json", {})
    render_manifest = read_json_if_exists(project_dir / "01_assets" / "render_manifest.json", {})
    dependencies = [normalized_reference_key(item) for item in target.get("dependencies", []) if str(item).strip()]
    if not dependencies:
        return []
    matches: list[dict] = []
    for candidate in flatten_assets(project_name, project_dir, library if isinstance(library, dict) else {}, render_manifest if isinstance(render_manifest, dict) else {}):
        if not candidate.get("media_exists") or candidate.get("id") == target.get("id"):
            continue
        if any(dependency_matches_asset(dependency, candidate) for dependency in dependencies):
            matches.append(candidate)
    # Keep the review package small enough for interactive use. A composition
    # review needs one spatial reference before additional look/prop details.
    preferred_types = ["scene", "character", "prop", "palette"] if target.get("type") == "composition" else ["character", "scene", "prop", "palette", "composition"]
    selected: list[dict] = []
    for asset_type in preferred_types:
        match = next((item for item in matches if item.get("type") == asset_type and item not in selected), None)
        if match:
            selected.append(match)
    return selected[:3]


def build_asset_rework_prompt(target: dict, prompt_text: str, references: list[dict], review: dict) -> str:
    reference_lines = [
        f"- {item['path']}｜{item['name']}·{item['variant']}｜{item['usage_context']}"
        for item in references
    ]
    issues = [str(item).strip() for item in review.get("blocking_issues", []) if str(item).strip()]
    preserve = [str(item).strip() for item in review.get("preserve", []) if str(item).strip()]
    patch_scope = str(review.get("patch_scope") or "").strip()
    return f"""【{target['name']}｜{target['variant']}｜GPT Image 2返工提示词】

任务与输出规格
严格编辑当前候选图，生成一张新的返工候选，不覆盖当前正式版本。只修复审核指出的问题，继续承担“{target.get('usage_context') or target.get('variant') or '当前资产职责'}”这一单一用途。

真实参考图职责
{chr(10).join(reference_lines) or '- 当前没有额外图片参考，请仅按原资产提示词和返工约束生成。'}

每张参考图只负责上面点名的身份、结构、空间、构图、光线或材质属性，不继承未点名内容；参考冲突时按职责裁决，不按上传顺序覆盖。

主体、结构与原始设计
---
{compact_review_text(prompt_text, 9000) or '未提供'}
---

必须修改
{chr(10).join('- ' + item for item in issues) or '- 按AI审核结论修复当前画面问题。'}

目标可见结果
{str(review.get('rework_direction') or '保持原始资产职责，修正审核指出的问题。').strip()}

必须保持
{chr(10).join('- ' + item for item in preserve) or '- 保持未被点名修改的人物身份、脸部、姿势、服装、场景、构图、光线、比例和已登记道具状态不变。'}

最小修复范围
{patch_scope or '只处理审核明确指出的局部问题；修改区域的透视、边缘、接触阴影、反射、颗粒与原图一致。'}

禁止与验收
不得重画整张图，不添加新人物或新道具，不改变角色身份，不复制主体，不加入可读文字、Logo、水印或UI。修复项必须可直接目视验证，未点名区域不得发生漂移。生成完成后由造梦舱进行AI初审，通过后仍需人工批准。
"""


def build_visual_target_contract(target: dict, prompt_text: str, references: list[dict], *, generation_origin: str) -> dict:
    hard_requirements = [str(item).strip() for item in target.get("details", []) if str(item).strip()][:12]
    usage_context = str(target.get("usage_context") or target.get("variant") or "当前资产职责").strip()
    if not hard_requirements:
        hard_requirements = [f"画面必须明确承担：{usage_context}"]
    if prompt_text.strip():
        hard_requirements.append("遵守已登记生图提示词中的主体、结构、风格与禁止项")
    authority_references = [
        {
            "asset_id": str(item.get("asset_id") or item.get("id") or ""),
            "path": str(item.get("path") or ""),
            "authority": str(item.get("usage_context") or item.get("variant") or "仅负责已点名视觉属性"),
        }
        for item in references
        if str(item.get("path") or "").strip()
    ]
    return {
        "version": "1.0",
        "asset_key": str(target.get("id") or ""),
        "asset_id": str(target.get("asset_id") or ""),
        "name": str(target.get("name") or ""),
        "asset_type": str(target.get("type") or ""),
        "generation_origin": generation_origin,
        "usage_context": usage_context,
        "hard_requirements": hard_requirements,
        "authority_references": authority_references,
        "preserve_policy": "每轮只修阻断项；已通过部分和未点名区域必须保持，不因整体重绘而漂移。",
        "pass_rule": "全部硬要求可目视验证，且没有影响身份、空间、接触、连续性或下游职责的阻断问题。",
        "stop_rules": [
            "AI初审通过后停止自动循环，进入人工最终门",
            f"最多 {DEFAULT_REWORK_ATTEMPT_BUDGET} 次真实生成尝试",
            "证据或必要参考不足时停止并请求人工补充",
            "连续返工没有缩小偏差或出现新漂移时停止，不盲目消耗",
            "人工批准、人工覆盖或人工暂停立即终止自动循环",
        ],
        "cost_policy": "先使用低成本候选验证提示词和参考职责；阻断项未清零前不升级高质量或高分辨率。",
    }


def run_ai_visual_review(
    project_dir: Path,
    target: dict,
    candidate_relative: str,
    prompt_text: str,
    prompt_source: str,
    references: list[dict],
    visual_target_contract: dict | None = None,
) -> dict:
    reference_lines = [
        f"- {item['name']}｜{item['variant']}｜文件：{item['path']}｜职责：{item['usage_context']}"
        for item in references
    ]
    prompt = f"""你是造梦舱的独立AI视觉审核员。必须使用视觉能力实际查看候选图片和列出的本地参考图；不能只按文字猜测，也不能执行修改或生成。

审核对象：{target['name']}｜{target['type_label']}｜{target['variant']}
候选图片文件：{candidate_relative}
资产使用场景：{target['usage_context']}
资产连续性/制作要求：
{chr(10).join('- ' + item for item in target.get('details', [])[:12]) or '- 未登记额外要求'}

该资产的生图提示词（来源：{prompt_source or '未找到独立提示词'}）：
---
{compact_review_text(prompt_text, 9000) or '未提供'}
---

可比对的真实参考图：
{chr(10).join(reference_lines) or '- 当前没有额外可用参考图；只能审核候选自身是否符合明示要求。'}

本轮视觉目标契约：
---
{compact_review_text(json.dumps(visual_target_contract or {}, ensure_ascii=False, indent=2), 8000) or '未提供独立目标契约'}
---

审核标准：
1. 先判断候选是否满足其明确职责，再检查主体身份、空间/机位、动作与道具接触、光线风格、画面中错误文字或多余人物。
2. 关键帧必须优先检查景别、机位、人物方位、视线、桌面/道具位置，以及与列出参考图的连续性。
3. 缺少能判断连续性的参考，或看不清关键要求时，不得凭猜测通过；在blocking_issues中明确写出缺什么。
4. decision为approved仅表示AI初审可进入人工复核，不代表最终批准。任何会影响下一镜、人物身份、空间轴线、道具接触或项目约束的问题都必须rejected。
5. 先写visible_state，再逐项写matched与deviations；rejected时必须判断root_cause、列出preserve并把patch_scope限制为最小可修范围。
6. 所有输出必须用中文，内容具体到可执行的画面问题；不要泛泛地说“需要优化”。
"""
    output_path = ""
    try:
        (REPO_ROOT / ".tmp").mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix="asset-ai-review-", suffix=".json", dir=REPO_ROOT / ".tmp", delete=False) as output_file:
            output_path = output_file.name
        cmd = [
            str(Path("/Applications/ChatGPT.app/Contents/Resources/codex")),
            "exec", "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check",
            "-C", str(project_dir), "--output-schema", str(ASSET_AI_REVIEW_SCHEMA_PATH),
            "--output-last-message", output_path, "-",
        ]
        result = subprocess.run(cmd, input=prompt, cwd=str(project_dir), capture_output=True, text=True, timeout=240, check=False)
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "AI审核调用失败")[-2000:])
        response = json.loads(Path(output_path).read_text(encoding="utf-8"))
        decision = str(response.get("decision") or "")
        if decision not in {"approved", "rejected"}:
            raise RuntimeError("AI审核返回了无效结论")
        return {
            "decision": decision,
            "summary": clean_ai_review_text(bounded_text(response.get("summary"), "summary", 1200)),
            "passed_checks": [bounded_text(item, "passed_checks", 500) for item in response.get("passed_checks", []) if str(item).strip()][:6],
            "blocking_issues": [bounded_text(item, "blocking_issues", 500) for item in response.get("blocking_issues", []) if str(item).strip()][:6],
            "rework_direction": bounded_text(response.get("rework_direction"), "rework_direction", 1800),
            "visible_state": bounded_text(response.get("visible_state"), "visible_state", 1800),
            "matched": [bounded_text(item, "matched", 500) for item in response.get("matched", []) if str(item).strip()][:8],
            "deviations": [bounded_text(item, "deviations", 500) for item in response.get("deviations", []) if str(item).strip()][:8],
            "root_cause": bounded_text(response.get("root_cause"), "root_cause", 1200),
            "preserve": [bounded_text(item, "preserve", 500) for item in response.get("preserve", []) if str(item).strip()][:8],
            "patch_scope": bounded_text(response.get("patch_scope"), "patch_scope", 1200),
        }
    finally:
        if output_path:
            Path(output_path).unlink(missing_ok=True)


def ai_review_asset_media(project_name: str, asset_key: object) -> dict:
    project_dir, library, relative, asset, render_manifest, target = find_registered_asset(project_name, asset_key)
    if target.get("is_text_asset"):
        raise ValueError("text assets cannot be reviewed as images")
    candidate_path = (project_dir / relative).resolve()
    if not candidate_path.is_file() or not candidate_path.is_relative_to(project_dir):
        raise ValueError("candidate image is missing")
    render_item = find_render_manifest_item(render_manifest, str(asset.get("asset_id")), relative)
    if render_item is None:
        raise ValueError("render manifest entry is missing")
    existing_review = normalized_asset_review(render_item)
    if str(existing_review.get("human", {}).get("status") or "") == "approved":
        return {
            "asset_id": target["id"],
            "review": {"decision": "skipped_human_approved", "summary": "人工审核已通过，按最终裁决跳过AI复审。"},
            "rework": None,
            "invalidated_gates": [],
        }
    prompt_text, prompt_source = asset_prompt_data(project_dir, asset, relative)
    references = asset_review_references(project_name, project_dir, target)
    visual_target_contract = build_visual_target_contract(
        target, prompt_text, references, generation_origin="ai_reviewed_rework"
    )
    review_payload = run_ai_visual_review(
        project_dir, target, relative, prompt_text, prompt_source, references, visual_target_contract
    )
    decision = review_payload["decision"]
    summary = review_payload["summary"]
    passed_checks = review_payload["passed_checks"]
    blocking_issues = review_payload["blocking_issues"]
    rework_direction = review_payload["rework_direction"]

    timestamp = datetime.now(timezone.utc).isoformat()
    review = normalized_asset_review(render_item)
    ai_note = summary or ("AI初审通过，等待人工批准" if decision == "approved" else "AI初审不通过，需要返工")
    review_payload["rework_prompt"] = build_asset_rework_prompt(target, prompt_text, references, review_payload) if decision == "rejected" else ""
    review["ai"] = {
        "status": decision,
        "note": ai_note,
        "reviewed_at": timestamp,
        "passed_checks": passed_checks,
        "blocking_issues": blocking_issues,
        "rework_direction": rework_direction,
        "rework_prompt": review_payload["rework_prompt"],
        "visible_state": review_payload.get("visible_state", ""),
        "matched": list(review_payload.get("matched") or []),
        "deviations": list(review_payload.get("deviations") or []),
        "root_cause": review_payload.get("root_cause", ""),
        "preserve": list(review_payload.get("preserve") or []),
        "patch_scope": review_payload.get("patch_scope", ""),
    }
    render_item["review"] = review
    append_asset_review_history(render_item, {
        "event": "ai_review",
        "recorded_at": timestamp,
        "visual_target_contract": visual_target_contract,
        **review_payload,
    })
    human_status = str(review.get("human", {}).get("status") or "pending")
    if human_status == "approved":
        result_status = "approved"
    elif human_status == "rejected" or decision == "rejected":
        result_status = "needs_regeneration"
    else:
        result_status = "needs_review"
    render_item["status"] = result_status
    render_item["ai_reviewed_by"] = "造梦舱AI视觉审核"
    render_item["ai_reviewed_at"] = timestamp
    render_item["review_note"] = ai_note
    status_reason = (
        "人工已批准，AI意见仅保留为历史记录"
        if human_status == "approved"
        else "AI初审通过，等待人工批准" if decision == "approved" else f"AI退回：{ai_note}"
    )
    update_asset_output_status(asset, relative, result_status, status_reason)
    rework: dict | None = None
    if decision == "rejected" and human_status != "approved":
        rework = upsert_asset_rework_task(
            project_dir,
            asset_key=str(target["id"]),
            asset_id=str(asset.get("asset_id") or "asset"),
            source_path=relative,
            trigger="ai",
            reason=ai_note,
            ai_review=review_payload,
            visual_target_contract=visual_target_contract,
        )
    (project_dir / "01_assets" / "asset_library_manifest.json").write_text(json.dumps(library, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project_dir / "01_assets" / "render_manifest.json").write_text(json.dumps(render_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_generation_run(project_dir, {
        "run_id": f"asset-ai-review-{asset.get('asset_id')}-{uuid.uuid4().hex[:8]}",
        "project_id": workbench_project_identity(project_dir)["project_id"],
        "clip_id": f"asset:{asset.get('asset_id')}",
        "created_at": timestamp,
        "surface": "zaomengcang_ai_asset_review",
        "input_mode": "candidate_and_references",
        "change_kind": "ai_visual_review",
        "result_status": decision,
        "review_route": "human_final_approval" if decision == "approved" else "ai_rework_ready",
        "evidence": ai_note,
        "is_synthetic_fixture": False,
        "output_path": relative,
    })
    invalidated = invalidate_review_for_asset_update(project_dir, f"AI审核更新了 {relative}，需要重新审核")
    if rework:
        schedule_rework_generation_if_authorized(project_name, str(rework["task_id"]))
    return {"asset_id": target["id"], "review": review_payload, "rework": rework, "invalidated_gates": invalidated}


def queue_initial_asset_generation(project_name: str, asset_key: object, authorization_id: object = "") -> dict:
    project_dir, _library, relative, asset, render_manifest, target = find_registered_asset(project_name, asset_key)
    if target.get("is_text_asset") or target.get("type") == "voice":
        raise ValueError("当前资产类型不支持图片生成")
    output_path = (project_dir / relative).resolve()
    if output_path.is_file():
        raise ValueError("当前资产已经有图片，请从审核或返工入口继续")
    if not image_generation_capability().get("configured"):
        raise RuntimeError("未配置可用的图片生成 API；可先复制提示词到外部生成并导入")
    authorization_text = bounded_text(authorization_id, "authorization_id", 160)
    authorization = require_paid_image_authorization(
        project_dir,
        model=IMAGE_GENERATION_MODEL,
        authorization_id=authorization_text,
    )
    render_item = find_render_manifest_item(render_manifest, str(asset.get("asset_id")), relative)
    if render_item is None:
        raise ValueError("render manifest entry is missing")
    prompt_text, prompt_source = asset_prompt_data(project_dir, asset, relative)
    if not prompt_text.strip() and str(render_item.get("prompt_source") or "").strip():
        fallback_source = str(render_item["prompt_source"]).strip()
        fallback_path = (project_dir / fallback_source).resolve()
        if fallback_path.is_file() and fallback_path.is_relative_to(project_dir):
            prompt_text = extract_asset_prompt_section(
                fallback_path.read_text(encoding="utf-8", errors="ignore"), asset.get("asset_id")
            )
            prompt_source = fallback_source
    if not prompt_text.strip():
        raise ValueError("当前资产没有可执行的生图提示词")
    references = asset_generation_references(project_name, project_dir, target)
    visual_target_contract = build_visual_target_contract(
        target, prompt_text, references, generation_origin="initial_asset"
    )
    queue_path, queue, task = active_rework_task(project_dir, str(target["id"]))
    timestamp = datetime.now(timezone.utc).isoformat()
    if task is None:
        task = {
            "task_id": f"asset-generate-{asset.get('asset_id') or 'asset'}-{uuid.uuid4().hex[:8]}",
            "asset_key": str(target["id"]),
            "asset_id": str(asset.get("asset_id") or "asset"),
            "source_path": relative,
            "created_at": timestamp,
        }
        queue.setdefault("items", []).append(task)
    task.update({
        "status": "queued",
        "generation_origin": "initial_asset",
        "last_trigger": "explicit_initial_generation",
        "last_updated_at": timestamp,
        "prompt_source": prompt_source,
        "revised_prompt": prompt_text,
        "attempt_index": int(task.get("attempt_index") or 0),
        "attempt_budget": min(
            int(task.get("attempt_budget") or DEFAULT_REWORK_ATTEMPT_BUDGET),
            int(authorization["max_attempts"]),
        ),
        "cost_authorization_id": authorization_text,
        "visual_target_contract": visual_target_contract,
        "next_action": "已进入首张候选生成队列；生成后自动视觉初审，通过后等待人工批准。",
    })
    queue_path.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return schedule_rework_generation(project_name, str(task["task_id"]), force=True)


def rework_task_by_id(project_dir: Path, task_id: str) -> tuple[Path, dict, dict]:
    queue_path = project_dir / "05_runtime" / "asset_rework_queue.json"
    with REWORK_QUEUE_LOCK:
        queue = read_json_if_exists(queue_path, {"version": "1.0", "items": []})
        if not isinstance(queue, dict) or not isinstance(queue.get("items"), list):
            raise ValueError("返工队列文件无效")
        task = next((item for item in queue["items"] if isinstance(item, dict) and str(item.get("task_id")) == task_id), None)
        if task is None:
            raise ValueError("返工任务不存在")
        return queue_path, queue, task


def update_rework_task(project_dir: Path, task_id: str, **changes: object) -> dict:
    with REWORK_QUEUE_LOCK:
        queue_path, queue, task = rework_task_by_id(project_dir, task_id)
        task.update(changes)
        task["last_updated_at"] = datetime.now(timezone.utc).isoformat()
        queue_path.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return dict(task)


def asset_generation_references(project_name: str, project_dir: Path, target: dict) -> list[dict]:
    library = read_json_if_exists(project_dir / "01_assets" / "asset_library_manifest.json", {})
    render_manifest = read_json_if_exists(project_dir / "01_assets" / "render_manifest.json", {})
    assets = flatten_assets(project_name, project_dir, library if isinstance(library, dict) else {}, render_manifest if isinstance(render_manifest, dict) else {})
    dependencies = [normalized_reference_key(item) for item in target.get("dependencies", []) if str(item).strip()]
    selected: list[dict] = []
    for candidate in assets:
        if not candidate.get("media_exists") or candidate.get("id") == target.get("id"):
            continue
        if any(dependency_matches_asset(dependency, candidate) for dependency in dependencies):
            selected.append(candidate)
    if target.get("type") == "composition":
        selected.extend(
            candidate for candidate in assets
            if candidate.get("type") == "composition" and candidate.get("media_exists") and candidate.get("id") != target.get("id")
        )
    deduplicated: list[dict] = []
    seen: set[str] = set()
    priority = {"scene": 0, "composition": 1, "character": 2, "prop": 3, "palette": 4}
    for candidate in sorted(selected, key=lambda item: (priority.get(str(item.get("type")), 9), str(item.get("path")))):
        path = str(candidate.get("path") or "")
        if path and path not in seen:
            seen.add(path)
            deduplicated.append(candidate)
    return deduplicated[:7]


def rework_image_size(target: dict) -> str:
    if target.get("type") in {"scene", "palette"}:
        return "1536x1024"
    return "1024x1536"


def visual_review_signature(review: dict) -> str:
    evidence = {
        "root_cause": re.sub(r"\s+", "", str(review.get("root_cause") or "")).casefold(),
        "deviations": sorted(
            re.sub(r"\s+", "", str(item)).casefold()
            for item in (review.get("deviations") or review.get("blocking_issues") or [])
            if str(item).strip()
        ),
    }
    return hashlib.sha256(json.dumps(evidence, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:20]


def visual_review_needs_missing_evidence(review: dict) -> bool:
    text = "\n".join(
        [str(review.get("root_cause") or "")]
        + [str(item) for item in review.get("blocking_issues", [])]
    )
    return any(marker in text for marker in ("缺少可比对", "缺少参考", "没有足够参考", "证据不足", "无法判断", "看不清关键"))


def prepare_rework_prompt(project_name: str, project_dir: Path, task: dict, target: dict, asset: dict, relative: str) -> tuple[str, list[dict], bool]:
    prompt_text, _prompt_source = asset_prompt_data(project_dir, asset, relative)
    references = asset_generation_references(project_name, project_dir, target)
    initial_first_attempt = (
        str(task.get("generation_origin")) == "initial_asset"
        and int(task.get("attempt_index") or 0) == 0
        and not str(task.get("candidate_path") or "").strip()
    )
    if initial_first_attempt:
        roles = [
            f"图片{index}是{item['name']}（{item['variant']}），只负责：{item['usage_context']}。"
            for index, item in enumerate(references, start=1)
        ]
        prefix = (
            "请使用全部上传图片作为真实参考；每张图只继承点名职责，不按上传顺序覆盖。\n"
            + "\n".join(roles)
            + "\n\n"
            if references
            else "当前没有真实图片参考，请严格按已批准资产提示词生成，不虚构参考图。\n\n"
        )
        return prefix + str(task.get("revised_prompt") or prompt_text).strip(), references, False
    reason = str(task.get("ai_rejection_reason") or task.get("human_rejection_reason") or "当前候选未通过审核")
    review_payload = {
        "blocking_issues": list(task.get("ai_blocking_issues") or []) or [reason],
        "rework_direction": str(task.get("rework_direction") or reason),
        "preserve": list((task.get("candidate_ai_review") or {}).get("preserve") or []),
        "patch_scope": str((task.get("candidate_ai_review") or {}).get("patch_scope") or ""),
    }
    prompt = str(task.get("revised_prompt") or "").strip() or build_asset_rework_prompt(target, prompt_text, references, review_payload)
    include_failed_source = target.get("type") != "composition"
    failed_relative = str(task.get("candidate_path") or relative)
    roles = [f"图片1是当前失败版本，只用于识别需要修复的位置：{failed_relative}。"] if include_failed_source else []
    roles.extend(
        f"图片{index}是{item['name']}（{item['variant']}），职责：{item['usage_context']}。"
        for index, item in enumerate(references, start=2 if include_failed_source else 1)
    )
    return (
        "请使用全部上传图片作为真实参考，不要脱离参考重新设计。"
        + ("当前失败图只用于看问题，不得继承它的错误空间结构。\n" if include_failed_source else "本次不上传失败旧图，必须从已批准空间与相邻镜头重新建立构图。\n")
        + "\n".join(roles)
        + "\n\n"
        + prompt
    ), references, include_failed_source


def review_rework_candidate(
    project_name: str,
    project_dir: Path,
    task_id: str,
    task: dict,
    target: dict,
    asset: dict,
    relative: str,
    references: list[dict],
    candidate_relative: str,
    attempt: int,
    budget: int,
) -> bool:
    _queue_path, _queue, current_task = rework_task_by_id(project_dir, task_id)
    if str(current_task.get("status")) == "human_override_approved":
        return False
    update_rework_task(project_dir, task_id, status="ai_reviewing", ai_review_error="", next_action="AI正在查看新候选图和关联参考图。")
    prompt_text, prompt_source = asset_prompt_data(project_dir, asset, relative)
    visual_target_contract = task.get("visual_target_contract") if isinstance(task.get("visual_target_contract"), dict) else build_visual_target_contract(
        target, prompt_text, references, generation_origin=str(task.get("generation_origin") or "rework")
    )
    review = run_ai_visual_review(
        project_dir, target, candidate_relative, prompt_text, prompt_source, references, visual_target_contract
    )
    _queue_path, _queue, current_task = rework_task_by_id(project_dir, task_id)
    if str(current_task.get("status")) == "human_override_approved":
        return False
    review["rework_prompt"] = build_asset_rework_prompt(target, prompt_text, references, review) if review["decision"] == "rejected" else ""
    if review["decision"] == "approved":
        update_rework_task(
            project_dir, task_id, status="awaiting_human_approval", candidate_ai_review=review,
            ai_reviewed_at=datetime.now(timezone.utc).isoformat(),
            next_action="AI初审通过。请在候选生成页查看新图并决定人工批准或再次退回。",
        )
        return False
    signature = visual_review_signature(review)
    previous_signature = str(task.get("last_review_signature") or "")
    repeated_failure_count = int(task.get("repeated_failure_count") or 0) + 1 if previous_signature == signature else 0
    missing_evidence = visual_review_needs_missing_evidence(review)
    continue_automatically = attempt < budget and repeated_failure_count < 2 and not missing_evidence
    if missing_evidence:
        attention_reason = "现有参考不足，AI无法可靠判断"
        next_action = f"需要人工处理：【{target.get('name') or asset.get('asset_id')}｜{target.get('variant') or '当前版本'}】{attention_reason}。请补充参考或人工裁决。"
    elif repeated_failure_count >= 2:
        attention_reason = "同一阻断偏差连续两轮没有缩小"
        next_action = f"需要人工处理：【{target.get('name') or asset.get('asset_id')}｜{target.get('variant') or '当前版本'}】{attention_reason}。请调整参考职责或返工方向。"
    elif attempt < budget:
        attention_reason = ""
        next_action = f"AI初审未通过，正在自动进行第 {attempt + 1}/{budget} 次返工。"
    else:
        attention_reason = f"第 {attempt}/{budget} 次候选仍未通过AI初审"
        next_action = f"需要人工处理：【{target.get('name') or asset.get('asset_id')}｜{target.get('variant') or '当前版本'}】{attention_reason}。请查看候选图与阻断问题后修改。"
    update_rework_task(
        project_dir, task_id, status="retry_queued" if continue_automatically else "needs_human_intervention",
        candidate_ai_review=review, ai_reviewed_at=datetime.now(timezone.utc).isoformat(),
        ai_blocking_issues=review["blocking_issues"], rework_direction=review["rework_direction"],
        revised_prompt=review["rework_prompt"],
        last_review_signature=signature, repeated_failure_count=repeated_failure_count,
        stopped_for_missing_evidence=missing_evidence,
        requires_human_attention=not continue_automatically,
        human_attention_asset_name=str(target.get("name") or asset.get("asset_id") or "资产"),
        human_attention_variant=str(target.get("variant") or "当前版本"),
        human_attention_candidate_path=candidate_relative,
        human_attention_reason=attention_reason if not continue_automatically else "",
        next_action=next_action,
    )
    return continue_automatically


def run_rework_generation(project_name: str, task_id: str) -> None:
    project_dir = resolve_work_project(project_name)
    phase = "generation"
    try:
        while True:
            _queue_path, _queue, task = rework_task_by_id(project_dir, task_id)
            if str(task.get("status")) == "ai_review_failed" and task.get("candidate_path"):
                attempt = int(task.get("attempt_index") or 1)
                budget = int(task.get("attempt_budget") or DEFAULT_REWORK_ATTEMPT_BUDGET)
                project_dir, _library, relative, asset, _render_manifest, target = find_registered_asset(project_name, task.get("asset_key"))
                references = asset_generation_references(project_name, project_dir, target)
                phase = "ai_review"
                if review_rework_candidate(project_name, project_dir, task_id, task, target, asset, relative, references, str(task["candidate_path"]), attempt, budget):
                    phase = "generation"
                    continue
                return
            attempt = int(task.get("attempt_index") or 0) + 1
            budget = int(task.get("attempt_budget") or DEFAULT_REWORK_ATTEMPT_BUDGET)
            if attempt > budget:
                update_rework_task(
                    project_dir, task_id, status="needs_human_intervention",
                    next_action="自动返工次数已用完，请修改返工方向后再次启动，或导入外部候选图。",
                )
                return
            project_dir, _library, relative, asset, _render_manifest, target = find_registered_asset(project_name, task.get("asset_key"))
            authorization = require_paid_image_authorization(
                project_dir,
                model=IMAGE_GENERATION_MODEL,
                authorization_id=str(task.get("cost_authorization_id") or ""),
            )
            budget = min(budget, int(authorization["max_attempts"]))
            prompt, references, include_failed_source = prepare_rework_prompt(project_name, project_dir, task, target, asset, relative)
            candidate_dir = project_dir / "01_assets" / "candidates" / str(asset.get("asset_id") or "asset") / task_id
            candidate_path = candidate_dir / f"attempt-{attempt:02d}.png"
            failed_relative = str(task.get("candidate_path") or relative)
            failed_path = (project_dir / failed_relative).resolve()
            reference_paths = ([failed_path] if include_failed_source else []) + [
                (project_dir / str(item["path"])).resolve() for item in references
            ]
            valid_reference_paths = [
                path for path in reference_paths if path.is_file() and path.is_relative_to(project_dir)
            ]
            update_rework_task(
                project_dir, task_id, status="generating", attempt_index=attempt, attempt_budget=budget,
                generation_started_at=datetime.now(timezone.utc).isoformat(),
                generation_error="", next_action=f"正在调用 {IMAGE_GENERATION_MODEL} 生成第 {attempt}/{budget} 次候选图。",
            )
            if valid_reference_paths:
                result = call_gpt_image_edit(prompt, valid_reference_paths, candidate_path, size=rework_image_size(target))
                input_mode = "multi_reference_image_edit"
            else:
                result = call_gpt_image_generate(prompt, candidate_path, size=rework_image_size(target))
                input_mode = "text_to_image"
            _queue_path, _queue, current_task = rework_task_by_id(project_dir, task_id)
            if str(current_task.get("status")) == "human_override_approved":
                return
            candidate_relative = candidate_path.relative_to(project_dir).as_posix()
            history = list(task.get("candidate_history") or [])
            history.append({
                "attempt": attempt, "path": candidate_relative,
                "generated_at": datetime.now(timezone.utc).isoformat(), "model": result["model"],
            })
            update_rework_task(
                project_dir, task_id, status="candidate_generated", candidate_path=candidate_relative,
                candidate_history=history, generated_prompt=prompt, generation_result=result,
                next_action="候选图已生成，正在进入AI视觉初审。",
            )
            write_generation_run(project_dir, {
                "run_id": f"{task_id}-attempt-{attempt}", "project_id": workbench_project_identity(project_dir)["project_id"],
                "clip_id": f"asset:{asset.get('asset_id')}", "attempt_index": attempt,
                "created_at": datetime.now(timezone.utc).isoformat(), "surface": "openai_compatible_gpt_image_2",
                "prompt_version": "visual-target-loop-v1", "input_mode": input_mode,
                "reference_tags": [str(item.get("asset_id")) for item in references],
                "previous_run_id": None, "take_id": None, "variation_id": None,
                "selection_criterion": "视觉目标契约全部硬要求通过后进入人工批准",
                "change_kind": "initial_asset_generation" if str(task.get("generation_origin")) == "initial_asset" and attempt == 1 else "automatic_asset_rework",
                "changed_variable": "review_blocking_issues", "failure_signature": str(task.get("ai_rejection_reason") or task.get("human_rejection_reason") or ""),
                "attempt_budget": budget, "good_enough_criteria": "满足资产职责、连续性与返工约束",
                "result_status": "generated", "review_route": "automatic_ai_visual_review",
                "evidence": f"Generated candidate {candidate_relative}", "is_synthetic_fixture": False,
                "output_path": candidate_relative,
                "visual_target_contract": task.get("visual_target_contract") or {},
            })
            phase = "ai_review"
            if not review_rework_candidate(project_name, project_dir, task_id, task, target, asset, relative, references, candidate_relative, attempt, budget):
                return
            phase = "generation"
    except Exception as exc:
        try:
            update_rework_task(
                project_dir, task_id,
                status="ai_review_failed" if phase == "ai_review" else "generation_failed",
                **({"ai_review_error": str(exc)[:2000], "next_action": "候选图已保留，但AI初审调用失败。点击继续审核会复用同一张候选图，不会重复生图。"}
                   if phase == "ai_review" else {"generation_error": str(exc)[:2000], "next_action": "真实生成调用失败。修复接口或提示词后可点击重新尝试，不会显示虚假的生成中状态。"}),
            )
        except Exception:
            pass
    finally:
        REWORK_WORKERS.pop(f"{project_name}:{task_id}", None)


def schedule_rework_generation(project_name: str, task_id: str, *, force: bool = False) -> dict:
    project_dir = resolve_work_project(project_name)
    _queue_path, _queue, task = rework_task_by_id(project_dir, task_id)
    require_paid_image_authorization(
        project_dir,
        model=IMAGE_GENERATION_MODEL,
        authorization_id=str(task.get("cost_authorization_id") or ""),
    )
    key = f"{project_name}:{task_id}"
    worker = REWORK_WORKERS.get(key)
    if worker and worker.is_alive():
        return dict(task)
    if not force and str(task.get("status")) in {"generating", "ai_reviewing", "awaiting_human_approval", "approved"}:
        return dict(task)
    queued_status = "ai_review_failed" if str(task.get("status")) == "ai_review_failed" and task.get("candidate_path") else "queued"
    task = update_rework_task(
        project_dir, task_id, status=queued_status, generation_error="",
        next_action=("已重新提交同一张候选图进行AI初审。" if queued_status == "ai_review_failed" else "已进入真实生图队列，等待后台调用图片模型。"),
    )
    worker = threading.Thread(target=run_rework_generation, args=(project_name, task_id), daemon=True, name=f"rework-{task_id}")
    REWORK_WORKERS[key] = worker
    worker.start()
    return task


def schedule_rework_generation_if_authorized(project_name: str, task_id: str, *, force: bool = False) -> dict:
    """Queue a provider call only when a prior explicit authorization remains valid."""
    project_dir = resolve_work_project(project_name)
    try:
        return schedule_rework_generation(project_name, task_id, force=force)
    except PermissionError as exc:
        return update_rework_task(
            project_dir,
            task_id,
            status="awaiting_cost_authorization",
            generation_error="",
            next_action=str(exc),
        )


def asset_details(asset: dict, *, include_status_reason: bool = True) -> list[str]:
    values: list[str] = []
    status_reason = str(asset.get("status_reason") or "").strip()
    if include_status_reason and status_reason:
        values.append(f"状态说明：{status_reason}")
    for key in ("continuity_anchors", "spatial_rules", "angle_variants", "state_transitions"):
        raw = asset.get(key, [])
        if isinstance(raw, list):
            values.extend(str(item) for item in raw if str(item).strip())
    for key in ("story_function", "prop_type"):
        value = str(asset.get(key) or "").strip()
        if value:
            values.append(value)
    return values


def asset_usage_context(asset_type: str, asset: dict, output_path: str) -> str:
    asset_id = str(asset.get("asset_id") or "")
    stem = Path(output_path).stem
    if asset_type == "character":
        if "state" in stem or "wet" in stem:
            return "状态：雨湿来访｜场景：深夜咖啡馆｜镜头：P001 镜头1-3｜调用：需要湿发、湿外套与裤脚湿度时"
        if "look" in stem:
            if asset_id == "char-001":
                return "状态：室内干燥造型｜场景：深夜咖啡馆｜镜头：P001 镜头1-3｜调用：需要林岚本片服装与妆造时"
            return "状态：来访服装结构｜场景：雨夜咖啡馆｜镜头：P001 镜头1-3｜调用：锁定顾远服装版型时，画面仍需叠加雨湿状态"
        return "状态：身份肖像板｜场景：全项目通用｜镜头：不直接限定｜调用：只锁脸、年龄感、发际线、基础发型和侧面结构；不负责体型与本片服装"
    if asset_type == "scene":
        if "spatial-master-wide" in stem:
            return "状态：全场空间母图｜场景：深夜咖啡馆｜镜头：P001 镜头1-3｜调用：仅用于单图、关键帧、首尾帧组合，锁门、通道、桌、窗和完整空间距离"
        if "camera-coverage" in stem:
            return "状态：摄影覆盖六宫格｜场景：深夜咖啡馆｜镜头：CAM-A至CAM-F｜调用：仅用于单图、关键帧、首尾帧组合；必须先选CAM、景别和焦段"
        if "nine-grid" in stem or "nine_grid" in stem:
            return "状态：旧版场景九宫格｜场景：深夜咖啡馆｜镜头：仅作材质与局部空间参考｜调用：不再作为摄影角度覆盖板"
        return "状态：竖屏外观母版｜场景：深夜雨天咖啡馆｜镜头：P001 镜头1-3｜调用：锁材质、天气和光线，不负责完整机位覆盖"
    if asset_type == "prop":
        if "state" in stem or "wet" in stem:
            return "当前道具状态｜湿信封交付｜P001 镜头2-3"
        return f"道具结构母版｜{asset.get('story_function', '全项目复用')}"
    if asset_type == "palette":
        return "全片视觉基线｜颜色、视觉属性、使用场景三层映射"
    if asset_type == "composition":
        if asset_id == "comp-001":
            return "状态：镜头1全景主锚｜机位：CAM-A 24mm｜镜头：P001 镜头1｜调用：建立入口、完整通道、窗边桌和双人全身关系"
        if asset_id == "comp-002":
            return "状态：镜头2桌面接触主锚｜机位：CAM-D 70mm｜镜头：P001 镜头2｜调用：只看手、信封、杯子和桌面接触线"
        if asset_id == "comp-003":
            return "状态：镜头3人物反应主锚｜机位：CAM-E 85mm｜镜头：P001 镜头3｜调用：从顾远肩后看林岚表情和台词"
        return "镜头构图锚点｜仅用于已登记的人物站位与接触关系"
    return ""


def voice_asset_card_text(voice: dict, audio_items: list[dict]) -> str:
    """Render the Voice Bible entry as a human-readable asset card.

    Voice identity is a reviewable production asset, but it is not an image
    asset and must never be offered to the image-reference tray.
    """
    voice_id = str(voice.get("voice_id") or "").strip()
    character_name = str(voice.get("character_name") or "未绑定角色").strip()
    used_by = [
        str(item.get("audio_id") or "")
        for item in audio_items
        if str(item.get("voice_id") or item.get("voice_lock") or "").strip() == voice_id
        and str(item.get("layer") or "") != "voice_reference"
    ]
    reference_audio = str(voice.get("reference_audio") or "").strip()
    reference_dimensions = voice.get("reference_dimensions") if isinstance(voice.get("reference_dimensions"), list) else []
    reference_metadata = voice.get("reference_audio_metadata") if isinstance(voice.get("reference_audio_metadata"), dict) else {}
    forbidden = voice.get("forbidden_drift") if isinstance(voice.get("forbidden_drift"), list) else []
    lines = [
        f"# 音色资产｜{character_name}",
        "",
        "## 身份绑定",
        f"- voice_id：`{voice_id}`",
        f"- 角色：{character_name}",
        f"- 来源：{str(voice.get('source_type') or '未登记')}",
        f"- 真实参考音频：{reference_audio or '当前没有；使用自然语言音色方向，不虚构 @音频N'}",
        f"- 参考维度：{'、'.join(str(item) for item in reference_dimensions if str(item).strip()) or '未绑定'}",
        f"- 音频信息：{str(reference_metadata.get('format') or '无')}｜{str(reference_metadata.get('duration_seconds') or '—')}秒｜{str(reference_metadata.get('codec') or '—')}",
        f"- 当前调用：{'、'.join(item for item in used_by if item) or '尚未绑定台词或旁白'}",
        "",
        "## 音色方向",
        str(voice.get("timbre") or "待定义"),
        "",
        "## 说话与表演",
        str(voice.get("delivery") or "待定义"),
        "",
        "## 情绪基线",
        str(voice.get("emotional_baseline") or "待定义"),
        "",
        "## 禁止漂移",
        "、".join(str(item) for item in forbidden if str(item).strip()) or "无",
        "",
        "## 审核说明",
        str(voice.get("review_note") or "等待人工确认音色方向。"),
    ]
    return "\n".join(lines)


def flatten_voice_assets(project_dir: Path) -> list[dict]:
    """Expose Voice Bible entries in the workbench asset library.

    They remain text-only assets. The voice_bible is the canonical source;
    audio_manifest and SHOT_IR consume its stable voice_id downstream.
    """
    voice_path = project_dir / "03_audio" / "voice_bible.json"
    audio_path = project_dir / "03_audio" / "audio_manifest.json"
    voice_bible = read_json_if_exists(voice_path, {})
    audio_manifest = read_json_if_exists(audio_path, {})
    voices = voice_bible.get("voices", []) if isinstance(voice_bible, dict) else []
    audio_items = audio_manifest.get("items", []) if isinstance(audio_manifest, dict) else []
    audio_items = [item for item in audio_items if isinstance(item, dict)] if isinstance(audio_items, list) else []
    results: list[dict] = []
    for voice in voices if isinstance(voices, list) else []:
        if not isinstance(voice, dict):
            continue
        voice_id = str(voice.get("voice_id") or "").strip()
        if not voice_id:
            continue
        approval = voice.get("approval") if isinstance(voice.get("approval"), dict) else {}
        human_status = str(approval.get("human_review") or "pending").strip().lower()
        ai_status = str(approval.get("ai_review") or "pending").strip().lower()
        status = "approved" if human_status == "approved" else "needs_review" if str(voice.get("status") or "").lower() != "needs_revision" else "needs_regeneration"
        character_name = str(voice.get("character_name") or "未绑定角色").strip()
        used_by = [
            str(item.get("audio_id") or "")
            for item in audio_items
            if str(item.get("voice_id") or item.get("voice_lock") or "").strip() == voice_id
            and str(item.get("layer") or "") != "voice_reference"
        ]
        reference_audio = str(voice.get("reference_audio") or "").strip()
        reference_metadata = voice.get("reference_audio_metadata") if isinstance(voice.get("reference_audio_metadata"), dict) else {}
        reference_dimensions = voice.get("reference_dimensions") if isinstance(voice.get("reference_dimensions"), list) else []
        results.append({
            "id": f"voice:{voice_id}",
            "asset_id": voice_id,
            "name": f"{character_name}｜音色方向",
            "type": "voice",
            "type_label": "声音",
            "variant": "角色音色",
            "path": "03_audio/voice_bible.json",
            "media_url": "",
            "media_exists": False,
            "is_text_asset": True,
            "text_asset_kind": "voice",
            "prompt": voice_asset_card_text(voice, audio_items),
            "prompt_source": "03_audio/voice_bible.json",
            "status": status,
            "review": {
                "ai": {"status": ai_status, "note": str(voice.get("review_note") or "音色方向已完成结构校验"), "reviewed_at": ""},
                "human": {"status": human_status, "note": str(voice.get("human_review_note") or ""), "reviewed_at": str(voice.get("human_reviewed_at") or "")},
            },
            "review_history": list(voice.get("review_history") or [])[-8:],
            "hidden_from_library": False,
            "details": [
                f"音色：{str(voice.get('timbre') or '待定义')}",
                f"表达：{str(voice.get('delivery') or '待定义')}",
                f"调用：{'、'.join(item for item in used_by if item) or '尚未绑定'}",
            ],
            "usage_context": "声音资产｜确认后供台词、旁白与 SHOT_IR 的 voice_id 调用；不是图片参考，不进入拖拽图片栏。",
            "dependencies": [str(voice.get("character_id") or "")] + [item for item in used_by if item],
            "voice_id": voice_id,
            "reference_audio_path": reference_audio,
            "reference_audio_url": media_url(project_dir.name, reference_audio) if reference_audio and (project_dir / reference_audio).is_file() else "",
            "reference_audio_metadata": reference_metadata,
            "reference_dimensions": reference_dimensions,
        })
    return results


def flatten_assets(project_name: str, project_dir: Path, library: dict, render_manifest: dict | None = None) -> list[dict]:
    groups = [
        ("character", "角色", library.get("characters", [])),
        ("scene", "场景", library.get("locations", [])),
        ("prop", "道具", library.get("props", [])),
        ("palette", "色板", library.get("color_palettes", [])),
        ("composition", "关键帧", library.get("composition_keyframes", [])),
    ]
    results: list[dict] = []
    for asset_type, type_label, items in groups:
        for asset in items if isinstance(items, list) else []:
            if not isinstance(asset, dict):
                continue
            if asset_type == "character":
                profile_path = str(asset.get("card_path") or "")
                profile_text = read_text_if_exists(project_dir / profile_path) if profile_path else ""
                if profile_text:
                    results.append(
                        {
                            "id": f"{asset.get('asset_id', asset_type)}:profile",
                            "asset_id": asset.get("asset_id", ""),
                            "name": asset.get("name", "角色"),
                            "type": asset_type,
                            "type_label": type_label,
                            "variant": "人物档案",
                            "path": profile_path,
                            "media_url": "",
                            "media_exists": False,
                            "is_text_asset": True,
                            "prompt": profile_text,
                            "prompt_source": profile_path,
                            "status": "approved",
                            "review": {"ai": {"status": "pending", "note": "", "reviewed_at": ""}, "human": {"status": "approved", "note": "角色档案已登记", "reviewed_at": ""}},
                            "details": ["人物身份、性格、关系、表演习惯和动作资产的文字源"],
                            "usage_context": "角色文字设定｜修改后需重审下游分镜、表演、提示词与资产调用",
                            "dependencies": [],
                        }
                    )
            outputs = asset.get("output_paths", [])
            if asset.get("output_path"):
                outputs = [asset["output_path"]]
            for index, output_path in enumerate(outputs if isinstance(outputs, list) else [], start=1):
                relative = str(output_path)
                file_path = project_dir / relative
                stem = file_path.stem
                variant = str(asset.get("variant") or "基础")
                look_count = len([item for item in asset.get("look_assets", []) if isinstance(item, dict)])
                state_count = len([item for item in asset.get("state_variants", []) if isinstance(item, dict)])
                if asset.get("variant"):
                    pass
                elif asset_type == "character" and 1 < index <= 1 + look_count:
                    variant = "本片造型"
                elif state_count and index > len(outputs) - state_count:
                    variant = "雨湿状态" if asset_type == "character" else "状态变体"
                elif asset_type == "scene" and index == 1:
                    variant = "场景母图"
                elif asset_type == "scene" and index == 2:
                    variant = "全场空间母图"
                elif asset_type == "scene" and index == 3:
                    variant = "摄影覆盖六宫格"
                elif "nine-grid" in stem or "nine_grid" in stem:
                    variant = "旧版九宫格"
                elif "camera-coverage" in stem:
                    variant = "摄影覆盖六宫格"
                elif "spatial-master-wide" in stem:
                    variant = "全场空间母图"
                elif "master" in stem:
                    variant = "母场景"
                elif asset_type == "composition":
                    variant = "组合关键帧"
                elif asset_type == "character" and ("look" in str(asset.get("asset_id") or "").lower() or "装造" in str(asset.get("name") or "")):
                    variant = "装造四视图"
                elif asset_type == "character":
                    variant = "身份肖像板"
                output_statuses = asset.get("output_statuses", {})
                status = output_statuses.get(relative, asset.get("status", "planned")) if isinstance(output_statuses, dict) else asset.get("status", "planned")
                prompt_text, prompt_source = asset_prompt_data(project_dir, asset, relative)
                render_item = find_render_manifest_item(render_manifest or {}, str(asset.get("asset_id") or ""), relative)
                results.append(
                    {
                        "id": f"{asset.get('asset_id', asset_type)}:{index}:{stem}",
                        "asset_id": asset.get("asset_id", ""),
                        "name": asset.get("name", stem),
                        # This mirrors the actual Finder filename (without its
                        # suffix).  It is the name that should accompany a
                        # real @图片N / @视频N reference in a final prompt.
                        "reference_name": stem,
                        "type": asset_type,
                        "type_label": type_label,
                        "variant": variant,
                        "path": relative,
                        "media_url": media_url(project_name, relative) if file_path.exists() else "",
                        "media_exists": file_path.exists(),
                        "prompt": prompt_text,
                        "prompt_source": prompt_source,
                        "status": status,
                        "review": normalized_asset_review(render_item),
                        "review_history": list((render_item or {}).get("review_history") or [])[-8:],
                        # Older workbench removals recorded the archive action in
                        # review_note but predate the explicit visibility flag.
                        # Keep those withdrawn assets out of the production grid too.
                        "hidden_from_library": bool((render_item or {}).get("hidden_from_library"))
                        or str((render_item or {}).get("review_note") or "").startswith("当前图片已从造梦舱移除"),
                        "details": asset_details(asset, include_status_reason=status != "approved"),
                        "usage_context": asset_usage_context(asset_type, asset, relative),
                        "dependencies": asset.get("dependencies", []),
                        "reference_profile": asset.get("reference_profile", ""),
                        "reference_evidence": asset.get("reference_evidence", ""),
                    }
                )
    return results + flatten_voice_assets(project_dir)


def inherited_series_assets(manifest: dict) -> list[dict]:
    """Expose approved sibling assets as read-only references in the current episode."""
    config = manifest.get("asset_inheritance") if isinstance(manifest.get("asset_inheritance"), dict) else {}
    source_key = str(config.get("project_key") or "").strip()
    selected_ids = {str(value).strip() for value in config.get("asset_ids", []) if str(value).strip()}
    if not source_key or not selected_ids:
        return []
    try:
        source_dir = resolve_work_project(source_key)
    except ValueError:
        return []
    library = read_json_if_exists(source_dir / "01_assets" / "asset_library_manifest.json", {})
    render_manifest = read_json_if_exists(source_dir / "01_assets" / "render_manifest.json", {})
    inherited: list[dict] = []
    for asset in flatten_assets(source_key, source_dir, library if isinstance(library, dict) else {}, render_manifest if isinstance(render_manifest, dict) else {}):
        if str(asset.get("asset_id") or "") not in selected_ids:
            continue
        if not asset.get("is_text_asset") and str(asset.get("status") or "") != "approved":
            continue
        item = dict(asset)
        item["id"] = f"inherited:{source_key}:{asset.get('id')}"
        item["read_only"] = True
        item["origin_scope"] = "series"
        item["source_project_key"] = source_key
        item["source_asset_id"] = asset.get("id")
        item["usage_context"] = "系列复用（只读）｜" + str(asset.get("usage_context") or "沿用已批准的角色、场景或道具锚点")
        inherited.append(item)
    return inherited


def project_relative_file(project_dir: Path, raw_path: object) -> tuple[str, Path | None]:
    """Resolve a manifest-declared file while keeping it inside its project."""
    relative = str(raw_path or "").strip().replace("\\", "/")
    if not relative:
        return "", None
    candidate = (project_dir / relative).resolve()
    try:
        candidate.relative_to(project_dir.resolve())
    except ValueError:
        return "", None
    return candidate.relative_to(project_dir).as_posix(), candidate


def _storyboard_table_cells(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return []
    return [cell.strip() for cell in stripped[1:-1].split("|")]


def _storyboard_cell_text(value: str) -> str:
    text = value.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    text = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", text)
    return text.replace("`", "").strip()


def parse_storyboard_markdown_shot_plan(content: str) -> list[dict]:
    """Read the canonical executable-shot table without inventing missing fields."""
    lines = content.splitlines()
    header_index = next(
        (
            index
            for index, line in enumerate(lines)
            if (cells := _storyboard_table_cells(line))
            and len(cells) >= 7
            and cells[0] == "镜号"
            and cells[1] == "时长"
        ),
        None,
    )
    if header_index is None:
        return []

    shots: list[dict] = []
    for line in lines[header_index + 2 :]:
        cells = _storyboard_table_cells(line)
        if not cells:
            break
        if len(cells) < 7:
            continue
        shot_id = _storyboard_cell_text(cells[0]).upper()
        match = re.fullmatch(r"S(\d{1,3})", shot_id)
        if not match:
            continue
        if len(cells) == 7:
            purpose, camera, performance, sound, assets = map(_storyboard_cell_text, cells[2:7])
            composition = purpose
        else:
            purpose = _storyboard_cell_text(cells[2])
            composition = _storyboard_cell_text(cells[3])
            camera = _storyboard_cell_text(cells[4])
            performance = _storyboard_cell_text(cells[5])
            sound = _storyboard_cell_text(cells[6])
            assets = _storyboard_cell_text(cells[7])
        shots.append({
            "shot_number": int(match.group(1)),
            "shot_id": shot_id,
            "duration_note": _storyboard_cell_text(cells[1]),
            "shot_purpose": purpose,
            "composition": composition,
            "camera": camera,
            "performance": performance,
            "sound_design": sound,
            "asset_references": assets,
        })
    return shots


def project_stage_documents(project_dir: Path, manifest: dict) -> list[dict]:
    """Expose the project's real approved creative records in the workbench."""
    review_gates = manifest.get("review_gates") if isinstance(manifest.get("review_gates"), dict) else {}
    stage_outputs = manifest.get("stage_outputs") if isinstance(manifest.get("stage_outputs"), dict) else {}
    development_gate = review_gates.get("development_packet", {}) if isinstance(review_gates.get("development_packet"), dict) else {}
    declared_records = manifest.get("workbench_records") if isinstance(manifest.get("workbench_records"), list) else []
    declared_candidates = [
        (
            str(record.get("record_id") or "record"),
            str(record.get("label") or "项目资料"),
            str(record.get("description") or "已确认的项目资料"),
            record.get("path"),
        )
        for record in declared_records
        if isinstance(record, dict)
    ]
    manifests = manifest.get("manifests") if isinstance(manifest.get("manifests"), dict) else {}
    hierarchy_path = str(manifests.get("story_hierarchy") or "").strip()
    hierarchy = read_json_if_exists(project_dir / hierarchy_path, {}) if hierarchy_path else {}
    series_contract = hierarchy.get("series") if isinstance(hierarchy.get("series"), dict) else {}
    hierarchy_episodes = hierarchy.get("episodes") if isinstance(hierarchy.get("episodes"), list) else []
    current_episode_id = str(hierarchy.get("current_episode_id") or "")
    current_episode = next(
        (
            episode
            for episode in hierarchy_episodes
            if isinstance(episode, dict) and str(episode.get("episode_id") or "") == current_episode_id
        ),
        {},
    )
    hierarchy_candidates = []
    hierarchy_reviews: dict[str, dict] = {}
    if series_contract and current_episode:
        hierarchy_candidates = [
            ("series_bible", "系列圣经", "世界规则、人物总弧与全系列约束", series_contract.get("series_bible_path")),
            ("master_outline", "系列总大纲", "全系列主线、分集地图、伏笔回收与最终方向", series_contract.get("master_outline_path")),
            ("episode_map", "分集地图", "各集职责、主线推进、揭示与结尾钩子", series_contract.get("episode_map_path")),
            ("episode_outline", "当前集大纲", "本集目标、冲突、转折、揭示、声音职责与结尾钩子", current_episode.get("outline_path")),
            ("literary_script", "当前集文学剧本", "在集大纲通过后形成的场景与对白文本", current_episode.get("literary_script_path")),
        ]
        series_review = series_contract.get("review") if isinstance(series_contract.get("review"), dict) else {}
        outline_review = current_episode.get("outline_review") if isinstance(current_episode.get("outline_review"), dict) else {}
        script_review = current_episode.get("literary_script_review") if isinstance(current_episode.get("literary_script_review"), dict) else {}
        hierarchy_reviews = {
            "series_bible": series_review,
            "master_outline": series_review,
            "episode_map": series_review,
            "episode_outline": outline_review,
            "literary_script": script_review,
        }
    # Explicit records opt a project into strict, manifest-driven discovery.
    # Older projects may have stage_outputs but still rely on the original two
    # workbench cards, including an intentionally empty outline placeholder.
    strict_candidates = declared_candidates or hierarchy_candidates
    legacy = not strict_candidates
    candidates = strict_candidates or (
        [
            ("configuration", "项目配置", "类型、目标受众、时长与生产边界", "00_script/project_configuration_draft.md"),
            ("world", "世界观与规则", "已确认的世界规则、异常边界与叙事约束", "00_script/world_bible_draft.md"),
            ("outline", "完整故事级大纲", "主线、情绪转折与信息揭示顺序", "00_script/master_story_outline_draft.md"),
            ("characters", "人物小传与动作", "人物目标、关系、行为与可表演性", "00_script/character_bible_draft.md"),
            ("look_sound", "服化道与视听基线", "角色造型、色彩、声音和美术方向", "00_script/look_sound_and_art_bible_draft.md"),
            ("development", "前期创作包", "上述创作资料的阶段收束与审核记录", stage_outputs.get("development_packet")),
        ]
        if not legacy
        else [
            ("configuration", "项目配置", "类型、导演视角、视觉基线与时长规则", "00_script/project_configuration_draft.md"),
            ("outline", "故事大纲", "叙事段落、情绪转折与信息顺序", "00_script/beat_breakdown.md"),
        ]
    )
    documents: list[dict] = []
    seen_paths: set[str] = set()
    for doc_id, label, description, raw_path in candidates:
        relative, candidate = project_relative_file(project_dir, raw_path)
        if not relative or relative in seen_paths:
            continue
        # Old demo projects keep their empty cards. Manifest-driven projects
        # only show real records, never a guessed file from another project.
        if not legacy and (candidate is None or not candidate.is_file()):
            continue
        seen_paths.add(relative)
        documents.append({
            "id": doc_id,
            "label": label,
            "description": description,
            "path": relative,
            "content": read_text_if_exists(candidate) if candidate else "",
            "review": hierarchy_reviews.get(doc_id, development_gate),
        })
    return documents


def project_stage_summary(project_dir: Path, manifest: dict, script_path: str, storyboard_path: str) -> list[dict]:
    """Expose one truthful overview row per major production stage."""
    gates = manifest.get("review_gates") if isinstance(manifest.get("review_gates"), dict) else {}
    stage_outputs = manifest.get("stage_outputs") if isinstance(manifest.get("stage_outputs"), dict) else {}

    def gate_for(name: str) -> dict:
        value = gates.get(name, {})
        return value if isinstance(value, dict) else {}

    def exists(relative: str) -> bool:
        _relative, path = project_relative_file(project_dir, relative)
        return bool(path and path.is_file())

    rows = [
        ("development", "前期创作", "世界观、大纲、人物、风格与创作决策", "development_packet", "script", "outline", True),
        ("literary", "文学剧本", "场景、动作、台词与集内叙事", "literary_script_packet", "script", "full", exists(script_path)),
        ("directing", "导演分镜", "镜头、机位、调度、声音与连续性", "directing_packet", "script", "storyboard", exists(storyboard_path)),
        ("assets", "资产与提示词", "角色、装造、场景、道具和生成参考", "asset_generation_packet", "assets", "", True),
        ("video_prompt", "视频提示词", "按已批准分镜与真实资产责任编译 Seedance 2.0 指令", "video_prompt_packet", "videos", "", bool(stage_outputs.get("video_prompt_packet"))),
        ("audio_post", "声音后期", "按剧本、导演意图和真实成片节奏编排BGM、拟音、环境与特效", "audio_post_packet", "overview", "", exists("03_audio/audio_cue_sheet.json")),
        ("final_edit", "自动剪辑", "闭集选片、多轨混音、字幕、确定性渲染与媒体证据", "final_edit_packet", "overview", "", exists("05_runtime/edit_plan.json")),
    ]
    return [
        {
            "id": row_id,
            "label": label,
            "description": description,
            "review": gate_for(gate_name),
            "view": view,
            "tab": tab,
            "available": available,
        }
        for row_id, label, description, gate_name, view, tab, available in rows
    ]


def production_runtime_snapshot(project_dir: Path) -> dict:
    """Read the additive orchestrator sidecar without inferring approval."""
    if not production_state_path(project_dir).is_file():
        return {
            "available": False,
            "status": "not_initialized",
            "current_stage": "",
            "current_stage_status": "",
            "next_action": {},
            "pause": {"active": False},
            "human_attention": {"required": False},
            "external_calls_allowed": False,
            "paid_generation_allowed": False,
        }
    try:
        return production_public_status(load_production_run(project_dir, REPO_ROOT / "work"))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        return {
            "available": True,
            "status": "invalid",
            "current_stage": "",
            "current_stage_status": "",
            "next_action": {
                "action": "state_repair_required",
                "stage_id": "",
                "reason": str(exc),
                "external_execution": False,
            },
            "pause": {"active": False},
            "human_attention": {"required": True, "reason": str(exc)},
            "external_calls_allowed": False,
            "paid_generation_allowed": False,
        }


def project_snapshot(project_name: str) -> dict:
    project_dir = resolve_work_project(project_name)
    identity = workbench_project_identity(project_dir)
    runtime_dir = project_dir / "05_runtime"
    asset_dir = project_dir / "01_assets"
    manifest = read_json_if_exists(runtime_dir / "project_manifest.json", {})
    library = read_json_if_exists(asset_dir / "asset_library_manifest.json", {})
    render_manifest = read_json_if_exists(asset_dir / "render_manifest.json", {})
    prompt_spec = read_json_if_exists(runtime_dir / "prompt_spec.json", {})
    audio_cue_sheet = read_json_if_exists(project_dir / "03_audio" / "audio_cue_sheet.json", {})
    audio_manifest = read_json_if_exists(project_dir / "03_audio" / "audio_manifest.json", {})
    auto_edit_job = read_json_if_exists(runtime_dir / "auto_edit_job.json", {})
    edit_plan = read_json_if_exists(runtime_dir / "edit_plan.json", {})
    auto_edit_render_report = read_json_if_exists(runtime_dir / "auto_edit_render_report.json", {})
    video_manifest = read_json_if_exists(project_dir / "04_videos" / "video_manifest.json", {})
    if isinstance(video_manifest, dict) and isinstance(video_manifest.get("items"), list):
        for item in video_manifest["items"]:
            if not isinstance(item, dict):
                continue
            prompt_relative, prompt_file = project_relative_file(project_dir, item.get("prompt_source") or item.get("prompt_path") or "")
            item["prompt_source"] = prompt_relative or str(item.get("prompt_source") or "")
            item["prompt_content"] = read_text_if_exists(prompt_file) if prompt_file else ""
            item.setdefault("target_model", video_manifest.get("platform") or "Seedance 2.0")
            item.setdefault("creation_mode", "all_reference")
            item.setdefault("duration_source", "第二集导演分镜与提示词包")
            item.setdefault("internal_shot_count", len(re.findall(r"(?m)^镜头\d+：", item["prompt_content"])))
            item.setdefault("episode_id", str(manifest.get("episode_id") or "EP02"))
            item.setdefault("episode_name", str(manifest.get("episode_name") or manifest.get("project_name") or project_name))
            if not item.get("shot_ids"):
                shot_ids = [int(value) for value in re.findall(r"_S(\d{2,3})", str(item.get("prompt_source") or ""))]
                if len(shot_ids) == 2 and shot_ids[1] > shot_ids[0]:
                    shot_ids = list(range(shot_ids[0], shot_ids[1] + 1))
                item["shot_ids"] = [f"{value:02d}" for value in shot_ids]
    review_verdict = read_json_if_exists(runtime_dir / "review_verdict.json", {})
    rework_queue = read_json_if_exists(runtime_dir / "asset_rework_queue.json", {"version": "1.0", "items": []})
    project_decisions = read_json_if_exists(project_dir / "00_script" / "project_decisions.json", {"version": "1.0", "decisions": []})
    stage_outputs = manifest.get("stage_outputs") if isinstance(manifest.get("stage_outputs"), dict) else {}
    source_files = manifest.get("source_files") if isinstance(manifest.get("source_files"), dict) else {}
    script_relative, script_file = project_relative_file(
        project_dir,
        manifest.get("source_script_path") or stage_outputs.get("literary_script") or source_files.get("literary_script") or "00_script/script.md",
    )
    storyboard_relative, storyboard_file = project_relative_file(
        project_dir,
        stage_outputs.get("storyboard") or source_files.get("storyboard") or stage_outputs.get("directing_packet") or "02_shots/storyboard.md",
    )
    storyboard_content = read_text_if_exists(storyboard_file) if storyboard_file else ""
    storyboard_shot_plan = parse_storyboard_markdown_shot_plan(storyboard_content)
    prompt_shot_plan = prompt_spec.get("shot_plan", []) if isinstance(prompt_spec.get("shot_plan"), list) else []
    generation_shot_plan = prompt_shot_plan or [
        {
            **shot,
            "action": shot.get("shot_purpose", ""),
            "opening_state": "按正式分镜源文件与连续性计划执行",
            "end_state": shot.get("shot_purpose", ""),
        }
        for shot in storyboard_shot_plan
    ]
    if isinstance(rework_queue, dict) and isinstance(rework_queue.get("items"), list):
        for item in rework_queue["items"]:
            if not isinstance(item, dict):
                continue
            candidate_path = str(item.get("candidate_path") or "")
            if candidate_path and (project_dir / candidate_path).is_file():
                item["candidate_url"] = media_url(project_name, candidate_path)
    shot_dir = project_dir / "02_shots" / "shot_001"
    local_assets = flatten_assets(
        project_name,
        project_dir,
        library if isinstance(library, dict) else {},
        render_manifest if isinstance(render_manifest, dict) else {},
    )
    assets = inherited_series_assets(manifest if isinstance(manifest, dict) else {}) + local_assets
    if isinstance(video_manifest, dict) and isinstance(video_manifest.get("items"), list):
        for item in video_manifest["items"]:
            if not isinstance(item, dict):
                continue
            item["reference_asset_keys"] = resolve_video_reference_asset_keys(project_dir, item.get("image_refs"), assets)
    hierarchy = next(
        (item for item in discover_projects() if item.get("project_key") == project_name),
        workbench_project_hierarchy(project_dir, manifest if isinstance(manifest, dict) else {}),
    )
    return {
        "project_key": project_name,
        **identity,
        "hierarchy": {
            key: hierarchy.get(key)
            for key in ("series_id", "series_name", "episode_id", "episode_number", "episode_name", "episode_label", "hierarchy_source")
        },
        "project_name": library.get("project_name") or manifest.get("project_name") or project_name,
        "manifest": manifest,
        "assets": assets,
        "script": {
            "path": script_relative or "00_script/script.md",
            "content": read_text_if_exists(script_file) if script_file else "",
        },
        "script_documents": project_stage_documents(project_dir, manifest if isinstance(manifest, dict) else {}),
        "storyboard": {
            "path": storyboard_relative or "02_shots/storyboard.md",
            "content": storyboard_content,
            "shot_plan": storyboard_shot_plan,
            "shot_plan_source": "markdown_executable_table" if storyboard_content else "",
            "review": (manifest.get("review_gates") or {}).get("directing_packet", {}) if isinstance(manifest, dict) else {},
        },
        "stage_summary": project_stage_summary(
            project_dir,
            manifest if isinstance(manifest, dict) else {},
            script_relative,
            storyboard_relative,
        ),
        "project_decisions": project_decisions if isinstance(project_decisions, dict) else {"version": "1.0", "decisions": []},
        "scene_blocking_maps": load_scene_blocking_maps(
            project_dir,
            library if isinstance(library, dict) else {},
        ),
        "generation_unit": {
            "id": prompt_spec.get("generation_unit_id") or str(manifest.get("episode_id") or "unit_001"),
            "internal_shot_count": prompt_spec.get("internal_shot_count") or len(generation_shot_plan),
            "target_duration_sec": prompt_spec.get("target_duration_sec"),
            "duration_source": prompt_spec.get("duration_source", ""),
            "shot_plan_source": "prompt_spec" if prompt_shot_plan else "storyboard",
            "shot_plan": generation_shot_plan,
            "seedance_prompt": read_text_if_exists(shot_dir / "video_prompt_seedance.txt"),
            "first_frame_prompt": read_text_if_exists(shot_dir / "first_frame_prompt.txt"),
            "last_frame_prompt": read_text_if_exists(shot_dir / "last_frame_prompt.txt"),
            "brief": read_text_if_exists(shot_dir / "shot_brief.md"),
        },
        "video_manifest": video_manifest,
        "audio_post": {
            "cue_sheet_path": "03_audio/audio_cue_sheet.json",
            "cue_sheet": audio_cue_sheet,
            "audio_manifest_path": "03_audio/audio_manifest.json",
            "audio_manifest": audio_manifest,
            "auto_edit_job_path": "05_runtime/auto_edit_job.json",
            "auto_edit_job": auto_edit_job,
            "edit_plan_path": "05_runtime/edit_plan.json",
            "edit_plan": edit_plan,
            "render_report_path": "05_runtime/auto_edit_render_report.json",
            "render_report": auto_edit_render_report,
        },
        "media_library": flatten_media_library(project_name, project_dir, video_manifest if isinstance(video_manifest, dict) else {}),
        "review_verdict": review_verdict,
        "asset_rework_queue": rework_queue,
        "image_generation": image_generation_capability(project_dir),
        "provider_execution": public_execution_snapshot(project_dir),
        "production_runtime": production_runtime_snapshot(project_dir),
        "canvas_layout": load_canvas_layout(project_dir),
    }


def discover_projects() -> list[dict]:
    projects: list[dict] = []
    projects_root = REPO_ROOT / "work"
    if not projects_root.is_dir():
        return projects
    for project_dir in sorted(projects_root.iterdir()):
        manifest_path = project_dir / "05_runtime" / "project_manifest.json"
        if not project_dir.is_dir() or not manifest_path.exists():
            continue
        manifest = read_json_if_exists(manifest_path, {})
        identity = workbench_project_identity(project_dir)
        hierarchy = workbench_project_hierarchy(project_dir, manifest if isinstance(manifest, dict) else {})
        projects.append(
            {
                "project_key": project_dir.name,
                **identity,
                **hierarchy,
                "_explicit_series_id": str(manifest.get("series_id") or ""),
                "project_name": manifest.get("project_name") or project_dir.name,
                "current_stage": manifest.get("current_stage", ""),
                "status": manifest.get("status", ""),
            }
        )
    # A legacy first episode may predate series_id while a later episode has it.
    # Normalize siblings by their inferred series name in memory only, so the
    # frozen legacy manifest remains untouched.
    canonical_series_ids: dict[str, str] = {}
    for project in projects:
        group_key = str(project.get("series_name") or "").casefold()
        explicit = str(project.get("_explicit_series_id") or "")
        if explicit:
            canonical_series_ids[group_key] = explicit
        elif group_key not in canonical_series_ids:
            canonical_series_ids[group_key] = str(project.get("series_id") or "")
    for project in projects:
        group_key = str(project.get("series_name") or "").casefold()
        project["series_id"] = canonical_series_ids[group_key]
        project.pop("_explicit_series_id", None)
    return sorted(
        projects,
        key=lambda item: (
            str(item.get("series_name") or "").casefold(),
            item.get("episode_number") is None,
            item.get("episode_number") or 0,
            str(item.get("project_name") or "").casefold(),
        ),
    )


def write_task_file(task: dict) -> Path:
    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    task_id = task.get("task_id") or f"task_{uuid.uuid4().hex[:8]}"
    if not SAFE_ID_RE.fullmatch(str(task_id)):
        raise ValueError("task_id may contain only letters, digits, underscore and hyphen")
    task["task_id"] = task_id
    task_path = TASKS_DIR / f"{task_id}.json"
    try:
        with task_path.open("x", encoding="utf-8") as fh:
            fh.write(json.dumps(task, ensure_ascii=False, indent=2) + "\n")
    except FileExistsError as exc:
        raise ValueError(f"task_id already exists: {task_id}") from exc
    return task_path


def build_task(payload: dict) -> dict:
    validate_payload_object(payload)
    task = load_task_template()
    task["task_id"] = payload.get("task_id") or f"task_{uuid.uuid4().hex[:8]}"
    task["task_type"] = payload.get("task_type") or "script_to_shot_package"
    if task["task_type"] not in ALLOWED_TASK_TYPES:
        raise ValueError("unsupported task_type")
    task["status"] = "ready"
    task["project_name"] = bounded_text(payload.get("project_name") or "untitled_ai_video", "project_name", 120)
    task["workflow_mode"] = payload.get("workflow_mode") or task.get("workflow_mode") or "manual_render"
    if task["workflow_mode"] not in ALLOWED_WORKFLOW_MODES:
        raise ValueError("unsupported workflow_mode")
    task["entry_stage"] = payload.get("entry_stage") or task.get("entry_stage") or "auto"
    if task["entry_stage"] not in ALLOWED_ENTRY_STAGES:
        raise ValueError("unsupported entry_stage")
    task["sequence_state_mode"] = payload.get("sequence_state_mode") or task.get("sequence_state_mode") or "auto"
    if task["sequence_state_mode"] not in ALLOWED_SEQUENCE_STATE_MODES:
        raise ValueError("unsupported sequence_state_mode")
    task["render_strategy"] = payload.get("render_strategy") or task.get("render_strategy") or "auto"
    if task["render_strategy"] not in ALLOWED_RENDER_STRATEGIES:
        raise ValueError("unsupported render_strategy")
    source_script = payload.get("source_script_path") or ""
    task["source_script_path"] = str(ensure_workspace_path(source_script, must_exist=True)) if source_script else ""
    target_dir = payload.get("target_project_dir") or ""
    task["target_project_dir"] = str(ensure_project_output_path(target_dir)) if target_dir else ""
    task["shot_count_hint"] = int(payload.get("shot_count_hint") or 6)
    if not 1 <= task["shot_count_hint"] <= 100:
        raise ValueError("shot_count_hint must be between 1 and 100")
    task["needs_assets"] = bool(payload.get("needs_assets", True))
    task["needs_voice"] = bool(payload.get("needs_voice", False))
    task["target_models"] = payload.get("target_models") or ["seedance_2_0"]
    if not isinstance(task["target_models"], list) or not task["target_models"] or not set(task["target_models"]).issubset(ALLOWED_TARGET_MODELS):
        raise ValueError("target_models may contain only seedance_2_0 and kling")
    task["notes"] = bounded_text(payload.get("notes"), "notes", 4000)
    creative_context = task.get("creative_context", {})
    creative_context["platform"] = payload.get("platform") or "jimeng_seedance_2_0"
    creative_context["genre"] = payload.get("genre") or ""
    creative_context["audience"] = payload.get("audience") or ""
    creative_context["duration_seconds"] = payload.get("duration_seconds")
    creative_context["primary_goal"] = payload.get("primary_goal") or ""
    task["creative_context"] = creative_context
    return task


def run_mvp(task_path: Path) -> dict:
    return run_command([str(RUNNER_PATH), str(task_path)])


def run_command(cmd: list[str]) -> dict:
    try:
        result = subprocess.run(
            cmd,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "ok": False,
            "returncode": 124,
            "stdout": str(exc.stdout or "")[-MAX_SUBPROCESS_OUTPUT:],
            "stderr": "command timed out after 120 seconds",
        }
    return {
        "ok": result.returncode == 0,
        "returncode": result.returncode,
        "stdout": result.stdout[-MAX_SUBPROCESS_OUTPUT:],
        "stderr": result.stderr[-MAX_SUBPROCESS_OUTPUT:],
    }


class WorkflowHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, content: str, status: int = HTTPStatus.OK, content_type: str = "text/html; charset=utf-8") -> None:
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path) -> None:
        body = path.read_bytes()
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_download(self, path: Path) -> None:
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in {"/", "/canvas", "/create"}:
            index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
            self._send_text(index)
            return
        if path == "/evolution":
            evolution_page = (STATIC_DIR / "evolution.html").read_text(encoding="utf-8")
            self._send_text(evolution_page)
            return

        if path.startswith("/static/"):
            relative = Path(unquote(path.removeprefix("/static/")))
            static_path = (STATIC_DIR / relative).resolve()
            try:
                if not static_path.is_relative_to(STATIC_DIR.resolve()) or not static_path.is_file():
                    raise ValueError("static asset not found")
                self._send_file(static_path)
            except ValueError:
                self._send_text("Not found", status=HTTPStatus.NOT_FOUND, content_type="text/plain; charset=utf-8")
            return

        if path == "/api/task-template":
            self._send_json(load_task_template())
            return

        if path == "/api/projects":
            self._send_json({"ok": True, "projects": discover_projects()})
            return

        if path == "/api/evolution/status":
            try:
                self._send_json(governance_snapshot(REPO_ROOT))
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path.startswith("/api/projects/") and path.endswith("/snapshot"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/snapshot").strip("/"))
            try:
                self._send_json({"ok": True, "snapshot": project_snapshot(project_name)})
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path.startswith("/media/"):
            parts = unquote(path.removeprefix("/media/")).split("/", 1)
            if len(parts) != 2:
                self._send_text("Not found", status=HTTPStatus.NOT_FOUND, content_type="text/plain; charset=utf-8")
                return
            try:
                project_dir = resolve_work_project(parts[0])
                media_path = (project_dir / parts[1]).resolve()
                if not media_path.is_relative_to(project_dir) or not media_path.is_file():
                    raise ValueError("media not found")
                self._send_file(media_path)
            except ValueError:
                self._send_text("Not found", status=HTTPStatus.NOT_FOUND, content_type="text/plain; charset=utf-8")
            return

        if path.startswith("/exports/"):
            token = Path(unquote(path.removeprefix("/exports/"))).name
            archive_path = (EXPORTS_DIR / token).resolve()
            try:
                if not token.endswith(".zip") or not archive_path.is_relative_to(EXPORTS_DIR.resolve()) or not archive_path.is_file():
                    raise ValueError("export not found")
                self._send_download(archive_path)
            except ValueError:
                self._send_text("Not found", status=HTTPStatus.NOT_FOUND, content_type="text/plain; charset=utf-8")
            return

        self._send_text("Not found", status=HTTPStatus.NOT_FOUND, content_type="text/plain; charset=utf-8")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if not request_origin_allowed(
            self.headers.get("Origin"),
            self.headers.get("Sec-Fetch-Site"),
            self.headers.get("Host"),
        ):
            self._send_json({"ok": False, "error": "cross_origin_request_blocked"}, status=HTTPStatus.FORBIDDEN)
            return
        if path.startswith("/api/projects/") and path.endswith("/voices/import-reference"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/voices/import-reference").strip("/"))
            try:
                content_length = validate_content_length(self.headers.get("Content-Length", "0"), maximum=MAX_AUDIO_UPLOAD_BYTES)
                raw = self.rfile.read(content_length) if content_length else b""
                original_filename, audio_data, fields = parse_multipart_file(
                    self.headers.get("Content-Type", ""),
                    raw,
                    required_field="voice_id",
                    default_name="voice-reference",
                )
                result = import_voice_reference_audio(
                    project_name,
                    fields.get("voice_id"),
                    original_filename,
                    audio_data,
                    fields.get("reference_dimensions"),
                )
            except OverflowError:
                self._send_json({"ok": False, "error": "audio_too_large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                return
            except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/assets/import"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/assets/import").strip("/"))
            try:
                content_length = validate_content_length(self.headers.get("Content-Length", "0"), maximum=MAX_UPLOAD_BYTES)
                raw = self.rfile.read(content_length) if content_length else b""
                asset_key, original_filename, image_data, fields = parse_multipart_upload(self.headers.get("Content-Type", ""), raw)
                result = import_asset_media(
                    project_name,
                    asset_key,
                    original_filename,
                    image_data,
                    external_ai_reviewed=fields.get("external_ai_reviewed") == "true",
                )
            except OverflowError:
                self._send_json({"ok": False, "error": "image_too_large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                return
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/videos/import"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/videos/import").strip("/"))
            try:
                content_length = validate_content_length(self.headers.get("Content-Length", "0"), maximum=MAX_VIDEO_UPLOAD_BYTES)
                raw = self.rfile.read(content_length) if content_length else b""
                original_filename, video_data, fields = parse_multipart_file(
                    self.headers.get("Content-Type", ""),
                    raw,
                    required_field="unit_id",
                    default_name="imported-video.mp4",
                )
                result = import_video_media(project_name, fields.get("unit_id"), original_filename, video_data)
            except OverflowError:
                self._send_json({"ok": False, "error": "video_too_large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                return
            except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        try:
            content_length = validate_content_length(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(content_length) if content_length else b"{}"
            payload = validate_payload_object(json.loads(raw.decode("utf-8")))
        except OverflowError:
            self._send_json({"ok": False, "error": "request_too_large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
        except Exception as exc:
            self._send_json({"ok": False, "error": f"bad_json: {exc}"}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/system/health-check":
            report = run_system_health(REPO_ROOT, include_regressions=True)
            self._send_json({"ok": True, "report": report, "markdown": render_health_markdown(report)})
            return

        if path == "/api/system/zero-cost-executor-check":
            try:
                scenario = bounded_text(payload.get("scenario") or "success", "scenario", 24)
                if scenario not in {"success", "fail_once", "timeout"}:
                    raise ValueError("unsupported zero-cost scenario")
                output_dir = (
                    REPO_ROOT
                    / ".tmp"
                    / "zero_cost_acceptance"
                    / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
                )
                report = run_zero_cost_pipeline_acceptance(output_dir, scenario=scenario)
                final_state = (
                    "已生成本地结构模拟 MP4，等待人工观看"
                    if report.get("final_human_review") == "waiting_human"
                    else f"按预期停在 {report.get('run_status')}"
                )
                markdown = "\n".join([
                    "# 零成本自动成片演练",
                    "",
                    f"- 结果：{final_state}",
                    f"- 场景：`{scenario}`",
                    f"- 真实供应商调用：`{report.get('provider_calls', 0)}`",
                    f"- 本地假供应商调用：`{report.get('simulation_adapter_calls', 0)}`",
                    f"- 产生费用：`{str(bool(report.get('paid_operations_executed'))).lower()}`",
                    f"- 自动发布：`{str(bool(report.get('publication_allowed'))).lower()}`",
                    f"- 队列 tick：`{report.get('tick_count', 0)}`",
                    f"- 成片：`{report.get('output_path') or '未到达成片阶段'}`",
                    f"- 证据目录：`{output_dir}`",
                    "",
                    "> 这是结构、状态机和本地渲染验证，不代表真实生成模型质量，也不授予创意或人工批准。",
                ])
            except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({
                "ok": True,
                "report": report,
                "output_dir": str(output_dir),
                "markdown": markdown,
            })
            return

        if path == "/api/system/shutdown":
            self._send_json({"ok": True, "status": "shutting_down"})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return

        if path.startswith("/api/projects/") and path.endswith("/canvas-layout"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/canvas-layout").strip("/"))
            try:
                layout = save_canvas_layout(project_name, payload)
            except RuntimeError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.CONFLICT)
                return
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "canvas_layout": layout})
            return

        if path.startswith("/api/projects/") and path.endswith("/production/pause"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/production/pause").strip("/"))
            try:
                project_dir = resolve_work_project(project_name)
                reason = bounded_text(payload.get("reason"), "reason", 1000)
                actor = bounded_text(payload.get("actor") or "workbench_user", "actor", 128)
                if not reason:
                    raise ValueError("reason is required")
                state = pause_production_run(project_dir, REPO_ROOT / "work", reason=reason, actor=actor)
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "production_runtime": production_public_status(state)})
            return

        if path.startswith("/api/projects/") and path.endswith("/production/resume"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/production/resume").strip("/"))
            try:
                project_dir = resolve_work_project(project_name)
                actor = bounded_text(payload.get("actor") or "workbench_user", "actor", 128)
                state = resume_production_run(project_dir, REPO_ROOT / "work", actor=actor)
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "production_runtime": production_public_status(state)})
            return

        if path.startswith("/api/projects/") and path.endswith("/automation/prepare"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/automation/prepare").strip("/"))
            try:
                project_dir = resolve_work_project(project_name)
                mode = bounded_text(payload.get("mode") or "real", "mode", 24)
                actor = bounded_text(payload.get("actor") or "workbench_user", "actor", 128)
                queue = prepare_execution_queue(project_dir, actor=actor, mode=mode)
                snapshot = public_execution_snapshot(project_dir)
            except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({
                "ok": True,
                "provider_calls": 0,
                "paid_operations_executed": False,
                "queue": queue,
                "provider_execution": snapshot,
            })
            return

        if path.startswith("/api/projects/") and path.endswith("/text"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/text").strip("/"))
            try:
                result = update_project_text(
                    project_name,
                    payload.get("relative_path"),
                    payload.get("content"),
                    payload.get("expected_content"),
                )
            except RuntimeError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.CONFLICT)
                return
            except (ValueError, OSError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/storyboard"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/storyboard").strip("/"))
            try:
                result = update_storyboard(project_name, payload)
            except RuntimeError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.CONFLICT)
                return
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/decisions/select"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/decisions/select").strip("/"))
            try:
                result = update_project_decision(project_name, payload)
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/assets/export"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/assets/export").strip("/"))
            try:
                result = export_asset_media(project_name, payload.get("asset_keys"))
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/prompt-references"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/prompt-references").strip("/"))
            try:
                result = stage_prompt_references(project_name, payload.get("asset_keys"), payload.get("unit_id"))
            except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/assets/rework/start"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/assets/rework/start").strip("/"))
            try:
                task_id = bounded_text(payload.get("task_id"), "task_id", 128)
                project_dir = resolve_work_project(project_name)
                update_rework_task(
                    project_dir,
                    task_id,
                    cost_authorization_id=bounded_text(payload.get("authorization_id"), "authorization_id", 160),
                )
                result = schedule_rework_generation(project_name, task_id, force=True)
            except PermissionError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                return
            except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "task": result})
            return

        if path.startswith("/api/projects/") and path.endswith("/assets/generate/start"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/assets/generate/start").strip("/"))
            try:
                result = queue_initial_asset_generation(
                    project_name,
                    payload.get("asset_key"),
                    payload.get("authorization_id"),
                )
            except PermissionError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                return
            except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "task": result})
            return

        if path.startswith("/api/projects/") and path.endswith("/assets/reveal"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/assets/reveal").strip("/"))
            try:
                result = reveal_asset_media(project_name, payload.get("asset_key"), payload.get("candidate_path"))
            except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/media/reveal"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/media/reveal").strip("/"))
            try:
                result = reveal_project_media(project_name, payload.get("relative_path"))
            except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/assets/review"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/assets/review").strip("/"))
            try:
                result = review_asset_media(project_name, payload.get("asset_key"), payload.get("decision"), payload.get("note"))
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/voices/review"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/voices/review").strip("/"))
            try:
                result = review_voice_asset(project_name, payload.get("voice_id"), payload.get("decision"), payload.get("note"))
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/assets/ai-review"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/assets/ai-review").strip("/"))
            try:
                result = ai_review_asset_media(project_name, payload.get("asset_key"))
            except subprocess.TimeoutExpired:
                self._send_json({"ok": False, "error": "AI审核响应超时，请稍后重试"}, status=HTTPStatus.GATEWAY_TIMEOUT)
                return
            except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/assets/delete"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/assets/delete").strip("/"))
            try:
                result = remove_asset_media(project_name, payload.get("asset_key"))
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/projects/") and path.endswith("/ai-director/discuss"):
            project_name = unquote(path.removeprefix("/api/projects/").removesuffix("/ai-director/discuss").strip("/"))
            try:
                result = ai_director_discussion(project_name, payload)
            except subprocess.TimeoutExpired:
                self._send_json({"ok": False, "error": "AI导演响应超时"}, status=HTTPStatus.GATEWAY_TIMEOUT)
                return
            except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "response": result})
            return

        if path == "/api/tasks/init":
            try:
                task = build_task(payload)
            except (TypeError, ValueError) as exc:
                self._send_json({"ok": False, "error": f"invalid_task: {exc}"}, status=HTTPStatus.BAD_REQUEST)
                return
            target_dir = task.get("target_project_dir", "")
            if not target_dir:
                self._send_json({"ok": False, "error": "target_project_dir is required"}, status=HTTPStatus.BAD_REQUEST)
                return

            task_path = write_task_file(task)
            run_result = run_mvp(task_path)
            status = HTTPStatus.OK if run_result["ok"] else HTTPStatus.BAD_REQUEST
            self._send_json(
                {
                    "ok": run_result["ok"],
                    "task_json_path": str(task_path),
                    "target_project_dir": target_dir,
                    "stdout": run_result["stdout"],
                    "stderr": run_result["stderr"],
                },
                status=status,
            )
            return

        if path == "/api/review/prepare":
            project_dir = payload.get("project_dir") or ""
            packet_type = payload.get("packet_type") or ""
            if not project_dir or packet_type not in ALLOWED_PACKET_TYPES:
                self._send_json({"ok": False, "error": "project_dir and packet_type are required"}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                safe_project = ensure_workspace_path(project_dir, must_exist=True)
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            run_result = run_command([str(REVIEW_PREP_PATH), str(safe_project), packet_type])
            status = HTTPStatus.OK if run_result["ok"] else HTTPStatus.BAD_REQUEST
            self._send_json(run_result, status=status)
            return

        if path == "/api/review/run":
            project_dir = payload.get("project_dir") or ""
            packet_type = payload.get("packet_type") or ""
            if not project_dir:
                self._send_json({"ok": False, "error": "project_dir is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                safe_project = ensure_workspace_path(project_dir, must_exist=True)
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            if packet_type and packet_type not in ALLOWED_PACKET_TYPES:
                self._send_json({"ok": False, "error": "unsupported packet_type"}, status=HTTPStatus.BAD_REQUEST)
                return
            cmd = [str(REVIEW_RUN_PATH), str(safe_project)]
            if packet_type:
                cmd.extend(["--packet-type", packet_type])
            run_result = run_command(cmd)
            status = HTTPStatus.OK if run_result["ok"] else HTTPStatus.BAD_REQUEST
            self._send_json(run_result, status=status)
            return

        if path == "/api/evolution/digest":
            try:
                cmd = build_evolution_command(payload)
            except PermissionError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                return
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            run_result = run_command(cmd)
            status = HTTPStatus.OK if run_result["ok"] else HTTPStatus.BAD_REQUEST
            self._send_json(run_result, status=status)
            return

        if path == "/api/evolution/candidates":
            try:
                candidate = register_evolution_candidate(REPO_ROOT, payload)
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "candidate": candidate}, status=HTTPStatus.CREATED)
            return

        if path == "/api/evolution/decisions":
            try:
                decision = record_evolution_decision(
                    REPO_ROOT,
                    bounded_text(payload.get("candidate_id"), "candidate_id", 64),
                    bounded_text(payload.get("decision"), "decision", 32),
                    actor="user",
                    note=bounded_text(payload.get("note"), "note", 2000),
                    evidence="zaomeng_workbench_explicit_action",
                    candidate_revision=bounded_text(
                        payload.get("candidate_revision_sha256") or "",
                        "candidate_revision_sha256",
                        64,
                    ),
                    evidence_bundle=bounded_text(
                        payload.get("evidence_bundle_sha256") or "",
                        "evidence_bundle_sha256",
                        64,
                    ),
                )
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "decision": decision}, status=HTTPStatus.CREATED)
            return

        self._send_json({"ok": False, "error": "not_found"}, status=HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), WorkflowHandler)
    print(f"Workflow MVP listening on http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
