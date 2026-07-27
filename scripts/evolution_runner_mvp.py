#!/usr/bin/env python3

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


MAX_EXCERPT_CHARS = 1000
SIGNAL_TYPES = {"correction", "feature_request"}
UNTRUSTED_DUMP_MARKERS = (
    "## Referenced ChatGPT conversation:",
    "chatgpt-conversation://",
    '"conversationId"',
)
EXPLICIT_CORRECTION_MARKERS = (
    "不是这样",
    "不是这个意思",
    "不对",
    "搞错",
    "理解错",
    "又改",
    "还是没变",
    "没按",
    "漏了",
    "漏掉",
    "忘了",
    "我说过",
    "我的意思是",
    "应该",
    "漂",
    "变形",
    "不真实",
    "不自然",
    "不像真人",
)

TARGET_RULES = [
    {
        "category": "seedance_output",
        "keywords": (
            "Seedance 2.0",
            "Seedance",
            "正式提示词",
            "视频生成指令",
            "精准主体",
            "镜头1",
            "八段标题",
            "@图片",
            "@视频",
            "@音频",
            "参考素材",
        ),
        "target_file": ".agents/skills/motion-prompt/SKILL.md",
        "suggested_rule": "校准 Seedance 正式输出格式、主体定义与镜头正文边界",
    },
    {
        "category": "story_structure",
        "keywords": ("总大纲", "集大纲", "分集", "文学剧本", "故事骨架", "伏笔"),
        "target_file": ".agents/skills/story-development/SKILL.md",
        "suggested_rule": "补强系列总纲、单集合同、文学剧本与跨集继承",
    },
    {
        "category": "audio_post",
        "keywords": ("BGM", "音效", "拟音", "环境声", "配乐", "声音", "口型", "台词"),
        "target_file": ".agents/skills/sound-design/SKILL.md",
        "suggested_rule": "补强导演声音意图、关键同步点与后期 cue 交接",
    },
    {
        "category": "auto_edit",
        "keywords": ("自动剪辑", "粗剪", "字幕", "混音", "stem", "时间线"),
        "target_file": ".agents/skills/auto-edit/SKILL.md",
        "suggested_rule": "补强闭集选片、时间线、混音与媒体证据",
    },
    {
        "category": "performance",
        "keywords": ("真人", "不真实", "活人", "表演", "情绪", "微动作"),
        "target_file": ".agents/skills/performance/SKILL.md",
        "suggested_rule": "补强活人感、情绪因果、受力与微动作",
    },
    {
        "category": "continuity",
        "keywords": ("承接", "连续性", "尾帧", "上一镜", "跨集"),
        "target_file": ".agents/skills/storyboard/SKILL.md",
        "suggested_rule": "加强 continuity handoff、状态继承和 shot packet 审核",
    },
    {
        "category": "short_video_commerce",
        "keywords": ("抖音电商", "电商", "UGC", "口播", "转化", "CTA", "账号定位", "选题", "复盘", "合规"),
        "target_file": "knowledge_dynamic/short_video_commerce_knowledge.json",
        "suggested_rule": "补强自媒体与抖音电商的可更新知识、来源或实验边界",
    },
    {
        "category": "prop_product",
        "keywords": ("产品", "道具", "瓶型", "液位", "标签"),
        "target_file": ".agents/skills/prop-design/SKILL.md",
        "suggested_rule": "补强道具/产品锁定、状态和物理行为",
    },
    {
        "category": "lighting",
        "keywords": ("白柔", "黑柔", "光影", "布光", "反差"),
        "target_file": ".agents/skills/lighting/SKILL.md",
        "suggested_rule": "补强光学口令、动机光与镜头落地规则",
    },
    {
        "category": "asset",
        "keywords": ("资产", "角色图", "场景图", "道具图", "参考图"),
        "target_file": "prompts/knowledge_v18.13/K03_GPT-Image-2_图片资产_编辑_节点帧_v18.13.txt",
        "suggested_rule": "补强资产层、标准板、状态变体或引用协议",
    },
    {
        "category": "evolution",
        "keywords": ("自生长", "自己学习", "迭代", "进化", "知识库"),
        "target_file": ".agents/skills/evolution-engine/SKILL.md",
        "suggested_rule": "补强信号、提案、人工批准、应用与回归闭环",
    },
]

