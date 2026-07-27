#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .current_brain_mvp import resolve_current_knowledge
except ImportError:
    from current_brain_mvp import resolve_current_knowledge

REQUIRED_TOP_LEVEL = [
    "AGENTS.md",
    "Agent.md",
    "README.md",
    "init.md",
    "memory.md",
    "EVOLUTION.md",
    "docs/智能体运行协议_v0.1.md",
    ".agents/skills/README.md",
]

REQUIRED_RUNTIME = [
    "scripts/run_agent_mvp.sh",
    "scripts/project_status_mvp.py",
    "scripts/run_story_quality_gate_mvp.py",
    "scripts/prepare_story_stage_mvp.py",
    "scripts/run_story_stage_mvp.py",
    "scripts/hydrate_asset_prompts_mvp.py",
    "scripts/prepare_review_request.py",
    "scripts/run_packet_review_mvp.py",
    "scripts/approve_human_review.py",
    "scripts/check_render_gate.py",
    "scripts/generation_run_check.py",
    "scripts/register_generation_run_mvp.py",
    "scripts/source_registry_check.py",
    "scripts/advance_project_package_mvp.py",
]

REQUIRED_PROMPTS = [
    "prompts/Seedance_2.0_GPT_Instructions_提示词主用.txt",
    "scripts/compile_shot_artifacts_mvp.py",
    "scripts/real_project_acceptance_check.py",
    "docs/KNOWLEDGE_ROUTING_REGISTER_v18.13.json",
    "docs/KNOWLEDGE_ROUTING_AUDIT_v18.13_2026-07-14.md",
]

REQUIRED_TEMPLATES = [
    "templates/runtime/project_manifest.template.json",
    "templates/runtime/generation_run.template.json",
    "templates/runtime/review_verdict.template.json",
    "templates/runtime/human_review_record.template.md",
    "templates/asset_library/reference_index.template.md",
    "templates/asset_library/location_master_scene.template.md",
    "templates/asset_library/location_nine_grid.template.md",
    "templates/project_bible/style_look_sound_bible.template.json",
    "templates/shot_package/shot_ir.template.json",
]


def check_paths(root: Path, paths: list[str]) -> list[str]:
    missing = []
    for rel in paths:
        if not (root / rel).exists():
            missing.append(rel)
    return missing


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit the current repo's workflow design completeness.")
    parser.add_argument("repo", nargs="?", default=".")
    args = parser.parse_args()

    root = Path(args.repo).resolve()
    findings: list[str] = []

    for group_name, paths in [
        ("top_level", REQUIRED_TOP_LEVEL),
        ("runtime", REQUIRED_RUNTIME),
        ("prompt_brain", REQUIRED_PROMPTS),
        ("templates", REQUIRED_TEMPLATES),
    ]:
        missing = check_paths(root, paths)
        if missing:
            findings.append(f"{group_name}: missing {', '.join(missing)}")

    current_brain = resolve_current_knowledge(root)
    if current_brain is None:
        findings.append("prompt_brain: cannot resolve CURRENT knowledge version from AGENTS.md")
        knowledge_version = "CURRENT"
        knowledge_dir = root / "prompts" / "__missing_current_knowledge__"
    else:
        knowledge_version, knowledge_dir = current_brain
    knowledge_files = sorted(knowledge_dir.glob("K*.txt"))
    if len(knowledge_files) != 14:
        findings.append(f"prompt_brain: expected 14 {knowledge_version} knowledge files, found {len(knowledge_files)}")
    elif any(knowledge_version not in path.read_text(encoding="utf-8", errors="ignore").splitlines()[0] for path in knowledge_files):
        findings.append(f"prompt_brain: one or more {knowledge_version} knowledge titles are missing the {knowledge_version} marker")

    if findings:
        print("Design audit findings:")
        for item in findings:
            print(f"- {item}")
        return 1

    print(f"Design audit passed: {knowledge_version} primary workflow structure is complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
