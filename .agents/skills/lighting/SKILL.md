---
name: lighting
description: Use when a shot or asset needs light direction, color, contrast, atmosphere, white diffusion, black diffusion, oil shine, stage light, day/night continuity, or style lighting translation.
---

# lighting

Use this skill when a shot needs light direction, color, contrast, atmosphere, bloom, soft filter, black mist, white diffusion, oil shine, stage lighting, day/night continuity, or mood transformation.

## Purpose

Make light serve story, continuity, and model controllability.

## Required Light Anchors

Capture:

- main light source
- direction
- color temperature
- intensity
- shadow quality
- contrast level
- atmosphere or air state
- reflective surfaces
- continuity from previous shot
- visual exception or highlight

## Style Shorthands

The system can understand project shorthands such as:

- `白柔`: soft white diffusion, gentle highlight bloom, creamy haze, clear face
- `奶油白柔`: warmer, more romantic white diffusion through fabric or window light
- `黑柔`: lowered contrast, softened highlights, darker cinematic halation
- `白油 / 油润高光`: controlled glossy skin/hair/product shine without dirty grease unless specified
- `脏油感`: sticky, clumped, unclean shine for negative character or product problem scenes

When the user uses a shorthand, translate it into actual light behavior.

## Rules

- If a reference image lacks the desired style, prompt the style as a separate lighting/styleframe requirement.
- Do not expect a video prompt alone to override a hard, sharp, non-diffused source image every time.
- For white diffusion, keep face structure and skin texture clear.
- For black diffusion, do not crush eyes, mouth, or action readability.
- Maintain light direction across adjacent shots unless a story event changes it.
- Treat render-engine or software names such as Unreal, V-Ray, Arnold, or Redshift only as internal reference shorthand. Translate them into visible light direction, source size, contrast, material roughness/specularity, transmission, atmosphere, reflection, shadow, and color behavior; never claim that an engine was actually invoked.

## Output

Provide a concise lighting sentence or style block for use in asset, keyframe, or video prompts.
