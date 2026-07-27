---
name: workbench-design
description: Use when designing, reviewing, refining, or hardening the Zaomeng workbench frontend, including the Jimeng-style creation page, production canvas, overview, asset library, generation queue, media viewer, review UI, responsive web layout, or Windows package UI. Provides audit-first visual direction, three calibrated design dials, anti-generic interface checks, implementation discipline, and visual verification while preserving the project's established language and data truth.
---

# Workbench Design

Design a distinctive production tool, not a decorative landing page. Preserve the
existing project language unless the user explicitly authorizes a redesign.

## Inputs

Read the smallest useful set:

- the current screen, route, and user complaint;
- the existing HTML/CSS/JS/component and data source;
- screenshots or reference products supplied by the user;
- the project state and truth boundary behind the UI.

For this repository, read
[`references/zaomeng-workbench-design.md`](references/zaomeng-workbench-design.md)
before changing the workbench, creation page, or canvas.

## Workflow

1. Audit before redesigning. Identify what already works, what must be preserved,
   and whether the issue is visual, interaction, responsive, data, or state truth.
2. Write a compact design intent with user job, information priority, preserve
   list, target device, and success evidence.
3. Set three dials from 1 to 5:
   - `VARIANCE`: how far layout may depart from familiar product patterns;
   - `MOTION`: how much purposeful transition and spatial feedback is useful;
   - `DENSITY`: how much operational information remains visible at once.
4. Choose only the needed operation: `shape`, `critique`, `audit`, `polish`,
   `distill`, `harden`, `adapt`, `bolder`, or `quieter`. These are workflow labels,
   not copied external commands.
5. Implement through the existing data and event paths. Do not create a visual
   mock that bypasses project state, review truth, or provider authorization.
6. Verify in a real browser at desktop and narrow widths. Check keyboard focus,
   text overflow, empty/loading/error states, reduced motion, image/video aspect
   ratio, project isolation, and the exact interaction requested by the user.
7. Run `python3 scripts/audit_workbench_ui.py <frontend-path>` from this skill
   when HTML/CSS/JS changed. Treat findings as evidence to inspect, not permission
   to apply blind global replacements.

## Design Laws

- Let the task determine the visual direction. Do not default to generic SaaS
  cards, purple gradients, centered hero layouts, oversized rounded icon tiles,
  or interchangeable dashboard sections.
- Use hierarchy, spacing, typography, framing, and selective color before adding
  decoration. Every panel must earn its space through a user decision or task.
- Keep motion sparse and causal: reveal state, preserve spatial orientation, or
  confirm an action. Never add animation merely because the page feels empty.
- Do not ban a font, color, card, or radius globally just because it is common.
  Judge it against the established workbench and the current user job.
- Existing operational screens are audit-first. Preserve working interactions,
  selectors, IDs, state contracts, and user changes while improving presentation.
- Reference products provide interaction principles and information structure,
  not branding, logos, proprietary copy, or pixel-for-pixel cloning.
- Keep provider truth visible. `READY_TO_SUBMIT`, manual export, real generation,
  visual review, and human approval are different states.
- Images may crop only where the crop is intentional. Video previews and zoomed
  viewers default to `contain`, especially for vertical media.
- Build for Chinese text expansion, long project names, long asset IDs, Windows
  browsers, keyboard access, and smaller laptop screens.

## Review Passes

Use separate passes instead of one subjective score:

1. `critique`: hierarchy, clarity, attention path, emotional tone, and genericness.
2. `audit`: accessibility, responsive behavior, overflow, media fit, state truth,
   performance, and deterministic anti-pattern findings.
3. `polish`: spacing rhythm, typography, alignment, contrast, copy, and final
   consistency after behavior is correct.

Do not let a strong visual impression hide a broken action, false state, clipped
content, inaccessible control, or provider call without authorization.

## Output

For substantial UI work, leave:

- the implemented interface;
- a short design-intent note with the three dials;
- browser verification evidence and static-audit result;
- remaining functional gaps clearly separated from visual completion.

Hand actual generation, asset, review, and project-state behavior back to their
existing backend owners. This skill owns interface quality, not production truth.
