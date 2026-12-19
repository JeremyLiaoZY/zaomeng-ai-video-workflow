"""Explicit authorization gate for paid provider operations.

Having an API key on the machine is capability discovery, not permission to
spend money.  A paid image call is allowed only when both the process-level
kill switch and a project-scoped authorization record are present.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


PAID_IMAGE_ENV = "ZAOMENGCANG_ENABLE_PAID_IMAGE_GENERATION"
AUTHORIZATION_RELATIVE_PATH = Path("05_runtime/cost_authorization.json")
ALLOWED_IMAGE_MODELS = {"gpt-image-2"}
PAID_PROVIDER_ENV = "ZAOMENGCANG_ENABLE_PAID_PROVIDER_EXECUTION"
PROVIDER_AUTHORIZATION_RELATIVE_PATH = Path("05_runtime/provider_cost_authorization.json")
ALLOWED_PROVIDER_OPERATIONS = {
    "image_generation",
    "video_generation",
    "audio_generation",
    "llm_generation",
}


def _strict_int(value: object) -> int:
    """Return value only when it is a real integer, else 0.

    Authorization limits must fail closed on malformed records. Plain
    int() coercion does the opposite: JSON true becomes 1 because bool
    is an int subclass, 3.9 is truncated to 3, and the string "2"
    becomes 2, so a record that was never written as a valid grant
    could still authorize paid work.
    """

    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return value


def _read_authorization(project_dir: Path) -> dict[str, Any]:
    path = project_dir / AUTHORIZATION_RELATIVE_PATH
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as exc:
        raise ValueError(f"费用授权文件无效：{path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"费用授权文件必须是 JSON 对象：{path}")
    return value


def paid_image_authorization_status(
    project_dir: Path,
    *,
    model: str,
    authorization_id: str = "",
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    env = os.environ if environ is None else environ
    global_enabled = str(env.get(PAID_IMAGE_ENV) or "").strip() == "1"
    record = _read_authorization(project_dir)
    reasons: list[str] = []
    if not global_enabled:
        reasons.append(f"未开启全局费用开关 {PAID_IMAGE_ENV}=1")
    if record.get("status") != "approved":
        reasons.append("项目没有 approved 状态的费用授权")
    if record.get("operation") != "image_generation":
        reasons.append("项目授权不适用于图片生成")
    allowed_model = str(record.get("model") or "")
    if model not in ALLOWED_IMAGE_MODELS or allowed_model != model:
        reasons.append(f"项目授权未锁定当前模型 {model}")
    expected_id = str(record.get("authorization_id") or "").strip()
    if not expected_id or not authorization_id or expected_id != authorization_id:
        reasons.append("本次请求没有匹配项目费用授权编号")
    if not str(record.get("approved_by") or "").strip():
        reasons.append("项目授权缺少 approved_by")
    max_attempts = _strict_int(record.get("max_attempts"))
    if not 1 <= max_attempts <= 3:
        reasons.append("项目授权的 max_attempts 必须在 1 到 3 之间的整数")
    return {
        "allowed": not reasons,
        "global_enabled": global_enabled,
        "authorization_path": AUTHORIZATION_RELATIVE_PATH.as_posix(),
        "authorization_id": expected_id,
        "max_attempts": max_attempts,
        "model": model,
        "reasons": reasons,
    }


def require_paid_image_authorization(
    project_dir: Path,
    *,
    model: str,
    authorization_id: str,
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    status = paid_image_authorization_status(
        project_dir,
        model=model,
        authorization_id=authorization_id,
        environ=environ,
    )
    if not status["allowed"]:
        raise PermissionError("真实生图已锁定：" + "；".join(status["reasons"]))
    return status


def _read_provider_authorization(project_dir: Path) -> dict[str, Any]:
    path = project_dir / PROVIDER_AUTHORIZATION_RELATIVE_PATH
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as exc:
        raise ValueError(f"供应商费用授权文件无效：{path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"供应商费用授权文件必须是 JSON 对象：{path}")
    return value


def _parse_authorization_time(value: object) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def paid_provider_authorization_status(
    project_dir: Path,
    *,
    operation: str,
    provider_id: str,
    authorization_id: str = "",
    requested_jobs: int = 1,
    requested_attempts: int = 1,
    environ: Mapping[str, str] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Check a project-scoped grant for any real paid provider operation."""

    env = os.environ if environ is None else environ
    global_enabled = str(env.get(PAID_PROVIDER_ENV) or "").strip() == "1"
    record = _read_provider_authorization(project_dir)
    reasons: list[str] = []
    operation_text = str(operation or "").strip()
    provider_text = str(provider_id or "").strip()
    expected_id = str(record.get("authorization_id") or "").strip()
    if not global_enabled:
        reasons.append(f"未开启全局供应商费用开关 {PAID_PROVIDER_ENV}=1")
    if operation_text not in ALLOWED_PROVIDER_OPERATIONS:
        reasons.append(f"不支持的付费操作类型 {operation_text or 'missing'}")
    if record.get("status") != "approved":
        reasons.append("项目没有 approved 状态的供应商费用授权")
    if not expected_id or not authorization_id or expected_id != authorization_id:
        reasons.append("本次请求没有匹配项目供应商费用授权编号")
    if not str(record.get("approved_by") or "").strip():
        reasons.append("项目供应商费用授权缺少 approved_by")
    valid_until = _parse_authorization_time(record.get("valid_until"))
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if valid_until is None:
        reasons.append("项目供应商费用授权缺少有效 valid_until")
    elif valid_until <= current:
        reasons.append("项目供应商费用授权已过期")
    grants = record.get("grants")
    if not isinstance(grants, list):
        grants = []
    grant = next(
        (
            item
            for item in grants
            if isinstance(item, dict)
            and item.get("operation") == operation_text
            and item.get("provider_id") == provider_text
        ),
        None,
    )
    if grant is None:
        reasons.append(f"项目授权未包含 {provider_text or 'missing'} / {operation_text or 'missing'}")
        grant = {}
    max_jobs = _strict_int(grant.get("max_jobs"))
    max_attempts = _strict_int(grant.get("max_attempts"))
    # The requested counts get the same treatment: True or 1.5 is not a
    # job count, and comparing them against the limit used to pass.
    jobs_requested = _strict_int(requested_jobs)
    attempts_requested = _strict_int(requested_attempts)
    if not 1 <= max_jobs <= 100:
        reasons.append("供应商授权的 max_jobs 必须在 1 到 100 之间的整数")
    elif not 1 <= jobs_requested <= max_jobs:
        reasons.append(f"本次任务数 {requested_jobs} 超出授权上限 {max_jobs}")
    if not 1 <= max_attempts <= 3:
        reasons.append("供应商授权的 max_attempts 必须在 1 到 3 之间的整数")
    elif not 1 <= attempts_requested <= max_attempts:
        reasons.append(f"本次尝试次数 {requested_attempts} 超出授权上限 {max_attempts}")
    return {
        "allowed": not reasons,
        "global_enabled": global_enabled,
        "authorization_path": PROVIDER_AUTHORIZATION_RELATIVE_PATH.as_posix(),
        "authorization_id": expected_id,
        "operation": operation_text,
        "provider_id": provider_text,
        "max_jobs": max_jobs,
        "max_attempts": max_attempts,
        "valid_until": str(record.get("valid_until") or ""),
        "reasons": reasons,
    }


def require_paid_provider_authorization(
    project_dir: Path,
    *,
    operation: str,
    provider_id: str,
    authorization_id: str,
    requested_jobs: int = 1,
    requested_attempts: int = 1,
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    status = paid_provider_authorization_status(
        project_dir,
        operation=operation,
        provider_id=provider_id,
        authorization_id=authorization_id,
        requested_jobs=requested_jobs,
        requested_attempts=requested_attempts,
        environ=environ,
    )
    if not status["allowed"]:
        raise PermissionError("真实供应商调用已锁定：" + "；".join(status["reasons"]))
    return status
