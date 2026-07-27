---
name: audio-render
description: Use when dialogue, voice reference, music cues, sound assets, audio manifests, or optional generated audio files need to be planned or tracked.
---

# audio-render

Use this skill when dialogue, voice reference, music cues, or audio assets need to be generated, organized, or prepared for later video generation and editing.

## Purpose

Turn sound-design plans into an audio manifest and optional generated files.

This skill does not rewrite the story. It produces or tracks audio assets according to the sound plan.

## Audio Types

- spoken dialogue reference
- voice-over
- off-screen line
- crowd or broadcast line
- short sound motif
- music cue
- full background music

## Outputs

- `03_audio/dialogue.md`
- `03_audio/voice_direction.md`
- `03_audio/music_plan.md`
- `03_audio/audio_cue_sheet.json`
- `03_audio/audio_manifest.json`
- `03_audio/voice_bible.json` for every reusable character or narrator voice
- generated audio files when a real audio tool is used

## Rules

- Do not force lip sync for hidden, back-facing, far-away, off-screen, masked, or cutaway dialogue.
- For visible speaking, request natural mouth movement and rhythm first; exact lip sync is optional when the platform cannot guarantee it.
- Separate diegetic sound, non-diegetic music, voice-over, and real dialogue.
- Music can be generated for editing without being fed into the video model.
- A video prompt should only reference audio that is actually available or intentionally planned as a reference.
- A cue is renderable only after it has a real local path, exact source and
  timeline ranges, accepted review state, and cleared rights or an explicit
  structural-simulation label. Planned or blocked cues remain in the cue sheet
  and must not be copied into `auto_edit_job.audio_tracks`.
- Preserve editable delivery buses when requested: `final_mix`,
  `dialogue_voice`, `bgm_only`, and `sfx_only`. A successful local export proves
  file validity, not creative approval or music licensing.

## Manifest State

Track:

- audio id
- type
- prompt or script
- intended use
- duration
- tool
- output path
- status
- review notes
- cue id and track id
- source and timeline I/O
- gain, fades and dialogue-ducking intent
- source/license status

## Voice Identity Chain

`voice_bible.json` is the sole source of truth for voice identity. Each spoken
`dialogue` or `voiceover` item in `audio_manifest.json` must cite its
`voice_id`; the matching approved `SHOT_IR` sound entry repeats that `voice_id`
or binds it through `sound.voice_bindings`. Keep internal IDs out of the final
Seedance wording: compile their approved voice profile into natural language
delivery direction instead. Existing `voice_lock` fields are migration-only
compatibility shims and must be upgraded before formal approval.

If no audio tool is connected, create the plan and mark files as `planned`, not generated.

Use these local references when needed:

- `templates/audio-manifest-template.md`
- `examples/orbital-tow-audio-manifest.md`
