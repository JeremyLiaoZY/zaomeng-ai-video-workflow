# Reconstruction Contract

## Contents

1. Route contract
2. Evidence and truth boundary
3. Weighted nine-dimension analysis
4. Dominant skeleton
5. Multi-source responsibility
6. Prompt compiler
7. Character and identity route
8. Candidate review
9. Output templates
10. Optional external methods

## 1. Route Contract

| Route | Source available to analysis | Source passed to generator | Final prompt rule |
|---|---:|---:|---|
| `DIRECT_REFERENCE` | yes | yes | cite only a real bound source and give it one bounded responsibility |
| `ANALYSIS_ONLY_TEXT_GENERATION` | yes | no | translate observed relationships into a self-contained prompt; never tell the generator to use the source |
| `TEXT_ONLY_NO_SOURCE` | no | no | label the result an original hypothesis; do not claim strict reconstruction |
| `VIDEO_TRANSFER` | yes | only when explicitly bound | transfer only observable and approved temporal or camera dimensions |

The analysis route and the generation route are different questions. “Do not
use the reference image for generation” does not mean “ignore the image while
analyzing it.” It usually selects `ANALYSIS_ONLY_TEXT_GENERATION`.

## 2. Evidence And Truth Boundary

Every contract separates:

- `OBSERVED`: directly visible or audible in the supplied material;
- `INFERRED`: a bounded interpretation needed for production;
- `NOT_OBSERVABLE`: unavailable from the source;
- `USER_INTENT`: what to preserve, replace and prohibit;
- `EXPERIMENTAL`: a generation hypothesis still requiring a candidate test.

A still image cannot prove original camera motion, edit rhythm, dialogue,
soundscape or off-screen action. A video can show temporal evidence but still
does not authorize copying identity, story, brand, music or dialogue.

Do not use a real artist, director, creator or brand name as a shortcut for
visual analysis. Translate the requested quality into observable composition,
light, color, material, performance and temporal properties.

## 3. Weighted Nine-Dimension Analysis

The nine dimensions are a coverage vector. They are not nine equally long
headings and they are not the final prompt schema.

| Dimension | What to record | Typical measurable anchors |
|---|---|---|
| composition | visual hierarchy and area distribution | dominant region %, negative space, symmetry, crop |
| subject geometry and identity | count, proportion and distinguishing anchors | subject count, nearest height ratio, face/wardrobe anchors |
| spatial topology | enclosure, layers, depth and occlusion | foreground/midground/background, adjacency, overlap |
| camera | visible viewpoint and framing | height, angle, lens feel, distance, perspective strength |
| lighting | source distribution and contrast | key direction, spread, contrast, falloff, rim |
| color | dominant and accent relationships | palette proportions, saturation, warm/cool balance |
| material and texture | surface and air behavior | roughness, translucency, wetness, grain, diffusion |
| atmosphere and visual treatment | mood produced by observable image behavior | haze density, edge softness, focus distribution |
| action, rhythm and time | visible pose or real temporal path | still pose, motion phase, speed curve, cuts; otherwise `NOT_OBSERVABLE` |

Assign a priority weight to each dimension:

- `P0`: dominant anchor; failure changes the image type;
- `P1`: important support; failure weakens recognition;
- `P2`: optional finish; may be adjusted without changing the skeleton.

Three to five `P0` anchors are usually enough. Too many hard anchors create
conflicting instructions.

## 4. Dominant Skeleton

Create a frozen `DOMINANT_SKELETON` before writing descriptive prose:

```text
visual_hierarchy:
  first: <what is seen first and its approximate area>
  second: <supporting subject and area>
  frame: <what only contains or supports the scene>
subjects:
  count: <range>
  nearest_scale: <height ratio or crop>
  distribution: <screen zones and depth levels>
topology:
  enclosure: <open/closed/partial>
  layers: <foreground/midground/background>
  occlusion: <which elements pass before or behind others>
camera:
  viewpoint: <height, angle, lens feel, crop>
light:
  distribution: <single, multiple, diffuse, local>
```

If a candidate changes the first/second hierarchy, subject scale, enclosure,
topology or camera viewpoint, treat it as a skeleton failure even if the result
is attractive.

Style and mood terms cannot repair a wrong skeleton.

## 5. Multi-Source Responsibility

When multiple references are present, create an explicit responsibility map:

```text
source_1 -> composition + subject scale
source_2 -> identity anchors only
source_3 -> palette + diffusion
```

