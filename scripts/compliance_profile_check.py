#!/usr/bin/env python3
"""Check project-level commercial / rights declarations before packet approval.

This is a workflow gate, not legal advice or a substitute for brand/platform/
legal review.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


COMMERCIAL_MODES = {"commercial_ad", "branded_content", "product_claim"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_project(project_dir: Path) -> tuple[list[str], list[str]]:
    path = project_dir / "00_script" / "compliance_profile.json"
    if not path.exists():
        return [], []
    try:
        profile = read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return [f"compliance profile is unreadable: {exc}"], []
    if not isinstance(profile, dict):
        return ["compliance profile must be an object"], []
    mode = str(profile.get("content_mode", "narrative")).strip()
    requires_review = bool(profile.get("requires_independent_compliance_review")) or mode in COMMERCIAL_MODES
    if not requires_review:
        return [], []
    errors: list[str] = []
    approval = profile.get("approval", {})
    claims = profile.get("commercial_claims", [])
    if not isinstance(claims, list):
        errors.append("commercial_claims must be a list")
    elif mode == "product_claim" and not claims:
        errors.append("product_claim mode needs explicit commercial_claims or a documented no-claim decision")
    if str(profile.get("reference_rights_status", "")).strip() in {"", "unconfirmed"}:
        errors.append("commercial work needs declared reference_rights_status")
    if str(profile.get("likeness_or_voice_rights_status", "")).strip() in {"", "unconfirmed"}:
        errors.append("commercial work needs declared likeness_or_voice_rights_status")
    if (
        str(profile.get("status", "")).strip().lower() not in {"approved", "locked"}
        or not isinstance(approval, dict)
        or str(approval.get("human_review", "")).strip().lower() != "approved"
    ):
        errors.append("commercial compliance profile is not independently human-approved")
    return errors, []


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate project compliance profile")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()
    errors, warnings = validate_project(args.project_dir)
    print(json.dumps({"errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    raise SystemExit(1 if errors else 0)


if __name__ == "__main__":
    main()
