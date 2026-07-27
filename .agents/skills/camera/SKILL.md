---
name: camera
description: Use when a shot needs shot size, lens, composition, camera position, camera movement, movement speed, subject anchor, or transition camera logic.
---

# camera

Use this skill when a shot needs lens, shot size, camera position, camera movement, framing, or transition logic.

## Purpose

Translate dramatic intent into camera language that a video model can follow.

Read the approved `STYLE_LOOK_SOUND_BIBLE` before designing a key scene. Its
`aesthetic_direction` is the project-level camera input: audience stance,
perception order, spatial grammar, temporal rhythm and contrast logic. Turn
those into reachable framing and path choices; do not merely repeat an
abstract mood label or invent a competing style route at the final prompt.

This skill is the craft owner of camera decisions. It receives the story-stage reason from `script-breakdown`, turns it into a reachable plan before prompt writing, and hands the plan to `storyboard`. `motion-prompt` compiles this decision; it must not invent spectacle after the shot has already been designed.

## Camera Slots

Fill only what matters:

- shot size
- camera height
- camera angle
- lens / focal feel
- composition
- movement
- movement speed
- subject anchor
- start and end framing
- transition into or out of the shot
- camera decision: `SIMPLE`、`COMPOSITE`、`COMBINATION` or `LONG_TAKE_STAGED`
- camera role: companion, pursuer, witness, hidden observer, left-behind observer, or result witness
- physical carrier / reachability: tripod, stabilizer, shoulder, vehicle follow, low ground path, limited rise, or other physically plausible support
- path beats: start anchor → trigger → foreground/turn/terrain passage → reveal → deceleration/relock → end composition
- foreground layers and parallax source
- focus / occlusion plan, reveal node, edit interface, and sound perspective
- complexity budget: action, dialogue, group blocking, VFX, fluid, product text, and spatial constraints

## Side And Coordinate Disambiguation

For hand use, turns, reverses, orbiting cameras, products, weapons, doors, furniture, or cross-shot continuity, keep four internal coordinate frames distinct:

- `BODY_SIDE`: the character's own left/right hand or foot and body front/back
- `SCREEN_SIDE`: current frame left/right/center and foreground/midground/background
- `WORLD_SIDE`: stable room/set direction such as door side, window side, corridor direction, or real-world orientation
- `OBJECT_SIDE`: handle, blade, pump, chair back, table edge, contact face, and object orientation

Camera movement may remap `SCREEN_SIDE`; it must not silently swap `BODY_SIDE`, drift `WORLD_SIDE`, mirror the subject, or change the contacted `OBJECT_SIDE`. Final prompts use clear natural language rather than exposing these labels.

## Movement Rules

- One beat gets one main camera movement.
- A compound movement is allowed when it is clearly `one main movement + one supporting movement` and both are motivated by the subject action.
- Do not pile push, pan, tilt, orbit, crane, and zoom together as unrelated motion.
- If the camera should not move, explicitly say fixed camera, locked frame, or stable tripod shot.
- Camera movement should anchor to action: follow the hand, catch the turn, orbit the duel, push into the realization, hold on the object.
- First answer: where does the audience stand, why does the camera move now, and what becomes newly readable after it moves? If the answer is nothing, use a fixed frame or a small composition correction.
- Choose `COMPOSITE` only when one continuous viewing goal needs a primary move plus one or two time-ordered auxiliaries, such as follow → slight rise → reframe for the reveal. Choose `COMBINATION` when several shots or long-take stages each carry a different camera job, such as establish route → carry speed → show reaction → re-establish result.
- Do not choose complexity by genre alone. Strong triggers include a route through space, information reveal, power reframe, relationship-distance change, action direction change, mechanism traversal, group movement, or an irreversible decision. A quiet confrontation can still be fixed-camera; a chase can still simplify when action readability is already overloaded.
- Make speed from relative foreground/midground/background movement, reachable route, parallax, terrain or corridor compression, light sweep, and sound perspective. Do not substitute full-frame blur, arbitrary shake, impossible orbit, or a camera that crosses walls.
- After fast or complex movement, relock the subject in a readable end composition.

## Scene Type Hints

- Ritual and power: slow push, locked symmetry, low angle, measured hold.
- Intimacy: close lens, shallow movement, reaction hold.
- Comedy interruption: stable setup, sharp cut-in, object reaction.
- Action: movement follows physical force and direction, not random energy.
- Reference dance or AI+live-action: preserve action rhythm and body path before adding style.

## Complex Action Handoff

When a fight, chase, fall, collision, crowd escape or repeated physical exchange
cannot be read from one simple action sentence, consume an approved
`action_board_id + revision` before final camera design.

- `CHOREOGRAPHY_FIRST`: protect readable paths, contact geometry, counters and
  result states; camera stays wide or relational enough to understand cause.
- `IMPACT_FIRST`: prioritize one decisive impact/reaction while preserving the
  minimum spatial evidence needed to understand it.
- `HYBRID`: alternate legible exchange coverage with selected impact emphasis;
  do not make every beat a close-up or every camera path complex.

The action board owns actor, target, path/contact, counter, physics and end
state. Camera owns the reachable observation plan. A camera move may clarify
force and information but may not invent contact, teleport participants, cross
the declared axis without a motivated remap, or hide every result state.

## Output

Provide a camera decision card for storyboard first, then a camera sentence that can be placed inside a Seedance prompt. Keep it visual and operational; use natural language in the final prompt and never expose internal field names.

When a shot has `02_shots/shot_XXX/shot_ir.json`, write the approved camera
decision there as the craft owner: reason, role, carrier, start/end, path
beats, primary/auxiliary movement, speed, focus, occlusion, parallax, reveal,
end composition and complexity budget. Do not keep a second conflicting camera
plan only in chat or a prompt draft.

When a reference image or video informs framing, scale, path, speed, or reveal,
first register what the source visibly contains, what the user wants preserved,
changed, and prohibited, and which dimensions are transferable versus source-
specific. Use `templates/runtime/reference_analysis_record.template.json` for
the record and wait for human approval. Then cite the approved
`reference_analysis_id` in `camera.reference_analysis_ids`; transfer only the
approved framing/path/speed/reveal dimensions, never incidental people,
locations, costumes, narrative or named-director style into a model prompt.

Use these local references when the shot needs stricter camera grammar:

- `references/movement-dictionary.md`
- `references/lens-focal-length.md`
- `references/angle-shot-emotion.md`
- `examples/camera-clause-library.md`