CLUSTER_RULES = {
    "seedance_output": (
        ("output_format", ("正式提示词", "视频生成指令", "镜头1", "八段标题", "输出格式")),
        ("reference_integrity", ("@图片", "@视频", "@音频", "参考素材", "引用")),
    ),
    "performance": (
        ("living_realism", ("不真实", "不自然", "不像真人", "活人", "微动作")),
        ("emotion_causality", ("情绪", "动机", "反应")),
    ),
    "continuity": (
        ("state_handoff", ("承接", "连续性", "尾帧", "上一镜", "跨集")),
    ),
    "prop_product": (
        ("product_truth", ("产品", "瓶型", "液位", "标签")),
    ),
    "lighting": (
        ("optical_intent", ("白柔", "黑柔", "布光", "反差", "光影")),
    ),
    "evolution": (
        ("approval_gate", ("批准", "审批", "自动应用", "回滚")),
        ("signal_aggregation", ("高频", "聚合", "候选", "评分")),
        ("knowledge_promotion", ("知识库", "Skill", "规则", "进化")),
    ),
    "short_video_commerce": (
        ("account_positioning", ("账号定位", "人群", "定位")),
        ("topic_selection", ("选题", "热点", "搜索")),
        ("product_claims", ("卖点", "商品事实", "价格", "促销", "功效")),
        ("ugc_delivery", ("UGC", "口播", "主播", "创作者")),
        ("conversion_path", ("转化", "CTA", "点击", "加购", "成交")),
        ("data_review", ("复盘", "数据", "归因")),
        ("compliance", ("合规", "规则", "资质", "披露")),
    ),
}


def classify_signal(excerpt: str) -> dict:
    scored: list[tuple[int, int, dict]] = []
    for index, rule in enumerate(TARGET_RULES):
        score = sum(1 for keyword in rule["keywords"] if keyword.lower() in excerpt.lower())
        if score:
            scored.append((score, -index, rule))
    if not scored:
        return {
            "category": "needs_triage",
            "target_file": "",
            "suggested_rule": "",
            "confidence": "low",
        }
    score, _priority, rule = max(scored, key=lambda item: (item[0], item[1]))
    return {
        "category": rule["category"],
        "target_file": rule["target_file"],
        "suggested_rule": rule["suggested_rule"],
        "confidence": "high" if score >= 2 else "medium",
    }


def fingerprint_for(item: dict) -> str:
    existing = str(item.get("fingerprint", "")).strip()
    if existing:
        return existing
    excerpt = str(item.get("excerpt") or item.get("request") or item.get("prompt") or "").strip()
    return hashlib.sha256(excerpt.encode("utf-8")).hexdigest()[:20]


