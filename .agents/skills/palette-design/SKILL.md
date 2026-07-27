---
name: palette-design
description: Use when a project needs palette assets, color logic, material-to-color mapping, lighting-linked palette rules, or a reusable visual baseline for characters, scenes, props, or the whole piece.
---

# palette-design

Use this skill when the user needs a dedicated palette asset, wants to lock the project's color system, or when characters, scenes, props, and mood frames are drifting because the color logic was never made explicit.

## Purpose

Create reusable palette assets that stabilize color decisions across character, scene, prop, storyboard, and final prompt stages.

## Asset Types

- full-project palette
- character palette
- scene palette
- prop / product palette
- emotional palette
- light-state palette

## What A Palette Must Lock

Capture:

- primary colors
- secondary colors
- accent colors
- neutrals
- forbidden colors
- material mapping
- lighting mapping
- warm/cool logic
- when the palette changes and why

## Rules

- A palette is not just a list of color names or hex values. It must explain where each color lives and what it controls.
- Every palette entry must contain three explicit layers:
  1. color itself: swatch, hex value, and color name
  2. visual properties: warm/cool tendency, saturation, brightness, material response, and lighting behavior
  3. usage context: the exact character, costume, scene area, prop, light zone, or shot state where the color is used
- A moodboard, material collage, or row of unlabeled swatches is supporting reference only. It is not a complete palette asset.
- The final palette board must visibly show all three layers for every entry. If an image model cannot render the labels reliably, generate material references separately and use structured data to lay out the final board deterministically.
- Garbled, missing, or ambiguous labels cannot pass palette review.
- If the project already has a full-project visual baseline, the palette should serve that baseline, not compete with it.
- When a character, scene, or prop palette exists, note whether it inherits from the project palette or deliberately deviates.
- Do not introduce a separate palette asset if a one-off color note inside a local asset card is enough.
- Treat labels such as minimalism, constructivism, Art Deco, cyberpunk,
  dreamcore or neo-futurism as retrieval keys, not final prompt instructions.
  Translate a selected style into visible composition, spatial grammar, color,
  material, typography/graphic behavior, motion and sound attributes. Mix
  styles only when one is primary and the secondary style has a declared
  production function; a long list of style names is not a visual system.

## Outputs

Write prompts or cards into:

- `01_assets/palettes/`
- `01_assets/palette-prompts.md`
- `01_assets/reference-index.md`
- `01_assets/asset_library_manifest.json`

## Handoff

Register each palette as `@palette-001`, `@palette-002`, etc.
When a palette also represents a wider visual system, optionally pair it with `@style-001`.
