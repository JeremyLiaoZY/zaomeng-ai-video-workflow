---
name: storyboard
description: Use when turning story beats into shot packages, shot_brief files, first/last frame prompts, keyframe plans, continuity_state, or storyboard boards.
---

# storyboard

Use this skill when the user asks for分镜, shot package, first/last frames, keyframes, storyboard boards, continuity_state, shot_brief, or a stage between script and video prompt.

## Purpose

Turn story beats into executable shot packages.

This skill decides what each shot must show, where it begins, where it ends, what image assets it needs, and how the next shot catches it.

## Outputs

For each shot:

- `shot_ir.json`
- `shot_brief.md`
- `first_frame_prompt.txt`
- `last_frame_prompt.txt`
- `voice_direction.md`
- `continuity_state.json`
- `shot_manifest.json`

For the episode:

- `04_exports/shot_list.csv`
- optional `storyboard_prompt.md`
- optional `keyframe_packet.md`
- optional `emotion_curve.json`
- required `action_board.json` for a complex fight, chase, collision, crowd
  escape or repeated physical exchange that cannot be safely represented by a
  single action stage

## Shot Brief Must Include

- narrative function
- emotional function
- scene and time
- main subject
- action start
- action end
- camera idea
- camera decision: `SIMPLE`、`COMPOSITE`、`COMBINATION` or `LONG_TAKE_STAGED`, with the narrative reason it was selected
- camera role and embodied carrier when movement matters: who/what the camera is in relation to the event, and a physically reachable rig or path
- camera start/end, primary move, staged auxiliary move(s), speed curve, reveal node, focus/occlusion plan, foreground/parallax source, end composition, edit interface, and sound perspective when the shot uses a compound path
- camera complexity budget: what action, dialogue, group blocking, VFX, fluid, product-text, or space constraint limits movement complexity
- lighting state
- sound state
- asset references
- state-variant dependencies
- composition / blocking dependencies
- approved scene blocking-map ID and revision when recurring positions, formations, paths, or axis rules control the shot
- approved emotion-curve ID and revision when emotional triggers, reaction
  holds or audience-state changes control the shot
- approved action-board ID and revision when staged physical exchanges,
  contact geometry or action-camera mode control the shot
- first-frame handoff
- last-frame handoff
- for a significant shot/sequence, one `cross_craft_intent_handoff`: narrative priority, spatial/visual anchors, sound priority, allowed deviations, owner, and revision trigger shared by camera, art, light, color, sound, and edit
- for every non-hard-cut boundary, a `transition_contract`: previous Take/version and end state, next Take/version and start state, cut point, visual/audio transition type and purpose, target duration/alignment, available handles, motion/dialogue/ambience tails, allowed change, forbidden jump, and whether new material is permitted

## Shared SHOT_IR

`shot_ir.json` is the single structured handoff for a complex shot. It does
not replace the readable `shot_brief.md`; it prevents the same decision from
being separately invented by performance, camera, sound, action/VFX and the
final prompt stage.

- `storyboard` owns director intent, shot skeleton, visible opening/end state,
  dependency list, the selected approved scene-blocking-map revision, and the
  decision to request an action or skill board.
- `camera` owns camera fields and the complexity budget.
- `performance` owns performance beats and dialogue-plan behavior.
- `sound-design` owns typed layers and sound tail.
- action / VFX work owns action stages, contact/physics chain and registered
  ability state.
- `motion-prompt` compiles approved natural-language decisions; it does not
  silently invent a replacement plan when an approved SHOT_IR exists.

Keep the IR `draft` until the relevant upstream decisions are checked. Mark it
`approved` or `locked` only when its current shot ID, camera, blocking and
sound decisions agree with the shot package.

When `ability_loadout` is non-empty, it must name only registered abilities and
also record `episode_id`, `scene_id`, and a concrete `combat_state`. The
registry, episode loadout and scene budget are reviewed independently; the IR
does not invent an undeclared ability or bypass a cooldown/energy state.

