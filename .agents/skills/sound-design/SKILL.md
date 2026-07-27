---
name: sound-design
description: Use when a scene needs dialogue handling, ambient sound, action sound, music, voice-over, sound transition, silence, or sound as narrative information.
---

# sound-design

Use this skill when a scene needs dialogue handling, ambient sound, action sound, music, voice-over, sound transition, silence, or sound as narrative information.

## Purpose

Make sound part of storytelling, not decoration.

## Sound Layers

- ambient bed
- action sound
- prop sound
- body sound
- real dialogue
- off-screen dialogue
- voice-over
- music cue
- silence or drop-out
- transition sound

## Quick Voice Lock

For a simple single-character voice note, use this compact formula before expanding anything:

`age / identity + vocal texture + speaking pace + emotional undertone + breath state + speech habit + pause, stress, and ending behavior`

Example: `25-30 岁年轻女性，清冷偏低声线，语速偏慢，情绪底色克制冷静，气息稳定，咬字干净，关键字加重，尾音短促收住，不拖腔。`

Use the quick lock for character cards, asset cards, and simple shots. Switch to the full sound-layer design when dialogue is complex, multiple speakers need contrast, or sound itself carries narrative information.

## Narrative Sound

At least one sound can carry story when useful:

- footsteps before a character appears
- tray sound before servants enter
- distant alarm before danger enters frame
- glass crack before the mirror fully breaks
- crowd silence before power shift
- music stopping before threat lands

## Dialogue Rules

- Preserve user dialogue by default.
- One time segment should usually have one speaking source.
- Visible mouth: natural speaking movement and rhythm.
- Back-facing, hidden, far, masked, off-screen: do not force visible lip sync.
- Voice-over, inner thought, memory, broadcast, and narration do not drive character mouth movement.

## Outputs

- sound notes in `shot_brief.md`
- `02_shots/shot_xxx/shot_ir.json` → `sound.summary`、`sound.layers`、`sound.audio_tail`
- `voice_direction.md`
- `03_audio/dialogue.md`
- `03_audio/music_plan.md`
- `03_audio/audio_cue_sheet.json` for director intent, exact source/timeline
  ranges, mix priority, sync anchors, fades, dialogue ducking and rights state
- `03_audio/audio_manifest.json` when audio assets are planned
- `03_audio/voice_bible.json` as the project-level voice identity source

## Rules

- Do not add crowd cheers, extra narration, or extra lines unless requested.
- Use silence intentionally.
- Decide whether music is needed before choosing a genre, track or generator.
  Record music's narrative function, entry, exit, energy change and dropout;
  do not use a generic hype track to hide weak story or action.
- Bind every post-production cue to an exact timeline range and a visible or
  audible sync anchor. Sparse contact sounds stay sparse; they are not spread
  continuously across a shot.
- Preserve sound tails for continuity.
- When a shot has an approved `SHOT_IR`, write dialogue plan and typed sound
  layers there as the shot-level source; copy the resulting manifest entries
  into `03_audio/audio_manifest.json` rather than creating a competing voice
  description in the final prompt.
- For dialogue and voice-over, register the reusable voice once in
  `voice_bible.json`; the manifest and `SHOT_IR` must cite the same `voice_id`.
  `voice_id` is internal metadata only. The final prompt receives the approved
  natural-language timbre, pace, breath, articulation and ending behaviour.

Use these vendored references when audio planning needs stronger post or delivery language:

- `../../../vendor/emily2040-seedance-2.0/references/audio-guide.md`
- `../../../vendor/emily2040-seedance-2.0/references/audio-post-delivery.md`
