---
name: editorial-doctor
description: Use when accepted takes, a rough cut, a transition, continuity, rhythm, or sound boundary has a diagnosed problem and the team needs the smallest safe repair plan.
---

# editorial-doctor

## Purpose

Diagnose an editorial or temporal issue and produce a `repair_candidate_packet`, not a silent cut change or a new generation job.

## Packet

Record: reviewed source Take/version; intended narrative beat; declared temporal intent; issue classification; evidence/time range; available handles/material; sound boundary; repair options; smallest recommended repair; re-review requirement.

## Rules

- Never auto-select a Take, alter a cut, duplicate frames, add interpolation, or submit regeneration.
- If a requested transition lacks source handles or compatible material, say it is infeasible and offer hard-cut, re-edit, new-material, or separate-repair options.
- Preserve declared holds, jumps, and expressive breaks from `animation-direction` unless the user changes the intent.
- Separate technical infeasibility, continuity error, rhythm preference, and creative disagreement; they require different owners.
- Every proposed repair creates a new candidate/version for `review`; it does not replace the existing accepted source.
- For an action that may need a cut, preserve usable handles before the
  anticipation, around the action apex and after the reaction/settling state.
  Judge handle length from the actual action and edit rhythm; do not hard-code a
  universal half-second.
- Use J-cuts or L-cuts only when the real dialogue, ambience, music or foley
  tail can bridge the edit without changing story meaning. Sound overlap is an
  editorial option, not evidence that missing picture continuity is solved.

## Handoff

- Story/rhythm root cause -> `script-breakdown` or `story-development`.
- Shot sequencing/camera root cause -> `storyboard` or `camera`.
- Performance/motion root cause -> `performance` or `animation-direction`.
- Sound root cause -> `sound-design`.
- Prompt/coverage/material gap -> `motion-prompt`, `batch-render`, or `video-render` in manual planning mode only.
- All repair candidates return to `review`.

## Review Checks

- Does the diagnosis cite a real supplied Take/version or explicitly state material is missing?
- Is the repair proposal smaller than a global rewrite?
- Are declared stylistic discontinuities protected?
- Is re-review required before the next stage?