Rules:

- one dimension has one authority source;
- an authority source may own several compatible dimensions;
- conflicting evidence is resolved before prompt compilation;
- source identity, incidental people, logos and named style remain
  non-transferable unless separately authorized;
- a source that only owns palette must not silently overwrite composition.

## 6. Prompt Compiler

### Recommended order

1. output use and aspect ratio;
2. `P0` visual hierarchy and dominant area relationships;
3. subject count, scale, identity and placement;
4. enclosure, layers and occlusion;
5. camera and crop;
6. distributed lighting and palette;
7. materials, atmosphere and controlled treatment;
8. high-risk exclusions;
9. compact acceptance checklist.

### Compression rules

- state each structural fact once;
- use numeric ratios only when they describe a visible relation, not fake
  platform precision;
- keep negative constraints to the small set of likely type errors;
- avoid repeating scene nouns until they dominate the intended subject;
- do not add new narrative unless the user requested story invention;
- use concrete relationships instead of “epic”, “cinematic” or “beautiful”
  alone.

### Analysis-only text generation

In `ANALYSIS_ONLY_TEXT_GENERATION`, the final prompt:

- contains every required subject, spatial and visual fact needed by a generator
  that cannot see the source;
- contains no `参考图`, `上传图片`, `按原图`, `@图片N` or file citation;
- never claims pixel-exact identity or guaranteed first-pass matching;
- includes acceptance anchors when the task is strict.

## 7. Character And Identity Route

Character reconstruction is an asset problem before it is a shot problem.

Create:

- `CHAR_<ID>_BASE`: stable face, body proportion, hair structure and immutable
  identifying geometry;
- `LOOK_<NN>`: costume, makeup, hair state and approved styling;
- optional state variants: wetness, damage, age, emotion or action-specific
  state without replacing base identity.

For a four-view or identity board:

- use the same base identity in front, left, right and back views;
- keep scale, neutral lighting and background stable;
- do not infer invisible back details from a single frontal image as fact;
- mark uncertain details as an approved design hypothesis;
- do not bind a new shot until the base asset passes identity review.

Real-person or recognizable-source identity requires explicit authorization.
Without it, transfer only non-identifying visual relationships.

## 8. Candidate Review

Review in this order:

1. source route correctness;
2. dominant skeleton;
3. subject count, identity and scale;
4. topology and occlusion;
5. camera and crop;
6. lighting and palette;
7. material and atmosphere;
8. optional aesthetic finish.

Verdicts:

- `KEEP`: all `P0` anchors and required `P1` anchors pass;
- `IMAGE_EDIT`: a bounded local correction can preserve the base;
- `REROLL`: the prompt contract is sound and the failure is stochastic;
- `REWRITE`: prompt emphasis, conflict or omission caused the failure;
- `REBUILD`: the route or `P0` skeleton is wrong.

For `DIAGNOSTIC_DELTA`, report:

```text
verdict:
frozen_passes:
failed_anchors:
change_this_round: <one to three variables>
do_not_change:
acceptance_after_change:
```

Never append a repair paragraph to a prompt whose `P0` skeleton has failed.
Recompile from the frozen contract. Limit the loop to five rounds before human
decision or route change.

## 9. Output Templates

### PROMPT_ONLY

```text
<one complete self-contained prompt>
```

Optional, only if useful:

```text
验收锚点：<three to five visible pass conditions>
```

### ANALYSIS_PLUS_PROMPT

```text
路线：
可见事实：
NOT_OBSERVABLE：
主骨架：
迁移/替换/禁止：
完整提示词：
```

### ASSET_CARD

```text
asset_owner:
asset_id:
base_identity:
look_or_state:
source_route:
frozen_anchors:
editable_dimensions:
acceptance:
```

## 10. Optional External Methods

External methods may support the loop, but do not become truth automatically:

- image caption or tag ranking can propose searchable nouns and attributes;
- perceptual metrics can compare candidates, but one scalar cannot approve
  composition, identity, topology or rights;
- composition evaluation should separate attribute binding, spatial relations
  and non-spatial relations;
- edge, depth, pose or segmentation conditioning may improve structure when the
  selected downstream provider actually supports those controls;
- iterative candidate selection should preserve a clean base contract and make
  small, evidence-led changes.

Do not install external model weights or code as part of this skill. Register
the method and license separately before any future integration.
