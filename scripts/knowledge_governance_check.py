#!/usr/bin/env python3
"""Validate the updateable commerce knowledge and its official source registry."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlparse


REQUIRED_DOMAINS = {
    "account_positioning",
    "topic_selection",
    "content_structure",
    "product_truth",
    "ugc_spoken_delivery",
    "conversion_path",
    "data_review",
    "compliance_change",
}
OFFICIAL_HOSTS = {
    "open.douyin.com",
    "school.jinritemai.com",
    "seed.bytedance.com",
}


def validate(repo_root: Path, *, today: date | None = None) -> list[str]:
    errors: list[str] = []
    registry_path = repo_root / "docs" / "knowledge_source_registry.json"
    knowledge_path = repo_root / "knowledge_dynamic" / "short_video_commerce_knowledge.json"
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        knowledge = json.loads(knowledge_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"registry_or_knowledge_unreadable:{exc}"]

    sources = registry.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("source_registry_empty")
        sources = []
    source_ids: set[str] = set()
    current_date = today or date.today()
    for source in sources:
        source_id = str(source.get("source_id") or "")
        if not source_id:
            errors.append("source_id_missing")
            continue
        if source_id in source_ids:
            errors.append(f"duplicate_source_id:{source_id}")
        source_ids.add(source_id)
        parsed = urlparse(str(source.get("url") or ""))
        if source.get("authority") != "official":
            errors.append(f"source_not_official:{source_id}")
        if parsed.scheme != "https" or parsed.hostname not in OFFICIAL_HOSTS:
            errors.append(f"source_url_not_allowlisted:{source_id}")
        try:
            verified = date.fromisoformat(str(source.get("verified_at") or ""))
            recheck_days = int(source.get("recheck_after_days"))
            if recheck_days < 1 or recheck_days > 90:
                errors.append(f"invalid_recheck_window:{source_id}")
            if (current_date - verified).days > recheck_days:
                errors.append(f"source_stale:{source_id}")
        except (TypeError, ValueError):
            errors.append(f"source_freshness_invalid:{source_id}")
        if not source.get("supports") or not source.get("does_not_support"):
            errors.append(f"source_boundary_missing:{source_id}")

    domains = knowledge.get("domains")
    if not isinstance(domains, list):
        return errors + ["knowledge_domains_missing"]
    actual_domains = {str(item.get("domain") or "") for item in domains if isinstance(item, dict)}
    missing = REQUIRED_DOMAINS - actual_domains
    extra = actual_domains - REQUIRED_DOMAINS
    if missing:
        errors.append("knowledge_domains_missing:" + ",".join(sorted(missing)))
    if extra:
        errors.append("knowledge_domains_unknown:" + ",".join(sorted(extra)))
    for item in domains:
        if not isinstance(item, dict):
            errors.append("knowledge_domain_not_object")
            continue
        domain = str(item.get("domain") or "unknown")
        if not item.get("stable_method"):
            errors.append(f"stable_method_missing:{domain}")
        if not item.get("volatile_inputs"):
            errors.append(f"volatile_inputs_missing:{domain}")
        if not item.get("experiment_only"):
            errors.append(f"experiment_boundary_missing:{domain}")
        for source_id in item.get("source_refs") or []:
            if source_id not in source_ids:
                errors.append(f"unknown_source_ref:{domain}:{source_id}")
    if knowledge.get("source_registry") != "docs/knowledge_source_registry.json":
        errors.append("knowledge_source_registry_path_invalid")
    if "用户批准" not in str(knowledge.get("promotion_rule") or ""):
        errors.append("promotion_requires_user_approval_missing")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", default=".")
    args = parser.parse_args()
    errors = validate(Path(args.repo).resolve())
    if errors:
        print("Knowledge governance errors:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Knowledge governance check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