def normalize_excerpt(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def inspect_signal(item: dict) -> tuple[dict | None, str]:
    if item.get("type") == "_placeholder" or item.get("processed_at"):
        return None, "inactive"
    if item.get("type") not in SIGNAL_TYPES:
        return None, "unsupported_signal_type"
    raw_excerpt = item.get("excerpt")
    raw_request = item.get("request")
    raw_prompt = item.get("prompt")
    if raw_excerpt is None and raw_request is None and raw_prompt is not None and len(str(raw_prompt)) > MAX_EXCERPT_CHARS:
        return None, "legacy_oversized_prompt"
    excerpt = str(
        raw_excerpt
        if raw_excerpt is not None
        else raw_request
        if raw_request is not None
        else raw_prompt or ""
    ).strip()
    if not excerpt:
        return None, "empty_excerpt"
    if len(excerpt) > MAX_EXCERPT_CHARS:
        return None, "excerpt_over_limit"
    if any(marker in excerpt for marker in UNTRUSTED_DUMP_MARKERS):
        return None, "imported_conversation_dump"
    normalized = normalize_excerpt(excerpt)
    if item.get("type") == "correction" and not any(
        marker.lower() in normalized.lower() for marker in EXPLICIT_CORRECTION_MARKERS
    ):
        return None, "weak_correction_signal"
    cleaned = dict(item)
    cleaned["excerpt"] = normalized
    cleaned["fingerprint"] = fingerprint_for({**item, "excerpt": normalized})
    return cleaned, ""


def load_signals(path: Path) -> tuple[list[dict], list[dict], list[dict]]:
    all_records: list[dict] = []
    active: list[dict] = []
    ignored: list[dict] = []
    if not path.exists():
        return all_records, active, ignored
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            ignored.append({"line": line_number, "reason": "invalid_json"})
            continue
        all_records.append(item)
        cleaned, reason = inspect_signal(item)
        if cleaned is None:
            if reason != "inactive":
                ignored.append(
                    {
                        "line": line_number,
                        "reason": reason,
                        "fingerprint": fingerprint_for(item),
                    }
                )
            continue
        active.append(cleaned)
    return all_records, active, ignored


def load_resolutions(path: Path) -> dict[str, dict]:
    resolutions: dict[str, dict] = {}
    if not path.exists():
        return resolutions
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        fingerprint = str(item.get("fingerprint", "")).strip()
        status = str(item.get("status", "")).strip()
        if fingerprint and status in {"already_satisfied", "superseded", "rejected", "not_reusable"}:
            resolutions[fingerprint] = item
    return resolutions


def apply_resolutions(
    signals: list[dict],
    ignored: list[dict],
    resolutions: dict[str, dict],
) -> tuple[list[dict], list[dict], int]:
    unresolved: list[dict] = []
    resolved_count = 0
    for item in signals:
        resolution = resolutions.get(item["fingerprint"])
        if resolution is None:
            unresolved.append(item)
            continue
        resolved_count += 1
        ignored.append(
            {
                "reason": f"resolved:{resolution['status']}",
                "fingerprint": item["fingerprint"],
                "resolution_id": resolution.get("resolution_id", ""),
            }
        )
    return unresolved, ignored, resolved_count


def semantic_cluster(item: dict) -> tuple[str, dict]:
    """Return a conservative deterministic cluster for known repeated needs."""
    classification = classify_signal(item["excerpt"])
    category = classification["category"]
    excerpt = item["excerpt"].lower()
    for cluster_name, keywords in CLUSTER_RULES.get(category, ()):
        if any(keyword.lower() in excerpt for keyword in keywords):
            raw = f"{category}:{cluster_name}"
            cluster_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
            return f"EVCL-{cluster_hash}", {**classification, "cluster_name": cluster_name}
    fingerprint = str(item["fingerprint"])
    return f"EVCL-{fingerprint[:16]}", {**classification, "cluster_name": "exact_only"}


def build_proposals(signals: list[dict]) -> tuple[list[dict], list[dict]]:
    clusters: dict[str, list[tuple[dict, dict]]] = {}
    for item in signals:
        cluster_id, classification = semantic_cluster(item)
        clusters.setdefault(cluster_id, []).append((item, classification))
    proposals: list[dict] = []
    deferred: list[dict] = []
    for cluster_id, grouped in clusters.items():
        item, classification = grouped[0]
        fingerprints = list(dict.fromkeys(str(entry[0]["fingerprint"]) for entry in grouped))
        count = len(grouped)
        if classification["confidence"] == "low":
            deferred.append(
                {
                    "signal_cluster_id": cluster_id,
                    "signal_fingerprint": fingerprints[0],
                    "signal_fingerprints": fingerprints,
                    "signal_count": count,
                    "distinct_signal_count": len(fingerprints),
                    "reason": "no_valid_target_owner",
                }
            )
            continue
        proposals.append(
            {
                "proposal_id": f"EV-{cluster_id.removeprefix('EVCL-')[:12]}",
                "status": "pending",
                "signal_cluster_id": cluster_id,
                "signal_fingerprint": fingerprints[0],
                "signal_fingerprints": fingerprints,
                "signal_count": count,
                "distinct_signal_count": len(fingerprints),
                "signal_summary": item["excerpt"],
                "signal_type": item.get("type"),
                "category": classification["category"],
                "target_confidence": classification["confidence"],
                "why": "这是用户明确纠正或授权的高价值功能请求，值得进入人工审批队列",
                "target_file": classification["target_file"],
                "suggested_rule": classification["suggested_rule"],
                "guardrail": "只加最小规则；用户批准前不修改任何生产规则",
                "human_approval_required": True,
            }
        )
    return proposals, deferred


def existing_proposal_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    ids = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("**Proposal ") and line.endswith("**"):
            ids.add(line.removeprefix("**Proposal ").removesuffix("**"))
    return ids


def proposal_block(proposal: dict) -> str:
    return (
        f"\n**Proposal {proposal['proposal_id']}**\n"
        f"- status: {proposal['status']}\n"
        f"- signal_cluster_id: {proposal.get('signal_cluster_id', '')}\n"
        f"- signal_fingerprint: {proposal['signal_fingerprint']}\n"
        f"- signal_fingerprints: {', '.join(proposal.get('signal_fingerprints', [proposal['signal_fingerprint']]))}\n"
        f"- signal_count: {proposal['signal_count']}\n"
        f"- distinct_signal_count: {proposal.get('distinct_signal_count', 1)}\n"
        f"- signal_type: {proposal['signal_type']}\n"
        f"- category: {proposal['category']}\n"
        f"- target_confidence: {proposal['target_confidence']}\n"
        f"- signal_summary: {proposal['signal_summary']}\n"
        f"- why: {proposal['why']}\n"
        f"- target_file: {proposal['target_file']}\n"
        f"- suggested_rule: {proposal['suggested_rule']}\n"
        f"- guardrail: {proposal['guardrail']}\n"
        f"- human_approval_required: true\n"
    )


def append_proposals(path: Path, proposals: list[dict]) -> tuple[list[str], set[str]]:
    existing = existing_proposal_ids(path)
    appended: list[str] = []
    if not path.exists():
        path.write_text("# Evolution Proposals\n\n## Pending\n\n", encoding="utf-8")
    blocks: list[str] = []
    for proposal in proposals:
        proposal_id = proposal["proposal_id"]
        if proposal_id in existing:
            continue
        blocks.append(proposal_block(proposal))
        appended.append(proposal_id)
    if blocks:
        text = path.read_text(encoding="utf-8")
        insertion = "".join(blocks)
        approved_marker = "\n## Approved"
        if approved_marker in text:
            text = text.replace(approved_marker, insertion + approved_marker, 1)
        else:
            text = text.rstrip() + insertion + "\n"
        path.write_text(text, encoding="utf-8")
    return appended, existing | set(appended)


def mark_processed(path: Path, records: list[dict], proposals: list[dict], committed_ids: set[str]) -> None:
    proposal_by_fingerprint = {
        fingerprint: proposal["proposal_id"]
        for proposal in proposals
        if proposal["proposal_id"] in committed_ids
        for fingerprint in proposal.get("signal_fingerprints", [proposal["signal_fingerprint"]])
    }
    now = datetime.now(timezone.utc).isoformat()
    updated: list[dict] = []
    for item in records:
        fingerprint = fingerprint_for(item)
        proposal_id = proposal_by_fingerprint.get(fingerprint)
        if proposal_id and not item.get("processed_at"):
            item = dict(item)
            item.pop("prompt", None)
            item["excerpt"] = str(item.get("excerpt", ""))[:1000]
            item["fingerprint"] = fingerprint
            item["processed_at"] = now
            item["proposal_id"] = proposal_id
        updated.append(item)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="signals.", suffix=".jsonl", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for item in updated:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")
        Path(temp_name).replace(path)
    finally:
        Path(temp_name).unlink(missing_ok=True)


def detect_repo_root(start: Path) -> Path:
    start = start.resolve()
    for candidate in [start] + list(start.parents):
        if (candidate / "evolution").exists() and (candidate / "prompts").exists():
            return candidate
    return start


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview or commit evolution proposals without applying production rules.")
    parser.add_argument("--repo-root", type=Path, default=detect_repo_root(Path(__file__).resolve()))
    parser.add_argument("--commit-proposals", action="store_true", help="Append proposals and mark their signals processed; never applies rules.")
    parser.add_argument("--status-only", action="store_true", help="Return queue counts without proposal summaries or mutations.")
    args = parser.parse_args()

    repo_root = args.repo_root.resolve()
    signals_path = repo_root / "evolution" / "signals.jsonl"
    proposals_path = repo_root / "evolution" / "proposals.md"
    resolutions_path = repo_root / "evolution" / "resolutions.jsonl"
    records, signals, ignored = load_signals(signals_path)
    signals, ignored, resolved_count = apply_resolutions(
        signals,
        ignored,
        load_resolutions(resolutions_path),
    )
    proposals, deferred = build_proposals(signals)
    result = {
        "ok": True,
        "mode": "status" if args.status_only else "commit_proposals" if args.commit_proposals else "preview",
        "active_signal_count": len(signals),
        "ignored_signal_count": len(ignored),
        "resolved_signal_count": resolved_count,
        "deferred_signal_count": len(deferred),
        "proposal_count": len(proposals),
        "pending_proposal_count": sum(
            1
            for line in proposals_path.read_text(encoding="utf-8").splitlines()
            if line.strip() == "- status: pending"
        )
        if proposals_path.exists()
        else 0,
        "rules_applied": False,
    }
    if not args.status_only:
        result["proposals"] = proposals
        result["deferred"] = deferred
        result["ignored"] = ignored
    if args.commit_proposals and not args.status_only:
        appended, known_ids = append_proposals(proposals_path, proposals)
        committable_ids = {proposal["proposal_id"] for proposal in proposals if proposal["proposal_id"] in known_ids}
        mark_processed(signals_path, records, proposals, committable_ids)
        result["appended_proposal_ids"] = appended
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
