---
name: video-render
description: Use when final video prompts and reference assets are ready and the project needs video generation planning, video manifests, final handoff, or generated clip tracking.
---

# video-render

Use this skill when final video prompts and reference assets are ready and the user wants to generate, plan, or track actual videos.

## Purpose

Prepare the final video-generation handoff and track generated clips.

This skill is optional. A complete prompt-and-asset package is already a valid deliverable if the user will generate videos manually.

## Asset Binding Clarification

`@char-001`, `@scene-001`, `@prop-001`, `@palette-001`, and similar tags are workflow-layer anchors, not magical raw syntax that every downstream generator understands.

That means:

- upstream writing can use `@` ids to keep references stable
- final render preparation must resolve those ids through `reference-index.md`, `render_manifest.json`, `audio_manifest.json`, and actual file paths
- if the target generator does not support raw `@` notation, do not pass unresolved `@` tags as though the model will understand them

For `manual_render`, this resolution may be done by the human using the prompt pack and asset pack.
For `full_auto_render`, this resolution must be done by the render layer before submission.

## Inputs

- `02_shots/*/video_prompt_seedance.txt`
- optional `video_prompt_kling.txt`
- `01_assets/reference-index.md`
- `01_assets/render_manifest.json`
- `03_audio/audio_manifest.json`
- first/last frame assets
- character/scene/prop references

## Outputs

- `04_videos/video_manifest.json`
- generated video files when a real video tool is used
- `04_exports/full_prompt_pack.md`
- delivery notes

## Rules

- Default target is Seedance 2.0.
- Use Kling only when explicitly requested.
- Do not break one prompt's internal multi-shot sequence into separate submissions unless the prompt was designed as separate clips.
- Record exact prompt version, reference assets, audio assets, duration, platform, status, and review notes.
- Never say a video has been generated unless a real video file exists.

## Delivery State

Track:

- `planned`
- `ready_to_generate`
- `submitted`
- `generated`
- `needs_review`
- `approved`
- `rejected`
- `stale`
- `blocked`

Video failures should go to `review` before rewriting prompts globally.

Use these local references when needed:

- `templates/video-manifest-template.md`
- `examples/orbital-tow-video-manifest.md`

For final handoff, multi-ratio delivery, subtitle-aware exports, and QC-minded render planning, also use these vendored references when useful:

- `../../../vendor/emily2040-seedance-2.0/references/delivery-qc.md`
- `../../../vendor/emily2040-seedance-2.0/references/aspect-ratio-delivery.md`
- `../../../vendor/emily2040-seedance-2.0/references/subtitles-localization.md`
