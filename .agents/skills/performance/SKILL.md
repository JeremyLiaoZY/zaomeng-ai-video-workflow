---
name: performance
description: Use when a character feels fake, stiff, overacted, under-acted, emotionally unclear, or when a shot needs actor-like behavior and living-person motion detail.
---

# performance

Use this skill when a character feels fake, stiff, overacted, under-acted, emotionally unclear, or when a shot needs actor-like behavior.

## Purpose

Turn emotion into playable behavior.

## Performance Anchors

Use 2-4 effective details per key character:

- gaze stays, avoids, cuts away, or locks
- breath changes
- jaw, lips, throat, or swallow control
- hand leakage
- body weight shift
- shoulder/neck tension
- fabric or prop contact
- movement aftershock
- voice tail

## Rules

- Strong emotion should not start with shouting or crying unless the scene demands it.
- Let characters suppress, dodge, pretend, freeze, swallow, smile falsely, or move too carefully before emotion leaks.
- Contradictory action must have a reason: lie breaking, status shift, panic, choice, humiliation, tenderness, or loss of control.
- Avoid generic emotion words. Write playable action.
- For background characters, give group rhythm and restraint, not many individual micro-actions.
- When an approved `emotion_curve` exists, performance owns the observable
  behavior fields. Preserve the dramatic trigger and audience-state change,
  but do not merely repeat the internal emotion label. If the curve is draft,
  stale or revision-mismatched, keep the dependent performance proposal draft.

## Video Prompt Use

Video prompts should not list every pore or eyelash. Keep the living-person details that affect motion and continuity.

## Performance Reference Calibration

When a real performance video is supplied, register its authority separately
from identity, costume and scene references. Check that the body parts, hand or
prop contact and weight transfer needed by the shot are visible; record camera
motion, occlusion and timing limitations instead of assuming the reference is
ground truth.

For an important or difficult action, compare a natural take with one slightly
amplified take and select the smallest amplitude that survives model transfer.
Creator heuristics such as “increase by 20-30%” are an optional test range, not
a universal rule. The source performer’s face, body, wardrobe, background and
camera defects must not silently transfer when the reference is responsible
only for motion, rhythm or expression.

## Output

Provide one compact performance paragraph or bullet list per key character in the shot.

For an approved shot package, record the playable chain in
`shot_ir.json → performance`: objective, trigger, first reaction,
masking/tactic, body leak and decision. This is the performance source that
`motion-prompt` compiles; do not replace it with generic emotion adjectives at
the final-prompt stage.
