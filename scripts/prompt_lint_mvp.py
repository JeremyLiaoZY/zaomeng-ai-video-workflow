#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

BLOCKED_MARKERS = ["TODO", "PLACEHOLDER", "X.X", "XX", "谁谁谁", "【@图片】", "【@产品图】", "【@故事板图片】"]
CONTROL_LEAKS = [
    "本条执行锁定",
    "沿用同场景视觉锁定",
    "沿用全片视觉风格基准",
    "按上一条风格",
    "sequence_relation",
    "opening_state_source",
    "completed_beat_exclusions",
    "reserved_future_exclusions",
    "current_clip_id",
    "continuity_handoff_note",
    "continuity handoff",
    "already_happened",
    "this_clip_only",
    "reserved_for_later",
    "observed_end_state",
    "planned_start_state",
    "prompt_version",
    "transition_strategy",
    "transition_reason",
    "continuity_source_state",
    "beat_",
]
SEEDANCE_BODY_CONTINUITY_LEAKS = [
    "承接上一条",
    "延续上一条",
    "延续上一镜",
    "保持上一条尾帧",
    "保持上一镜尾帧",
    "上一条结尾",
    "开场先接住上一镜",
    "开场保持上一条",
]
INTERNAL_ASSET_REF_PATTERN = re.compile(r"@(?:char|scene|loc|prop|palette|style|audio|skill|comp)[A-Za-z0-9_-]*", re.IGNORECASE)
SEEDANCE_BODY_INTERNAL_LEAKS = [
    (re.compile(r"CAM-[A-Z]", re.IGNORECASE), "camera coverage label"),
    (re.compile(r"(?:[A-Z][A-Z0-9_-]*_)?LOOK\s*\d+", re.IGNORECASE), "look state label"),
    (re.compile(r"(?:[A-Z][A-Z0-9_-]*_)?STATE[_-]?[A-Z0-9_-]+|WET状态", re.IGNORECASE), "state label"),
    (re.compile(r"锁定台词"), "internal dialogue placeholder"),
    (re.compile(r"表演按触发、第一反应、掩饰或策略、身体泄露和决定推进"), "internal performance checklist"),
]
FUSED_SEEDANCE_REQUIRED_MARKERS = ["[Seedance 2.0 视频生成指令]", "参考素材与主体定义", "全局收束"]
LEGACY_EIGHT_FACTOR_HEADINGS = ["精准主体", "动作细节", "场景环境", "光影色调", "镜头运镜", "视觉风格", "画质", "约束条件"]
AUDIO_DIMENSION_LABELS = ["音色", "对白节奏", "音乐节拍", "动作音效", "环境声"]
UPLOAD_REFERENCE_PATTERN = re.compile(r"@(图片|视频|音频)\d+")


def seedance_body(text: str) -> str:
    marker = "[Seedance 2.0 视频生成指令]"
    return text.split(marker, 1)[1] if marker in text else text


def multimodal_timeline_and_finish(body: str) -> str:
    """Return the body after the centralized reference-definition block.

    Direct video edit/extend/combine routes intentionally cite real videos in
    their route sentence.  This helper is only used for ordinary multimodal
    generation, where upload references should be bound once and the timeline
    should then use stable entity names.
    """
    match = re.search(r"(?m)^镜头\s*\d+[：:]", body)
    return body[match.start():] if match else ""


def exact_heading_position(text: str, heading: str) -> int:
    match = re.search(rf"(?m)^{re.escape(heading)}$", text)
    return match.start() if match else -1


