"""Read-only system health checks for the managed Zaomengcang route."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from agent_runtime.cost_authorization import paid_image_authorization_status
from agent_runtime.managed_regression import run_managed_regressions
from agent_runtime.skill_router import CANONICAL_STAGE_ORDER, build_skill_route


HEALTH_VERSION = "system-health-v1"


def _finding(check_id: str, label: str, status: str, detail: str, action: str = "") -> dict[str, str]:
    return {
        "check_id": check_id,
        "label": label,
        "status": status,
        "detail": detail,
        "action": action,
    }


def _current_brain(repo_root: Path) -> tuple[str, Path] | None:
    text = (repo_root / "AGENTS.md").read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"prompts/knowledge_(v\d+(?:\.\d+)+)/", text)
    if not match:
        return None
    version = match.group(1)
    return version, repo_root / "prompts" / f"knowledge_{version}"


def _route_findings() -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    requests = (
        {"input_type": "no_idea", "content_mode": "narrative", "execution_mode": "simulation"},
        {"input_type": "product_brand", "content_mode": "ecommerce_ugc", "execution_mode": "simulation"},
        {"input_type": "animation_concept", "content_mode": "animation", "execution_mode": "simulation"},
    )
    for request in requests:
        route = build_skill_route(request)
        stages = tuple(stage["stage_id"] for stage in route["stages"])
        status = "pass" if stages == CANONICAL_STAGE_ORDER else "fail"
        findings.append(
            _finding(
                f"route:{request['input_type']}",
                f"五阶段路由｜{request['input_type']}",
                status,
                " → ".join(stages),
                "修复 Skill Router 的阶段顺序。" if status == "fail" else "",
            )
        )
    return findings


def run_system_health(repo_root: Path, *, include_regressions: bool = True) -> dict[str, Any]:
    root = repo_root.resolve()
    findings: list[dict[str, str]] = []
    required = (
        "AGENTS.md",
        "Agent.md",
        "docs/智能体运行协议_v0.1.md",
        ".agents/skills/README.md",
        "agent_runtime/production_orchestrator.py",
        "agent_runtime/skill_router.py",
    )
    missing = [path for path in required if not (root / path).is_file()]
    findings.append(
        _finding(
            "repository_contract",
            "仓库契约",
            "fail" if missing else "pass",
            "缺少：" + "、".join(missing) if missing else "启动规则、协议、Skill 索引与托管编排器均存在。",
        )
    )
    brain = _current_brain(root)
    if brain is None:
        findings.append(_finding("current_brain", "当前主脑", "fail", "AGENTS.md 未声明当前 Knowledge 版本。"))
    else:
        version, knowledge_dir = brain
        files = sorted(knowledge_dir.glob("K*.txt"))
        status = "pass" if len(files) == 14 else "fail"
        findings.append(
            _finding("current_brain", "当前主脑", status, f"{version}，Knowledge 文件 {len(files)}/14。")
        )
    findings.extend(_route_findings())

    cost_status = paid_image_authorization_status(root, model="gpt-image-2")
    findings.append(
        _finding(
            "paid_generation_default_lock",
            "真实生图默认费用锁",
            "pass" if not cost_status["allowed"] else "fail",
            "未取得双重授权时禁止真实生图。" if not cost_status["allowed"] else "仓库根目录意外获得了付费授权。",
        )
    )

    legacy_review = (root / "scripts" / "run_packet_review_mvp.py").read_text(encoding="utf-8", errors="ignore")
    review_truth_split = (
        '"validation_pass"' in legacy_review
        and '"semantic_ai_review"' in legacy_review
        and 'packet_state["ai_review"] = "approved"' not in legacy_review
    )
    if review_truth_split:
        findings.append(
            _finding(
                "legacy_review_truth",
                "四包审核状态真实性",
                "pass",
                "确定性结构验证、独立语义 AI 审核与人工批准已分层；旧 ai_review 仅兼容读取。",
            )
        )
    else:
        findings.append(
            _finding(
                "legacy_review_truth",
                "遗留四包审核标记",
                "warning",
                "四包工具尚未完整分离 validation_pass、semantic_ai_review 与 human_review。",
                "禁止把确定性检查写成 AI 审核通过，并补齐三层门槛。",
            )
        )
    legacy_schema = (root / "agent_runtime" / "schemas" / "project_manifest.schema.json").read_text(
        encoding="utf-8", errors="ignore"
    )
    if "video_delivery_packet" in legacy_schema and "development_packet" not in legacy_schema:
        findings.append(
            _finding(
                "legacy_manifest_schema",
                "遗留 Manifest Schema",
                "warning",
                "旧 Schema 仍描述四包流程；托管路由使用独立 sidecar，尚未完成统一迁移。",
                "先提供只读迁移预览，再逐项目升级。",
            )
        )

    regressions = run_managed_regressions() if include_regressions else None
    if regressions is not None:
        findings.append(
            _finding(
                "managed_regressions",
                "三类零成本固定样片",
                "pass" if regressions["passed"] else "fail",
                f"{sum(1 for item in regressions['scenarios'] if item['passed'])}/{regressions['scenario_count']} 通过；provider_calls=0。",
            )
        )

    counts = {
        status: sum(1 for finding in findings if finding["status"] == status)
        for status in ("pass", "warning", "fail")
    }
    overall = "fail" if counts["fail"] else "warning" if counts["warning"] else "pass"
    return {
        "version": HEALTH_VERSION,
        "overall": overall,
        "counts": counts,
        "findings": findings,
        "regressions": regressions,
        "provider_calls": 0,
        "workspace_mutation": "none_except_explicit_report_output",
        "disclosure": "体检和固定样片只验证仓库契约与状态机，不冒充真实语义审片或平台生成。",
    }


def render_health_markdown(report: dict[str, Any]) -> str:
    labels = {"pass": "通过", "warning": "提醒", "fail": "阻断"}
    lines = [
        "# 造梦舱｜托管体检报告",
        "",
        f"- 总体：{labels.get(report['overall'], report['overall'])}",
        f"- 通过：{report['counts']['pass']}",
        f"- 提醒：{report['counts']['warning']}",
        f"- 阻断：{report['counts']['fail']}",
        "- 外部模型调用：0",
        "",
        "## 检查结果",
        "",
    ]
    for finding in report["findings"]:
        lines.append(f"### [{labels.get(finding['status'], finding['status'])}] {finding['label']}")
        lines.append("")
        lines.append(finding["detail"])
        if finding.get("action"):
            lines.append("")
            lines.append("后续处理：" + finding["action"])
        lines.append("")
    regressions = report.get("regressions") or {}
    if regressions:
        lines.extend(["## 固定样片回归", ""])
        for scenario in regressions.get("scenarios", []):
            result = "通过" if scenario["passed"] else "失败"
            lines.append(f"- {scenario['label']}：{result}，{scenario['event_count']} 条状态事件")
        lines.extend(["", regressions.get("disclosure", ""), ""])
    lines.extend(["## 真实性声明", "", report["disclosure"], ""])
    return "\n".join(lines)
