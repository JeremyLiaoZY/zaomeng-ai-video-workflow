# Workflow Skills

This folder holds the project's workflow skills. They are not a replacement for the user's Seedance 2.0 prompt rules. They are the production shell around that prompt brain.

## Pipeline Skills

1. `script-breakdown` - translate the approved series/episode story hierarchy, literary script, and narrative method into scene, beat, and production structure
2. `storyboard` - required formal shot tables/SHOT_IR; visual boards and keyframe images are risk-based optional
3. `camera` + `performance` + `lighting` + `sound-design` - build the audiovisual execution language for the formal shot plan
4. `character-design` - character prompts, identity anchors, costume, and face/body consistency
5. `scene-design` - location prompts, story-serving spatial masters, and spatial continuity
6. `prop-design` - prop/product/material prompts and state assets
7. `palette-design` - palette assets and color logic
8. `batch-render` - image prompt review, generation planning, and manifest updates; it does not imply a provider call
9. `motion-prompt` - final target-platform prompt compilation after shot and asset approval
10. `audio-render` - rights-aware audio cue planning, audio generation handoff, manifest updates, and stem tracking
11. `video-render` - video generation planning and final video manifest
12. `auto-edit` - closed-set edit planning, cross-platform edit contracts, cue-sheet-driven BGM/SFX placement and ducking, FFmpeg assembly, stems, media evidence, and review handoff

## Intelligence Skills

These skills decide what professional packet should exist before the craft
pipeline starts. They do not replace downstream production skills.

1. `universal-intake` - route no-idea, vague idea, long-form, rough script, product, reference, real-experience, character/world, and continuation inputs
2. `story-development` - develop alternatives, beats, scenes, and revisions while separating source facts from generated proposals
3. `campaign-creative` - turn a bounded brand/product brief into distinct campaign routes with claim and measurement limits
4. `commerce-ugc` - create product/platform/creator/CTA hypotheses without inventing performance guarantees
5. `short-video-director` - connect topic, opening, proof/process, presentation, camera, sound, edit rhythm, and ending
6. `animation-direction` - declare pose, timing, hold, graphic break, sound, and repair intent before storyboard or motion prompting
7. `editorial-doctor` - diagnose accepted material and route the smallest feasible repair without silently selecting Takes or rebuilding the whole packet

## Craft Skills

1. `camera` - shot size, lens, composition, camera movement
2. `performance` - acting, micro action, body weight, emotional leakage
3. `lighting` - light source, contrast, color, atmosphere
4. `sound-design` - dialogue, ambient sound, action sound, music, audio narrative

## System Skills

1. `review` - gate checks and repair diagnosis
2. `evolution-engine` - turn repeated failures into reusable rules
3. `goal-creator` - turn vague user goals into project goals
4. `skill-builder` - add a new reusable skill when the workflow repeatedly needs it
5. `workbench-design` - audit, shape, implement, and verify the creation page, production canvas, and workbench UI without replacing project truth

## How To Use

Pick only the skills required by the current task. For example:

- User gives a rough story idea: `universal-intake` + `story-development`, then the production route
- User has no idea or an unclear starting point: `universal-intake`, then the single route it selects
- User gives a novel, long outline, or materially broken draft: `universal-intake` + `story-development`, then `script-breakdown`
- User gives a brand/product campaign goal: `campaign-creative`; add `commerce-ugc` for creator/ecommerce/platform variants
- User wants a platform-native short video: `short-video-director`, then only the required story/commercial/craft skills
- User wants stylized animation or motion graphics: `animation-direction` before `storyboard` or `motion-prompt`
- User returns a failed Take, transition, or rough cut: `review` + `editorial-doctor`, then the smallest upstream repair owner
- User wants accepted clips automatically assembled on Windows or macOS: `auto-edit`, then independent `review`
- User asks to build or improve the Jimeng-style creation page, canvas, workbench, media viewer, or Windows/web UI: `workbench-design`
- User gives a script and asks for assets: `script-breakdown` + `character-design` + `scene-design` + `prop-design` + `palette-design`
- User gives a script and wants final prompts: `script-breakdown` + formal `storyboard`/SHOT_IR + craft skills + asset prompt registration + `motion-prompt`
- User gives reference video plus assets: recover the approved script/shot context, resolve reference authority, then `camera` + `performance` + formal shot planning + `motion-prompt`
- User wants a full project package: run the pipeline skills in order and record outputs in manifests.

Each skill writes stage-level outputs. The final deliverable is not one chat answer; it is a project folder containing script packets, asset prompts, shot packages, manifests, and export packs.

The script is the spine of the shared route. Narrative method and audiovisual language are resolved before the formal shot plan; asset prompts follow the approved shot plan; `motion-prompt` is last and compiles the explicitly selected platform's current official task format. GPT Image 2 is the default image-prompt target and Seedance 2.0 is the default video-prompt target. Any other image or video platform requires explicit user selection; alternate video platforms also require official-source revalidation before real submission.

Director talk is a cross-stage method, not a separate standalone pipeline skill. Use it at key stages and complex shots to lock intent before turning that intent into structured output.

Reusable directing contracts stay inside the existing owners rather than
becoming dozens of overlapping skills:

- `scene_blocking_map` is owned by `scene-design` and consumed by `storyboard`;
- `emotion_curve` is owned by `story-development`, with craft externalization
  owned by performance/camera/lighting/sound/edit;
- `action_board` is owned by `storyboard`, with camera and performance as craft
  owners;
- only approved matching revisions compile through `motion-prompt`.

For series work, keep four separate story records: `series_bible` → `master_series_outline`/`episode_map` → current `episode_outline` → current `literary_script`. A master-outline revision invalidates affected episode outlines until they are reviewed again; episode outline and literary script keep independent AI and human gates.

Director sound intent becomes an `audio_cue_sheet` before auto-edit. It decides whether music is needed, assigns exact dialogue/voiceover/Foley/atmos/music/VFX cues and sync anchors, records rights status, and carries an explicit mix policy. Only accepted cues with cleared rights, or clearly labelled structural-simulation cues, may become renderable tracks.