def scan_file(path: Path, root: Path) -> list[str]:
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="ignore")
    errors = []
    for marker in BLOCKED_MARKERS:
        if marker in text:
            errors.append(f"{rel}: contains blocked marker `{marker}`")
    if path.name.startswith("video_prompt_") or path.name.endswith(".txt") or path.name.endswith(".md"):
        for marker in CONTROL_LEAKS:
            if marker in text:
                errors.append(f"{rel}: leaked internal control phrase `{marker}`")
    if path.name == "video_prompt_seedance.txt":
        body = seedance_body(text)
        missing_markers = [marker for marker in FUSED_SEEDANCE_REQUIRED_MARKERS if marker not in text]
        if missing_markers:
            errors.append(f"{rel}: missing v18.11 fused prompt markers `{', '.join(missing_markers)}`")
        if re.search(r"(?m)^生成任务与参考绑定[：:]?$", body):
            errors.append(f"{rel}: obsolete task head `生成任务与参考绑定` is not allowed")
        for heading in LEGACY_EIGHT_FACTOR_HEADINGS:
            if re.search(rf"(?m)^{re.escape(heading)}$", body):
                errors.append(f"{rel}: legacy eight-factor heading `{heading}` must not appear in a v18.11 final prompt")
        for marker in SEEDANCE_BODY_CONTINUITY_LEAKS:
            if marker in body:
                errors.append(f"{rel}: Seedance body leaked cross-segment management phrase `{marker}`")
        for pattern, label in SEEDANCE_BODY_INTERNAL_LEAKS:
            if pattern.search(body):
                errors.append(f"{rel}: Seedance body leaked internal {label}")
        direct_task = bool(re.search(r"(?:严格编辑@视频\d+|向[前后]延长@视频\d+|@视频\d+\s*\+)", body))
        shot_entries = re.findall(r"(?m)^镜头\s*\d+[：:]", body)
        if not direct_task and not shot_entries:
            errors.append(f"{rel}: fused generation prompt requires shot entries such as `镜头1：`")
        if "一镜到底" in body and len(shot_entries) != 1:
            errors.append(f"{rel}: LONG_TAKE must contain exactly one shot entry")
        if "一镜到底" in body and "连续阶段" not in body:
            errors.append(f"{rel}: LONG_TAKE must describe continuous stages inside its single shot")
        if not direct_task:
            timeline_and_finish = multimodal_timeline_and_finish(body)
            repeated_refs = sorted(set(UPLOAD_REFERENCE_PATTERN.findall(timeline_and_finish))) if timeline_and_finish else []
            if repeated_refs:
                tokens = sorted(set(match.group(0) for match in UPLOAD_REFERENCE_PATTERN.finditer(timeline_and_finish)))
                errors.append(
                    f"{rel}: upload references must be bound once in `参考素材与主体定义`; "
                    f"use stable entity names after `镜头1` instead of `{', '.join(tokens)}`"
                )
        if "@音频" in body and "参考@音频" in body and not any(label in body for label in AUDIO_DIMENSION_LABELS):
            errors.append(f"{rel}: audio reference must declare a supported dimension")
        if re.search(r"\d+\s*秒", body):
            errors.append(f"{rel}: formal Seedance body must not contain seconds; keep total duration in director talk only")
        if re.search(r"镜头\s*\d+[^\n]{0,40}\d+\s*秒", body):
            errors.append(f"{rel}: per-shot seconds are not allowed in the formal Seedance prompt")
        if re.search(r"(?:说|说道|回答|问)[“\"]", body):
            errors.append(f"{rel}: dialogue should use official `{{}}` symbols instead of quotation marks")
        if ".md" in text or ".json" in text:
            errors.append(f"{rel}: leaked internal file-like token into final Seedance prompt")
        if INTERNAL_ASSET_REF_PATTERN.search(text):
            errors.append(f"{rel}: leaked internal asset ID into final Seedance prompt; bind it to a real upload reference instead")
    return errors


def project_prompt_stage_ready(path: Path) -> bool:
    for parent in [path.parent, *path.parents]:
        manifest_path = parent / "05_runtime" / "project_manifest.json"
        if not manifest_path.exists():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            return True
        current_stage = str(manifest.get("current_stage", ""))
        shot_gate = manifest.get("review_gates", {}).get("shot_keyframe_packet", {})
        gate_started = any(
            shot_gate.get(field, "pending") != "pending"
            for field in ("validation_pass", "semantic_ai_review", "ai_review", "human_review")
        )
        stage_ready = any(
            marker in current_stage
            for marker in (
                "shot_keyframe",
                "video_delivery",
                "validation:shot",
                "validation:video",
                "semantic_review:shot",
                "semantic_review:video",
                "review:shot",
                "review:video",
                "sequence_runtime",
            )
        )
        return gate_started or stage_ready
    return True


def scan(root: Path) -> list[str]:
    errors: list[str] = []
    candidates = []
    for sub in ["demo_projects", "outputs", "work"]:
        base = root / sub
        if base.exists():
            candidates.extend(base.rglob("video_prompt_*.txt"))
            candidates.extend(base.rglob("full_prompt_pack.md"))
    candidates.extend(root.rglob("02_shots/shot_*/video_prompt_*.txt"))
    for path in sorted(set(candidates)):
        if "vendor/" in path.as_posix():
            continue
        if not project_prompt_stage_ready(path):
            continue
        errors.extend(scan_file(path, root))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint prompt outputs for placeholders and internal-control leakage.")
    parser.add_argument("repo", nargs="?", default=".")
    args = parser.parse_args()
    root = Path(args.repo).resolve()
    errors = scan(root)
    if errors:
        print("Prompt lint errors:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Prompt lint passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
