---
name: reference-reconstruction
description: Use when a reference image or video must be analyzed, reverse-engineered, reconstructed as an original text-to-image prompt, transferred to a new character or scene, or compared with a generated candidate. Separates analysis-only references from references actually passed to a generator, preserves the dominant visual skeleton, and routes character identity through character-design.
---

# Reference Reconstruction

## Purpose

Turn a real reference image or video into an observable, rights-aware and
testable generation contract. This skill is for reconstruction and transfer,
not for copying a source identity, brand, artist name, slogan or protected
character.

Read `references/reconstruction-contract.md` before compiling or reviewing a
reconstruction prompt.

## First Decision: Select The Reference Route

Choose exactly one route before analysis:

- `DIRECT_REFERENCE`: the source is analyzed and will also be supplied to the
  downstream generator. The final prompt may assign a real uploaded reference
  a bounded responsibility.
- `ANALYSIS_ONLY_TEXT_GENERATION`: the source is visible for analysis, but the
  downstream generator will receive text only. Compile a self-contained prompt.
  Do not write `参考图片`, `使用上传图片` or an invented `@图片N`.
- `TEXT_ONLY_NO_SOURCE`: no source is available. Produce an original visual
  hypothesis, not a strict reconstruction claim.
- `VIDEO_TRANSFER`: a real video is available. Transfer only approved,
  observable temporal, action, camera or reveal logic; do not inherit identity,
  brand, dialogue, sound, story or named style by default.

If the user's wording is ambiguous, infer the safest route from the actual
materials and requested downstream tool. Ask only when the choice materially
changes rights, cost or the required source binding.

## Select The Output Mode

Honor the requested deliverable:

- `PROMPT_ONLY`: lead with one complete, self-contained prompt. Do not make the
  user ask again for the full prompt.
- `ANALYSIS_PLUS_PROMPT`: give a compact evidence summary, then the full prompt.
- `DIAGNOSTIC_DELTA`: compare a candidate against the frozen contract and return
  only the smallest repair.
- `ASSET_CARD`: hand the approved result to character, scene, prop, palette or
  composition asset ownership.

When the user asks for “整段提示词”, “直接给提示词” or equivalent, use
`PROMPT_ONLY`.

## Build The Reconstruction Contract

Record:

1. reference route and requested output mode;
2. source, rights status and authorized use;
3. observable facts and `NOT_OBSERVABLE` dimensions;
4. three to five dominant visual anchors;
5. subject count, identity, scale and placement;
6. spatial topology, layers and occlusion;
7. framing, camera position and visible perspective;
8. light, palette, material and atmosphere;
9. transfer, replacement and prohibition boundaries;
10. acceptance criteria and known failure risks.

Use the nine dimensions as a diagnostic coverage vector, not nine equal prose
headings. Weight the dimensions by their importance to this reference.

## Preserve The Dominant Skeleton

Before style words, lock the relationships that determine whether the image is
recognizably correct:

- dominant area proportions and visual hierarchy;
- subject count, relative scale and screen position;
- spatial enclosure, depth layers and foreground occlusion;
- camera height, angle, lens feel and crop;
- dominant light distribution and palette only after the structure is stable.

For multiple sources, assign one owner source to each dimension. Never average
conflicting composition, identity, lighting or action evidence across sources.

Reverse-caption or tag extraction is only a candidate description. It never
replaces geometry, topology, identity and acceptance analysis.

## Compile The Prompt

Compile in this order:

1. target use, aspect ratio and output type;
2. dominant skeleton and visual hierarchy;
3. subjects, identity rules and spatial relationships;
4. camera and composition;
5. lighting, palette, materials and atmosphere;
6. three to seven high-risk exclusions;
7. observable acceptance criteria when useful.

Prefer a compact hierarchy of strong relationships over repeated synonyms and
large negative lists. Do not make unverified “one prompt guarantees exact
reconstruction” claims.

For a character or real-person task, invoke `character-design`:

- establish `CHAR_<ID>_BASE`;
- separate immutable identity from `LOOK_<NN>` and state variants;
- preserve only authorized identity evidence;
- keep source identity non-transferable when authorization is absent.

## Review And Iterate

Compare the candidate with the frozen contract, not with whether it merely
looks attractive.

Route the result as:

- `KEEP`: all dominant anchors pass;
- `IMAGE_EDIT`: local geometry, identity or object defect with a stable base;
- `REROLL`: prompt is sound but generation is locally unstable;
- `REWRITE`: prompt emphasis or ambiguity is the main failure;
- `REBUILD`: dominant skeleton, source route or identity contract is wrong.

If the skeleton fails, return to the contract and `REBUILD`; do not keep
appending repair paragraphs to a wrong foundation. For a local failure, freeze
the passing dimensions and change only one to three variables per round. Stop
after at most five bounded rounds and surface the unresolved asset or decision
for human review.

No similarity score, caption score, aesthetic score or producer self-review may
approve the result. AI review and human approval remain separate.

## Handoff

After approval, route the result to the owning asset or production skill:

- character identity or views -> `character-design`;
- location topology -> `scene-design`;
- product or evidence object -> `prop-design`;
- color system -> `palette-design`;
- frame or shot geometry -> `camera` and `storyboard`;
- final generation prompt -> `batch-render` or `motion-prompt`;
- candidate diagnosis -> `review`.

Do not claim that a prompt, asset or render exists unless a real file or tool
result exists.
