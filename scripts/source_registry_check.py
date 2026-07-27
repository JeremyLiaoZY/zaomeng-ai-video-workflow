#!/usr/bin/env python3
"""Check that the lightweight platform source registry remains fresh and bounded."""
from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path


LABELS = ("confirmed", "volatile", "field-observed", "unverified", "internal")
OFFICIAL_MARKERS = ("seed.bytedance.com", "docs.volcengine.com")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate docs/platform_source_registry.md")
    parser.add_argument("repo", nargs="?", default=".")
    parser.add_argument("--max-age-days", type=int, default=30)
    args = parser.parse_args()
    registry = Path(args.repo).resolve() / "docs" / "platform_source_registry.md"
    errors: list[str] = []
    if not registry.exists():
        errors.append("missing docs/platform_source_registry.md")
    else:
        text = registry.read_text(encoding="utf-8")
        match = re.search(r"^last_verified:\s*(\d{4}-\d{2}-\d{2})$", text, re.M)
        if not match:
            errors.append("missing last_verified: YYYY-MM-DD")
        else:
            try:
                verified = date.fromisoformat(match.group(1))
                age = (date.today() - verified).days
                if age > args.max_age_days:
                    errors.append(f"registry is {age} days old; recheck volatile facts")
            except ValueError:
                errors.append("last_verified is not a valid date")
        for label in LABELS:
            if f"`{label}`" not in text:
                errors.append(f"missing evidence label `{label}`")
        for marker in OFFICIAL_MARKERS:
            if marker not in text:
                errors.append(f"missing official marker {marker}")
        for row in text.splitlines():
            if "`volatile`" in row and "复查" not in row:
                errors.append("every volatile source row must say it requires recheck")
    if errors:
        print("Source registry errors:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Source registry check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
