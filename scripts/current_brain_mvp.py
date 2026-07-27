#!/usr/bin/env python3
"""Resolve the active prompt-brain version from the repository contract."""
from __future__ import annotations

import re
from pathlib import Path


def resolve_current_knowledge(root: Path) -> tuple[str, Path] | None:
    """Return `(version, directory)` declared by AGENTS.md, or None if invalid."""
    agents_path = root / "AGENTS.md"
    if not agents_path.exists():
        return None
    text = agents_path.read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"prompts/knowledge_(v\d+(?:\.\d+)+)/", text)
    if not match:
        return None
    version = match.group(1)
    return version, root / "prompts" / f"knowledge_{version}"

