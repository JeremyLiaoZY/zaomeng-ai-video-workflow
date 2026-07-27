---
name: batch-render
description: Use when image prompts are ready and the project needs image generation planning, render manifests, dependency ordering, or actual image asset tracking.
---

# batch-render

Use this skill when image prompts are ready and the user wants to generate or organize actual image assets.

## Purpose

Plan and track image generation for characters, scenes, props, palettes, styleframes, keyframes, and storyboard boards.

If no image generation tool is connected or invoked, this skill creates a dry-run render plan and manifest. It must not claim that images were generated.

## Inputs

- `01_assets/reference-index.md`
- character/scene/prop/palette prompts
- first/last frame prompts
- storyboard prompts
- existing asset images

Before actual render, the preceding `directing_packet` must have passed AI and
human review. Then the asset-generation stage runs automatically: asset prompts
must pass prompt review before submission, and each generated image must pass
image review before it becomes an approved reference. Do not stop for human
approval after every prompt or every image; collect the approved asset batch for
the next package-level human gate when one is required.

If the directing package is not fully approved yet, stay in dry-run planning
mode and do not treat the project as render-ready.

## Outputs

- `01_assets/render_manifest.json`
- generated image files when a real generator is used
- dry-run render plan when no generator is used
- updates to `01_assets/reference-index.md`

## Planning Rules

- Use `reference-index.md` as the single truth source.
- Assets without image dependencies can be generated first.
- Images that depend on existing character, scene, prop, or style references must wait until those references exist.
- Storyboard and keyframes should use the relevant reference assets.
- Record each image's prompt source, reference inputs, output path, status, and review state.

## GPT Image 2 Prompt Contract

Default image generation and local image editing to GPT Image 2 unless the user selects another model. Compile each prompt in this order:

1. task and output specification;
2. each real reference image's narrow authority;
3. subject identity, count, structure and current state;
4. composition, camera and spatial relationships;
5. lighting, palette and material response;
6. elements that must remain unchanged;
7. high-value exclusions and observable acceptance criteria.

Put the desired visible result first. Use concrete light, surface, geometry and layout descriptions instead of magic render-engine names or empty quality adjectives. One image should serve one main asset function and show one visible moment. For edits, say exactly what changes and freeze all unmentioned identity, pose, costume, scene, composition and lighting. When references conflict, resolve them by assigned attribute authority rather than upload order.

## Realism Contract

Do not use a bare `realistic`, `cinematic`, or `真人感` label as a substitute for
visible constraints. Apply only the relevant parts of this contract:

- Character identity: natural facial asymmetry, age-consistent skin microtexture,
  hairline and ear-side flyaways; reject beauty-filter smoothing, waxy skin and
  celebrity-like glamorization.
- Costume and full body: fabric-specific roughness, pose-and-gravity-driven
  folds, localized wetness, complete foot contact and plausible contact shadows.
- Prop and scene: coherent source direction, material-specific reflection and
  roughness, scale-consistent seams/wear, and grounded overlap/contact.
- Narrative keyframe: one to three visible action-caused performance cues such
  as a delayed gaze, finger hesitation, shoulder drop or weight shift. Do not
  force story performance into neutral identity or turnaround boards.

Record these as image-review criteria, not as a claim that the generated image
is a real photograph or a real person.

## Multi-View Board Handoff

A four-view or six-view board is useful for human planning, spatial continuity
and selecting a camera reference, but it is not automatically a safe video
input. A video model can interpret a contact sheet as multiple people, multiple
locations or a collage. By default:

- generate the board only when it has a single declared time/state and each
  cell has a narrow camera or blocking responsibility;
- review the board as a planning asset, then crop and register the one cell
  that matches the current video shot;
- submit that single crop with the relevant identity, prop and scene references,
  rather than submitting the whole board to Seedance;
- when people in the crop conceal a door, stair, set dressing or prop position,
  include a clean-plate scene reference that owns the unoccluded geometry,
  material and light; keep the crop responsible only for current blocking;
- submit a whole board only after an explicit same-task model test proves it
  improves the intended route without identity or layout drift.

## Bilingual Prompt Contract

When the user needs Chinese-readable prompts, maintain two aligned fields for
every prompt when cross-platform portability is useful:

- `prompt_zh`: the Chinese submission or reading source.
- `prompt_en`: a faithful English portability reference when needed.

Do not assume English is inherently better. Use the user's chosen language as
the default submission source. For a Chinese user and an unverified or
Chinese-first provider, submit `prompt_zh`; use `prompt_en` only when official
provider guidance or a same-task A/B test shows a material advantage. Do not
submit a mixed bilingual body unless the provider explicitly benefits from it.
Both copies must preserve subject identity, states, dependencies, composition,
light, exclusions and acceptance constraints; neither is a loose summary.
Record the chosen submission language and any language comparison result in the
render manifest.

For complex or ambiguous creative choices, present exactly four paths before bulk rendering: three concrete director-recommended options plus one custom free-text option. Do this only at a meaningful decision gate—project direction, style route, asset strategy or a difficult keyframe—not for every routine asset.

## Review State

Each rendered image should be marked:

- `planned`
- `generated`
- `needs_review`
- `approved`
- `rejected`
- `stale`
- `blocked`

## Bounded Visual Target Loop

When a real image provider and a real visual reviewer are available, use one
target contract for both the initial candidate and later repairs:

1. lock the asset's single production duty, hard visible requirements and each
   real reference image's narrow authority;
2. generate a low-cost T2I candidate when there is no image dependency, or an
   I2I candidate when approved references exist;
3. have the independent visual reviewer describe the visible state before
   comparing it with the target;
4. separate matched requirements, blocking deviations, likely root cause,
   elements to preserve and the smallest repair scope;
5. regenerate only the bounded repair, then repeat review;
6. stop on AI compliance and wait for the human packet gate, or stop after three
   attempts, missing evidence, non-improving drift or human override.

Do not use a vague aesthetic score as the stop condition. Do not raise quality
or resolution while prompt/reference conflicts remain. A dry run records this
route but never claims that a candidate or VLM verdict exists.

## Rules

- Keep project images inside the project folder.
- Do not scatter generated files in unrelated download or temporary locations.
- If an asset fails identity, view count, layout, or text/no-text constraints, mark it for repair rather than silently using it.
- Do not proceed to real render when `asset_packet` has not passed both AI and human review.

Use these local references when needed:

- `templates/render-manifest-template.md`
- `examples/orbital-tow-render-manifest.md`
