# Delivery Checklist

## Project Package

- [ ] `00_script/script.md` exists and matches the current story version
- [ ] `00_script/beat_breakdown.md` exists
- [ ] `01_assets/reference-index.md` is updated
- [ ] character assets or prompts are registered
- [ ] character state variants are registered when story events change injury, dirt, wetness, makeup, exhaustion, or costume state
- [ ] scene assets or prompts are registered
- [ ] each reusable scene has both a standalone master scene image and a nine-grid scene board
- [ ] scene state variants are registered when doors, props, damage, stains, weather, or room layout change
- [ ] prop assets or prompts are registered
- [ ] prop state variants are registered when props are opened, removed, broken, spilled, emptied, stained, or handed off
- [ ] palette/style assets are registered when needed
- [ ] composition keyframes are registered when first/last frames depend on blocking, mirror logic, removed objects, or standing positions
- [ ] `02_shots/` contains all planned shot folders
- [ ] each shot has `shot_brief.md`
- [ ] each shot has `first_frame_prompt.txt`
- [ ] each shot has `last_frame_prompt.txt`
- [ ] each shot has `video_prompt_seedance.txt`
- [ ] each shot has `voice_direction.md`
- [ ] each shot has `continuity_state.json`
- [ ] `04_exports/full_prompt_pack.md` is updated
- [ ] `04_exports/shot_list.csv` is updated

## Manifests

- [ ] `05_runtime/project_manifest.json`
- [ ] `01_assets/render_manifest.json`
- [ ] `03_audio/audio_manifest.json`
- [ ] `03_audio/voice_bible.json` is present when dialogue or voice-over is used; every active `voice_id` has human approval
- [ ] any used ability is registered, human-approved, unlocked for its episode, and inside the scene ability budget
- [ ] `04_videos/video_manifest.json`
- [ ] `05_runtime/review_verdict.json`

## Review

- [ ] user premise preserved
- [ ] user dialogue preserved unless rewrite requested
- [ ] assets are real or clearly marked as prompt-only
- [ ] declared state-variant dependencies are backed by real registered files
- [ ] declared composition dependencies are backed by real registered files
- [ ] continuity handoff is clear
- [ ] no fake generated media claims
- [ ] Seedance 2.0 format is intact
- [ ] no unwanted subtitles, UI, watermark, or random text
