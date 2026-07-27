---
name: animation-direction
description: Use when an animation, motion-graphics, stylized performance, or generated movement sequence needs pose, timing, hold, graphic-break, sound, and review intent before storyboard or prompt assembly.
---

# animation-direction

## Purpose

Turn dramatic intent into a `temporal_intent_contract` that makes pose changes, timing landmarks, declared holds, graphic breaks, sound boundaries, and permitted repair classes visible.

## Contract

Record: narrative beat; motion segment range; entry/exit state; intended pose/state changes; timing landmarks; blend or hard-cut intention; declared hold, jump, loop, smear, or graphic break; sound-sync boundary; reusable/non-reusable status; available reference/material state; and allowed repair classes.

## Rules

- A declared held pose, jump cut, loop, stylized deformation, or graphic discontinuity is creative intent, not a continuity error to smooth automatically.
- Review mechanical continuity (entry/exit state, timing, sync) separately from expressive discontinuity (smear, hold, jump, graphic transformation, stylized loop).
- Local repair must preserve the declared segment and sound boundaries or request a new candidate version.
- Flag only undeclared discontinuity, unclear state change, material insufficiency, or a mismatch with the stated contract.
- Do not claim animator approval, physical correctness, editable source data, or a generated result.
- Do not interpolate, freeze, replace, or submit a repair. Propose bounded options only.
- Keep character/world facts from the approved upstream packet; do not invent new action, identity, or style rules.

## Hybrid Render Contract

For a painterly 2D / 3D hybrid, do not rely on a style name alone. Split the
look into two controlled layers:

- 3D support layer: stable space, volume, light direction, material response,
  camera depth and physically readable contact;
- 2D expression layer: contour simplification, proportion/expression design,
  hand-painted texture, brush grouping, controlled color blocks and declared
  smear/hold/deformation.

Review the join between the layers. Reject plastic-toy smoothness, uniformly
glossy materials, texture pasted without form response, or photoreal detail that
erases the intended animation language. A successful hybrid keeps cinematic
space and light while allowing the drawn layer to control expression.

## Handoff

- Route approved acting details to `performance`.
- Route camera/shot needs to `camera` and `storyboard`.
- Route light and sound boundaries to `lighting` and `sound-design`.
- Route prompt assembly to `motion-prompt` only after the temporal intent is clear.
- Route an observed failure to `editorial-doctor` and `review`.

## Review Checks

- Are declared expressive breaks preserved?
- Is the proposed repair limited to the smallest permitted class?
- Does the packet distinguish an aesthetic choice from an unavailable source/material condition?
