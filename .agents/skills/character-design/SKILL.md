---
name: character-design
description: Use when creating character assets, white-background four-view boards, face assets, costume boards, action boards, or identity anchors for image and video consistency.
---

# character-design

Use this skill when the user asks for character assets, role sheets, faces, costumes, multi-view boards, or when a video prompt needs characters that do not yet have stable visual references.

## Purpose

Create reusable character asset prompts that keep identity stable across images and video.

Character assets are not final cinematic frames. They are clean production references for consistency.

## Asset Types

- white-background identity portrait board
- key-look four-view board
- action or posture board
- relationship pair asset when two characters must share height, gaze, or physical tension
- state-variant asset for dirt, wetness, wounds, blood, makeup change, exhaustion, or post-event changes

## Identity Portrait Board

The base identity asset is a clean portrait board that locks the face, not a costume or full-body board:

- fixed `9:16` vertical layout: upper roughly 55% is one largest centered frontal head-and-shoulders portrait; lower roughly 45% is two equal-width panels, three-quarter on the left and strict side profile on the right
- use only clean narrow white dividers between the three panels; no labels, text, logo or watermark
- pure-white or very light-gray studio background with even neutral light
- one large frontal head-and-shoulders portrait as the primary identity anchor
- one three-quarter head-and-shoulders portrait and one strict side profile as angle support
- all portraits show the same neutral expression, face, age, hairline, ears, jaw, neck transition, hairstyle, and minimal natural makeup
- use a plain neutral-gray crew-neck top with no distinctive garment structure or accessories
- do not include full-body views, story costume, weather, wounds, props, dramatic light, or performance states
- the frontal portrait must remain the largest and clearest view; the support angles must not replace it
- this is the default hard layout for every `CHAR_<ID>_BASE`; do not use a horizontal three-panel sheet, and do not substitute the later `LOOK##` four-view board

## Key Look Board

Every key costume / makeup look uses one independent 9:16 four-view board:

- clean pure-white or very light-gray studio background; even studio light and clear contact shadow
- fixed 2x2 `9:16` grid: upper left is a close frontal head-and-shoulders view and upper right is an equally close strict side head-and-shoulders view; the face occupies roughly two thirds of each upper panel, with only a small shoulder line visible, never a distant half-body view
- lower left is front full-body beginning below the chin or neck, showing body proportion, front garment pattern, shoes and accessories; never repeat a complete frontal face in the lower row
- lower right is rear full-body, uncut from back of head to shoes; it must show only the back of the head, back hair, neck, back garment pattern, hem and shoes. Leave a small background margin above the hair and below the soles so the head silhouette and shoes are never edge-cropped. Never show a frontal or side face
- all four panels must depict the same character with the same face, hairstyle, makeup, costume, accessories, and body proportion
- no text, no watermark, no logo
- real skin texture, real hair strands, natural clothing folds, soft contact shadows
- face must be frontal in the close-up, not side view or three-quarter view unless specifically requested
- this layout is the default anti-duplicate pattern: the top row locks the face and profile, while the lower row locks clothing and body without creating another competing face

## Face Asset

A face asset must lock:

- face shape
- eyes and eyelids
- nose bridge
- mouth and lip texture
- jaw and neck transition
- hairline and small flyaway hair
- makeup state
- gaze temperament

Do not over-polish into plastic skin, glass skin, perfectly symmetric artificial face, or zero pores.

## Outputs

Write prompts or cards into:

- `01_assets/characters/`
- `01_assets/reference-index.md`
- `01_assets/asset_library_manifest.json`

If generating only text, create:

- `character_asset_card.md`
- `character_standard_board_prompt.txt`
- `character_face_prompt.txt`
- optional `character_action_prompt.txt`

## Rules

- Keep base assets clean and reusable. Put mood, dramatic light, action, blood, rain, smoke, and heavy atmosphere into separate styleframes or keyframes.
- Register the identity portrait board as `CHAR_<ID>_BASE`; register each key costume / makeup four-view board as a separate `CHAR_<ID>_LOOK##`. A look inherits the face from BASE and adds body proportion, costume, shoes, and accessories; it never replaces BASE.
- For a one-scene project with one costume, generate BASE once, then derive LOOK and all state variants from that chain. Do not generate a second full-body base board that duplicates LOOK.
- Treat an untested four-view board as `DESIGN_MASTER`. A specific board may be marked `FIELD_VERIFIED_FOUR_VIEW` only after the user or project has repeatedly tested that exact 2x2 layout and found no duplicate-person failure. The mark does not transfer to a changed layout, model route, subject count, or multi-character board.
- When a `FIELD_VERIFIED_FOUR_VIEW` is cited in a video prompt, define it as one character design and extract only identity, facial features, hair, costume color and body proportion. Explicitly say not to generate a four-view sheet, collage, duplicate person or twin.
- State variants must change only what the story actually changed. A wet, injured, dusty, or bloodied version is still the same person; face shape, identity anchors, and core wardrobe logic must stay locked.
- Do not invent high-recognition accessories if the user has not provided them.
- Keep 2-4 identity anchors for video prompts. Put fine skin and hair detail in image asset prompts, not every video prompt.
- For many characters, make a hierarchy: lead characters first, recurring characters second, background types last.

Use these local references when needed:

- `references/image-prompt-principles.md`
- `references/cinematic-language-table.md`
- `templates/character-prompt-template.md`
- `examples/character-gold.md`

## Handoff

Downstream skills need asset IDs, not vague names. Register each role as `@char-001`, `@char-002`, etc. in `reference-index.md`.