## Shot Count

Do not force a fixed number. Choose shot count by scene function:

- ritual / atmosphere / power display: fewer shots, more hold
- action / chase / fight / panic: more shots, physical beats
- dialogue / confrontation: reaction holds matter
- product demonstration: product exposure level controls shot design
- AI+live-action reference: preserve action rhythm and replacement layers

## First And Last Frames

First frame should catch:

- previous body posture or spatial position
- gaze direction
- prop location
- light state
- sound tail when relevant

Last frame should leave:

- action tail
- gaze tail
- sound tail
- prop handoff
- next movement setup
- hook or transition

## Rules

- Do not make each micro-action a separate shot unless the rhythm calls for it.
- Merge actions that naturally play as one beat.
- A shot is allowed to be still if stillness carries power, fear, waiting, ritual, or aftermath.
- If a first or last frame depends on who stands where, which prop has already been removed, or what visible damage/staining/wetness state the scene is in, resolve that through state variants and composition references before pretending the frame is stable.
- When a project-level blocking map exists, bind the current shot to its exact approved revision and record only the shot's start/end deviation in `SHOT_IR`. Do not silently redraw the whole room or swap world-left with screen-left.
- If the blocking map is missing, draft, rejected, stale, or conflicts with the camera axis, surface that in director talk and keep the dependent shot draft. Do not let `motion-prompt` guess a replacement layout.
- For complex skill/fantasy/action scenes, create a skill or action board before video prompts.
- Use `templates/shot_package/action_board.template.json` for complex physical
  action. It must name stable participants, at least two ordered stages,
  actor/target, intent, path/contact, reaction/counter, physics/result, camera
  observation, sound sync and a readable end state. Bind an approved scene
  blocking-map revision when room geography matters.
- An action board is a generated-film planning artifact, not real stunt,
  weapons or combat instruction. Real-person production requires a separate
  qualified safety process outside this workflow.
- Use `templates/story_engine/emotion_curve.template.json` when a reaction hold,
  emotional reversal, explosive beat or aftermath controls shot density. Do
  not let a generic emotion-to-shot lookup override the scene's approved
  trigger, performance and director intent.
- Resolve the camera decision before drafting final keyframes or video prompts. `camera` owns the actual path design; `storyboard` records the approved plan in the shot package and continuity state. Do not leave a vague "电影感运镜" placeholder for `motion-prompt` to invent at the end.
- A composite move uses one primary movement plus no more than two same-goal staged auxiliaries inside one continuous shot. A combination design distributes different camera jobs across multiple shots or clearly staged parts of a long take; it does not make every shot complicated.
- A cross-craft disagreement becomes a visible review item. Do not let one craft silently compensate for a conflicting camera, art, light, color, sound, or edit decision late in prompt assembly.
- A hard cut needs no decorative transition. If a requested transition lacks source handles or compatible endpoints, route to `editorial-doctor` for hard-cut, re-edit, new-material, or separate-repair options; never silently freeze, repeat, or invent frames.

Use `references/grid-method.md` when deciding whether the sequence should become a grid board rather than loose single frames.
Use `templates/storyboard-grid-prompt-template.md` when the board should be written as one render-ready grid prompt.
Use `references/dual-frame-examples.md`, `references/pacing-curve.md`, and `references/storyboard-method.md` when deciding board density, dual-frame logic, and whether a board is needed at all.
Use `examples/orbital-tow-p05-gravity-flip.md` and `templates/storyboard-prompt-template.md` when a complex action beat needs a concrete board example before drafting.

When the user is effectively asking for treatment-to-shots conversion or denser multishot planning, also use these vendored references when useful:

- `../../../vendor/emily2040-seedance-2.0/references/shot-list-continuity.md`
- `../../../vendor/emily2040-seedance-2.0/references/dense-storyboard-mode.md`
