---
name: prop-design
description: Use when creating prop, product, evidence, weapon, liquid, glass, document, vehicle, magical item, or material behavior assets for the AI video workflow.
---

# prop-design

Use this skill when the project needs prop assets, product assets, evidence objects, weapons, documents, vehicles, tools, magical items, food, liquids, glass, fabric, or breakable objects.

## Purpose

Create reusable prop prompts and physical behavior rules so props do not float, change shape, vanish, or break unrealistically.

## Prop Types

- hero prop
- product
- evidence prop
- action prop
- state-variant prop
- breakable prop
- liquid or gel
- weapon
- document or seal
- vehicle or machine
- magical or skill-related object

## Required Prop Anchors

Capture:

- shape
- size and scale
- material
- surface finish
- weight
- grip or contact point
- how it sits on a surface
- how it is carried
- how it moves
- how it breaks, spills, bends, burns, folds, shines, or stains
- whether readable text is allowed

## Key Prop Structure Assets

Every hero prop, weapon, product, evidence object, or repeatedly used action prop must first have a clean structure asset:

- use a pure-white or very light-gray studio background, uniform light, and one object only; no person, hand, scene, dramatic smoke, or decorative environment
- lock silhouette, proportions, material, color, front/back construction, functional parts, grip/contact point, and identifying detail placement
- choose the views by the object: front, side, back, 45-degree view, and close-ups of the parts that distinguish it; weapons must show an uncropped full side profile, an edge/front view, grip and guard/mechanism detail
- create each meaningful physical state as a separate asset, rather than asking one image to combine states. For example: `BASE`, `OPEN`, `PUMPED`, `LIQUID`, `FOAM`, `WET`, `DRAWN`, `DAMAGED`, or `BROKEN`
- a reference role for such an asset is limited to form, proportion, material, identifying detail placement, and the named physical state. It does not import its studio background, studio light, composition, or viewing angle into the final video

## Material Behavior

For glass:

- state the impact point
- describe crack origin, radial cracks, falling shards, remaining frame, reflection breakup, and sound
- avoid "the whole mirror becomes a random texture"

For liquid:

- state viscosity, flow direction, contact surface, pooling, dripping, splashing, and residue
- avoid liquid floating, reversing, or becoming smoke unless it is magical

For product bottles:

- lock silhouette, cap/pump, color, transparency, internal liquid, and hand scale
- if no readable text is allowed, say label may be abstract color blocks only
- if the user provides a real product image and wants brand recognition, allow the product reference while still controlling unwanted random text
- register standard appearance and relevant operating states separately, such as `PRODUCT_<ID>_BASE`, `PRODUCT_<ID>_OPEN`, `PRODUCT_<ID>_PUMPED`, `PRODUCT_<ID>_LIQUID`, `PRODUCT_<ID>_FOAM`, and `PRODUCT_<ID>_WET`

## Outputs

Write prompts or cards into:

- `01_assets/props/`
- `01_assets/reference-index.md`
- `01_assets/asset_library_manifest.json`

## Rules

- Do not invent extra tools, extra props, towels, weapons, labels, symbols, or magical accessories unless needed.
- If a prop is taken away, opened, emptied, broken, lit, stained, or otherwise changed by the story, register the state variant and stop showing the old state in later combination frames unless the story explicitly restores it.
- In a Seedance prompt, state the authority precisely: “@图片N只参考道具的轮廓、比例、材质、结构与指定状态；不参考白底、摄影棚光线、构图和拍摄角度。”
- For product ads, classify exposure level: background memory point, visible, selected, used, result verified, packshot.
- In video prompts, only ask for the exposure level needed by that shot.

Use these local references when needed:

- `references/image-prompt-principles.md`
- `references/cinematic-language-table.md`
- `templates/prop-prompt-template.md`
- `examples/prop-gold.md`

## Handoff

Register each prop as `@prop-001`, `@prop-002`, etc. Add behavior notes for props that break, spill, glow, transform, or are handed between characters.
