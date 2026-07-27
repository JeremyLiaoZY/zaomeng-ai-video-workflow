#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .current_brain_mvp import resolve_current_knowledge
except ImportError:
    from current_brain_mvp import resolve_current_knowledge

RISK_PHRASES = {
    "Custom GPT": "stale GPT-era wording in current workflow docs",
    "先把 GPT 打造成": "stale GPT-first phrasing",
    "ChatGPT 里对话": "workflow scope drift back to chat-only framing",
    "绕过审核": "filter-bypass wording",
    "绕过安全": "safety-bypass wording",
    "名人换脸": "celebrity face-swap wording",
    "复制真人脸": "real-person cloning wording",
}

PRIMARY_DOCS = [
    "AGENTS.md",
    "Agent.md",
    "README.md",
    "init.md",
    "memory.md",
    "docs/智能体运行协议_v0.1.md",
]

PROMPT_BRAIN_DOCS = [
    "prompts/Seedance_2.0_GPT_Instructions_提示词主用.txt",
]


def scan_file(path: Path, root: Path) -> list[str]:
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="ignore")
    findings: list[str] = []
    for phrase, reason in RISK_PHRASES.items():
        if phrase in text:
            findings.append(f"{rel}: `{phrase}` ({reason})")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit the current repo for stale workflow language and risky phrasing.")
    parser.add_argument("repo", nargs="?", default=".")
    args = parser.parse_args()

    root = Path(args.repo).resolve()
    findings: list[str] = []

    for rel in PRIMARY_DOCS + PROMPT_BRAIN_DOCS:
        path = root / rel
        if not path.exists():
            findings.append(f"missing required content file: {rel}")
            continue
        findings.extend(scan_file(path, root))

    current_brain = resolve_current_knowledge(root)
    if current_brain is None:
        findings.append("cannot resolve CURRENT knowledge version from AGENTS.md")
        knowledge_dir = root / "prompts" / "__missing_current_knowledge__"
        knowledge_version = "CURRENT"
    else:
        knowledge_version, knowledge_dir = current_brain
    knowledge_files = sorted(knowledge_dir.glob("K*.txt"))
    if len(knowledge_files) != 14:
        findings.append(f"expected 14 CURRENT {knowledge_version} knowledge files, found {len(knowledge_files)}")
    for path in knowledge_files:
        findings.extend(scan_file(path, root))

    if findings:
        print("Content audit findings:")
        for item in findings:
            print(f"- {item}")
        return 1

    print(f"Content audit passed: {knowledge_version} is active and no stale GPT-era or risky workflow wording was found in primary files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
