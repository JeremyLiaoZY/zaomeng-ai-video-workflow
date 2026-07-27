#!/usr/bin/env python3
"""Deterministic, non-executing Skill route compiler for agent hosts."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any


ROUTER_VERSION = "skill-router-v1.2"

INPUT_TYPES = {
    "no_idea",
    "vague_idea",
    "novel",
    "rough_script",
    "product_brand",
    "platform_short_video",
    "animation_concept",
    "failed_take",
    "continuation",
    "accepted_script",
}

CONTENT_MODES = {
    "narrative",
    "brand_campaign",
    "ecommerce_ugc",
    "platform_short_video",
    "animation",
    "documentary",
}

TARGET_PLATFORMS = {"seedance_2_0", "kling", "veo"}
DEFAULT_IMAGE_PLATFORM = "gpt-image-2"
DEFAULT_VIDEO_PLATFORM = "seedance_2_0"

PLATFORM_COMPILER_CONTRACTS = {
    "seedance_2_0": {
        "default": True,
        "verification": "confirmed_local_official_guide",
        "format_rule": "Use the official task route, real reference bindings, fused shot descriptions, and task-specific edit/extend/combine sentences.",
    },
    "kling": {
        "default": False,
        "verification": "volatile_recheck_official_surface_before_submission",
        "format_rule": "Compile the explicitly selected Kling mode; keep identity, action, camera, first/last-frame, brush, and extension roles separate.",
    },
    "veo": {
        "default": False,
        "verification": "volatile_recheck_official_surface_before_submission",
        "format_rule": "Compile the explicitly selected Veo surface from subject, action, context, camera, optics, light, temporal development, audio, and constraints.",
    },
}

CANONICAL_STAGE_ORDER = (
    "development_packet",
    "literary_script_packet",
    "directing_packet",
    "asset_generation_packet",
    "video_prompt_packet",
)


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _stage(
    stage_id: str,
    producer_skills: list[str],
    *,
    purpose: str,
    human_gate: bool = True,
    notes: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "stage_id": stage_id,
        "purpose": purpose,
        "producer_skills": _dedupe(producer_skills),
        "review_skill": "review",
        "producer_may_self_approve": False,
        "ai_rework_round_limit": 5,
        "human_gate": human_gate,
        "external_execution": "none",
        "notes": list(notes or []),
    }


def _intelligence_skills(input_type: str, content_mode: str) -> list[str]:
    skills: list[str] = []
    if input_type in {
        "no_idea",
        "vague_idea",
        "novel",
        "rough_script",
        "product_brand",
        "platform_short_video",
        "animation_concept",
        "continuation",
    }:
        skills.append("universal-intake")

    if input_type in {"no_idea", "vague_idea", "novel", "rough_script", "continuation"}:
        skills.append("story-development")
    if input_type == "product_brand" or content_mode == "brand_campaign":
        skills.append("campaign-creative")
    if content_mode == "ecommerce_ugc":
        skills.append("commerce-ugc")
    if input_type == "platform_short_video" or content_mode == "platform_short_video":
        skills.append("short-video-director")
    if input_type == "animation_concept" or content_mode == "animation":
        skills.append("animation-direction")
    return _dedupe(skills)


def build_skill_route(request: Mapping[str, Any]) -> dict[str, Any]:
    """Compile a route without invoking a model, provider, render, or publisher."""
    input_type = str(request.get("input_type") or "").strip()
    content_mode = str(request.get("content_mode") or "narrative").strip()
    execution_mode = str(request.get("execution_mode") or "simulation").strip()
    target_image_platform = str(request.get("target_image_platform") or DEFAULT_IMAGE_PLATFORM).strip()
    target_platform = str(request.get("target_platform") or DEFAULT_VIDEO_PLATFORM).strip()
    approved_script = bool(request.get("approved_script", input_type == "accepted_script"))

    if input_type not in INPUT_TYPES:
        raise ValueError(f"unsupported input_type: {input_type}")
    if content_mode not in CONTENT_MODES:
        raise ValueError(f"unsupported content_mode: {content_mode}")
    if execution_mode not in {"simulation", "manual_render"}:
        raise ValueError("skill router only permits simulation or manual_render")
    if target_platform not in TARGET_PLATFORMS:
        raise ValueError(f"unsupported target_platform: {target_platform}")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", target_image_platform):
        raise ValueError(f"unsupported target_image_platform: {target_image_platform}")

    common = {
        "router_version": ROUTER_VERSION,
        "input_type": input_type,
        "content_mode": content_mode,
        "execution_mode": execution_mode,
        "target_image_platform": target_image_platform,
        "target_video_platform": target_platform,
        "target_platform": target_platform,
        "image_prompt_compiler": {
            "skill": "batch-render",
            "default": target_image_platform == DEFAULT_IMAGE_PLATFORM,
            "verification": (
                "local_gpt_image_2_prompt_contract"
                if target_image_platform == DEFAULT_IMAGE_PLATFORM
                else "explicit_alternate_recheck_platform_guidance_before_compilation"
            ),
            "format_rule": "Compile asset prompts for the selected image platform; never silently emit prompts for a different image model.",
        },
        "platform_compiler": {
            "skill": "motion-prompt",
            "source_registry": "docs/platform_source_registry.md",
            **PLATFORM_COMPILER_CONTRACTS[target_platform],
        },
        "external_calls_allowed": False,
        "paid_generation_allowed": False,
        "publication_allowed": False,
        "route_invariants": {
            "formal_shot_plan_required": True,
            "visual_storyboard_assets": "risk_based_optional",
            "registered_assets_before_video_prompt": True,
            "independent_ai_review_before_human_gate": True,
            "human_gate_between_stage_packets": True,
            "maximum_ai_rework_rounds": 5,
            "visual_candidate_attempt_limit_per_asset_cycle": 3,
            "visual_failure_requires_named_human_attention": True,
            "human_visual_correction_starts_new_attempt_cycle": True,
            "script_is_story_spine": True,
            "narrative_and_audiovisual_language_before_asset_prompting": True,
            "target_platform_official_format_required": True,
            "default_image_platform": DEFAULT_IMAGE_PLATFORM,
            "default_video_platform": DEFAULT_VIDEO_PLATFORM,
            "alternate_platform_requires_explicit_selection": True,
        },
    }

    if input_type == "failed_take":
        common["stages"] = [
            _stage(
                "repair_diagnosis_packet",
                ["editorial-doctor"],
                purpose="Diagnose the supplied failure and propose the smallest reversible repair.",
                notes=["Review the real supplied Take/version; do not submit regeneration."],
            )
        ]
        common["stop_after"] = "repair_diagnosis_packet_human_gate"
        return common

    intelligence = _intelligence_skills(input_type, content_mode)
    development_skills = intelligence + [
        "character-design",
        "scene-design",
        "prop-design",
        "palette-design",
    ]
    stages = [
        _stage(
            "development_packet",
            development_skills,
            purpose="Lock world, outline, characters, character-action logic, look, costume, props, and scene direction as one package.",
            notes=[
                "The story and script are the spine; narrative method and audiovisual intent must be explicit before shot execution.",
                "Design and planning only; no image generation.",
                "Consequential creative choices use A/B/C/D; D is other/user-defined/combine.",
            ],
        )
    ]

    if not approved_script:
        stages.append(
            _stage(
                "literary_script_packet",
                ["story-development"],
                purpose="Write or repair the literary screenplay from the approved development packet.",
                notes=["Preserve protected user dialogue unless revision was requested."],
            )
        )

    directing_skills = ["script-breakdown"]
    if content_mode == "animation" or input_type == "animation_concept":
        directing_skills.append("animation-direction")
    directing_skills += ["camera", "performance", "lighting", "sound-design", "storyboard"]
    stages.append(
        _stage(
            "directing_packet",
            directing_skills,
            purpose="Translate the approved script and narrative method into audiovisual language: required structured shots, blocking, camera, performance, lighting, sound, continuity, and asset requirements.",
            notes=[
                "The formal shot table/SHOT_IR is required before motion-prompt.",
                "Storyboard images, first/last frames, and per-shot keyframes are risk-based optional assets.",
            ],
        )
    )
    stages.append(
        _stage(
            "asset_generation_packet",
            ["character-design", "scene-design", "prop-design", "palette-design", "batch-render"],
            purpose=f"Create and review {target_image_platform} asset prompts, manifests, and simulated/manual image slots from the approved directing packet before they become references.",
            notes=[
                "Default image prompt target is GPT Image 2; use another image platform only when the user explicitly selects it.",
                "When another image platform is explicit, compile that platform's prompt contract rather than reusing GPT Image 2 wording unchanged.",
                "In simulation/manual_render, batch-render plans and tracks only; it does not call a provider.",
                "Each visual asset gets at most three candidates per cycle; a third failed review must name the asset and stop for human correction or adoption.",
                "No per-shot image is required unless risk or the user explicitly requires it.",
            ],
        )
    )
    stages.append(
        _stage(
            "video_prompt_packet",
            ["motion-prompt"],
            purpose=f"Compile final {target_platform} video prompts only after the shot plan, asset prompts, and reference responsibilities are approved.",
            notes=[
                "Use the selected platform's current official task format; do not translate a Seedance shell into another platform by renaming headings.",
                "Recheck volatile official platform facts before a real submission.",
                "Never invent @image, @video, or @audio bindings.",
            ],
        )
    )

    common["stages"] = stages
    common["canonical_stage_order"] = [stage["stage_id"] for stage in stages]
    common["stop_after"] = "video_prompt_packet_human_gate"
    if input_type == "continuation":
        common["recovery_requirement"] = "read_current_project_state_before_proposing_new_story_facts"
    return common


def flatten_skill_order(route: Mapping[str, Any]) -> list[str]:
    """Return producer and review calls in their route order for validation/UI use."""
    order: list[str] = []
    for stage in route.get("stages", []):
        order.extend(stage.get("producer_skills", []))
        reviewer = stage.get("review_skill")
        if reviewer:
            order.append(str(reviewer))
    return order
