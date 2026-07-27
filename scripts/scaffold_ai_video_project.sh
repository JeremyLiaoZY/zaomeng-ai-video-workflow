#!/usr/bin/env bash

set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scaffold_ai_video_project.sh OUTPUT_DIR GENERATION_UNIT_COUNT

Example:
  ./scripts/scaffold_ai_video_project.sh ./demo_projects/birthday_story 6
EOF
}

if [[ $# -ne 2 ]]; then
  usage
  exit 1
fi

output_dir="$1"
generation_unit_count="$2"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$script_dir/.." && pwd)"
continuity_template="$repo_root/templates/shot_package/continuity_state.template.json"
shot_ir_template="$repo_root/templates/shot_package/shot_ir.template.json"
reference_index_template="$repo_root/templates/asset_library/reference_index.template.md"
render_manifest_template="$repo_root/templates/runtime/render_manifest.template.json"
audio_manifest_template="$repo_root/templates/runtime/audio_manifest.template.json"
audio_cue_sheet_template="$repo_root/templates/runtime/audio_cue_sheet.template.json"
voice_bible_template="$repo_root/templates/runtime/voice_bible.template.json"
ability_registry_template="$repo_root/templates/runtime/ability_registry.template.json"
episode_loadout_template="$repo_root/templates/runtime/episode_loadout.template.json"
scene_ability_budget_template="$repo_root/templates/runtime/scene_ability_budget.template.json"
reference_analysis_registry_template="$repo_root/templates/runtime/reference_analysis_registry.template.json"
compliance_profile_template="$repo_root/templates/runtime/compliance_profile.template.json"
video_manifest_template="$repo_root/templates/runtime/video_manifest.template.json"
project_manifest_template="$repo_root/templates/runtime/project_manifest.template.json"
review_verdict_template="$repo_root/templates/runtime/review_verdict.template.json"
delivery_checklist_template="$repo_root/templates/runtime/delivery_checklist.template.md"
review_request_template="$repo_root/templates/runtime/review_request.template.md"
human_review_template="$repo_root/templates/runtime/human_review_record.template.md"
project_configuration_draft_template="$repo_root/templates/story_engine/project_configuration_draft.template.md"
series_bible_template="$repo_root/templates/story_engine/series_bible.template.md"
master_series_outline_template="$repo_root/templates/story_engine/master_series_outline.template.md"
episode_map_template="$repo_root/templates/story_engine/episode_map.template.md"
episode_outline_template="$repo_root/templates/story_engine/episode_outline.template.md"
story_hierarchy_template="$repo_root/templates/story_engine/story_hierarchy.template.json"
style_look_sound_bible_template="$repo_root/templates/project_bible/style_look_sound_bible.template.json"
script_breakdown_template="$repo_root/templates/story_engine/script_breakdown.template.md"
sequence_project_state_template="$repo_root/templates/runtime/sequence_project_state.template.json"
clip_contract_template="$repo_root/templates/runtime/clip_contract.template.json"
prompt_spec_template="$repo_root/templates/runtime/prompt_spec.template.json"
take_review_template="$repo_root/templates/runtime/take_review.template.json"
generation_run_template="$repo_root/templates/runtime/generation_run.template.json"
auto_edit_job_template="$repo_root/templates/runtime/auto_edit_job.template.json"
edit_plan_template="$repo_root/templates/runtime/edit_plan.template.json"

if ! [[ "$generation_unit_count" =~ ^[1-9][0-9]*$ ]]; then
  echo "GENERATION_UNIT_COUNT must be a positive integer." >&2
  exit 1
fi

if [[ -e "$output_dir" ]]; then
  echo "Output path already exists: $output_dir" >&2
  exit 1
fi

if [[ ! -f "$continuity_template" ]]; then
  echo "Missing continuity template: $continuity_template" >&2
  exit 1
fi

if [[ ! -f "$shot_ir_template" ]]; then
  echo "Missing shot IR template: $shot_ir_template" >&2
  exit 1
fi

for required_template in \
  "$reference_index_template" \
  "$render_manifest_template" \
  "$audio_manifest_template" \
  "$audio_cue_sheet_template" \
  "$voice_bible_template" \
  "$ability_registry_template" \
  "$episode_loadout_template" \
  "$scene_ability_budget_template" \
  "$reference_analysis_registry_template" \
  "$compliance_profile_template" \
  "$video_manifest_template" \
  "$project_manifest_template" \
  "$review_request_template" \
  "$human_review_template" \
  "$project_configuration_draft_template" \
  "$series_bible_template" \
  "$master_series_outline_template" \
  "$episode_map_template" \
  "$episode_outline_template" \
  "$story_hierarchy_template" \
  "$style_look_sound_bible_template" \
  "$script_breakdown_template" \
  "$sequence_project_state_template" \
  "$clip_contract_template" \
  "$prompt_spec_template" \
  "$take_review_template" \
  "$generation_run_template" \
  "$auto_edit_job_template" \
  "$edit_plan_template" \
  "$review_verdict_template" \
  "$delivery_checklist_template"; do
  if [[ ! -f "$required_template" ]]; then
    echo "Missing required template: $required_template" >&2
    exit 1
  fi
done

project_name="$(basename "$output_dir")"

mkdir -p "$output_dir"
mkdir -p "$output_dir/00_script"
mkdir -p "$output_dir/01_assets/characters"
mkdir -p "$output_dir/01_assets/characters/states"
mkdir -p "$output_dir/01_assets/locations"
mkdir -p "$output_dir/01_assets/locations/states"
mkdir -p "$output_dir/01_assets/props"
mkdir -p "$output_dir/01_assets/props/states"
mkdir -p "$output_dir/01_assets/palettes"
mkdir -p "$output_dir/01_assets/compositions"
mkdir -p "$output_dir/01_assets/skills"
mkdir -p "$output_dir/01_assets/references"
mkdir -p "$output_dir/01_assets/styleframes"
mkdir -p "$output_dir/02_shots"
mkdir -p "$output_dir/03_audio"
mkdir -p "$output_dir/04_videos"
mkdir -p "$output_dir/04_exports"
mkdir -p "$output_dir/05_runtime"
mkdir -p "$output_dir/06_delivery"

cat >"$output_dir/README.md" <<EOF
# $project_name

This folder is a scaffold for an AI video project package.

Recommended flow:

1. Put the source script in \`00_script/script.md\`.
2. Add character, location, prop, palette, reference, and styleframe assets under \`01_assets/\`.
3. Fill each shot package in \`02_shots/\`.
4. Register global assets and packets in \`01_assets/reference-index.md\`.
5. Record dialogue, voice notes, and music plans in \`03_audio/\`.
6. Export shot lists and merged prompt packs in \`04_exports/\`.
7. Store optional rendered videos in \`04_videos/\`.
8. Track agent handoff state in \`05_runtime/\`.
EOF

cat >"$output_dir/00_script/script.md" <<'EOF'
# Script

Title:

Logline:

Full script:
EOF

cat >"$output_dir/00_script/beat_breakdown.md" <<'EOF'
# Beat Breakdown

## Segment

- Start:
- End:
- Narrative goal:
- Emotional turn:
- Suggested shot count:
EOF

cp "$project_configuration_draft_template" "$output_dir/00_script/project_configuration_draft.md"
cp "$series_bible_template" "$output_dir/00_script/series_bible.md"
cp "$master_series_outline_template" "$output_dir/00_script/master_series_outline.md"
cp "$episode_map_template" "$output_dir/00_script/episode_map.md"
cp "$episode_outline_template" "$output_dir/00_script/episode_outline.md"
cp "$style_look_sound_bible_template" "$output_dir/00_script/style_look_sound_bible.json"
cp "$script_breakdown_template" "$output_dir/00_script/script_breakdown.md"

cat >"$output_dir/00_script/story_packet.md" <<'EOF'
# Story Packet

## Core premise

- premise:
- protagonist:
- pressure:
- irreversible turn:
- end hook:

## Locked rules

- preserve dialogue:
- forbidden drift:
- world rules:
- episode goal:
EOF

cat >"$output_dir/00_script/scene_cards.md" <<'EOF'
# Scene Cards

## Scene 001

- objective:
- obstacle:
- turn:
- new_information:
- emotional_shift:
- hook:
EOF

cat >"$output_dir/03_audio/dialogue.md" <<'EOF'
# Dialogue

## Shot lines

- shot_001:
- shot_002:
EOF

cat >"$output_dir/03_audio/voice_direction.md" <<'EOF'
# Voice Direction

## Overall notes

- Tone:
- Pace:
- Accent:
- Music strategy:
EOF

cat >"$output_dir/03_audio/music_plan.md" <<'EOF'
# Music Plan

## Segment cues

- cue_001:
  - function:
  - emotion:
  - duration:
  - generator:
EOF

cat >"$output_dir/04_exports/shot_list.csv" <<'EOF'
shot_id,duration_seconds,scene_id,narrative_function,emotion_function,seedance_prompt_file,kling_prompt_file
EOF

cat >"$output_dir/04_exports/full_prompt_pack.md" <<'EOF'
# Full Prompt Pack

Merge final per-shot prompts here when the project is ready for export.
EOF

cat >"$output_dir/01_assets/asset_packet.md" <<'EOF'
# Asset Packet

## Characters

- ids:
- state_variants:
- status:

## Scenes

- ids:
- state_variants:
- master_scene_pairs:
- status:

## Props

- ids:
- state_variants:
- status:

## Palettes / style

- ids:
- status:

## Composition Layer

- composition_ids:
- dependency_strategy:
- status:
EOF

cat >"$output_dir/01_assets/character-prompts.md" <<'EOF'
# Character Prompts

## character_001

- asset_id:
- purpose:

```text

```
EOF

cat >"$output_dir/01_assets/scene-prompts.md" <<'EOF'
# Scene Prompts

## scene_001

- asset_id:
- purpose:
- master_scene_required: yes
- nine_grid_required: yes

```text

```
EOF

cat >"$output_dir/01_assets/prop-prompts.md" <<'EOF'
# Prop Prompts

## prop_001

- asset_id:
- purpose:

```text

```
EOF

cat >"$output_dir/01_assets/palette-prompts.md" <<'EOF'
# Palette Prompts

## palette_001

- asset_id:
- purpose:

```text

```
EOF

cat >"$output_dir/01_assets/composition-prompts.md" <<'EOF'
# Composition Prompts

## comp_001

- asset_id:
- purpose: blocking / first_frame / last_frame / relationship
- based_on_characters:
- based_on_character_states:
- based_on_scene:
- based_on_scene_states:
- based_on_props:
- based_on_prop_states:

```text

```
EOF

cat >"$output_dir/01_assets/skills/skill_packet.md" <<'EOF'
# Skill Packet

## Skill assets

- skill_id:
- state:
- linked_shots:
- references:
EOF

cat >"$output_dir/01_assets/composition_keyframe_packet.md" <<'EOF'
# Composition Keyframe Packet

## Composition Layer

- composition_count:
- blocking_strategy:
- first_last_frame_dependency_strategy:
- state_variant_dependency_strategy:
EOF

cat >"$output_dir/02_shots/shot_packet.md" <<'EOF'
# Shot Packet

## Shot plan

- shot_count:
- continuity_strategy:
- scene_axis_notes:
- sound_bridge_notes:
- state_variant_dependency_strategy:
- composition_anchor_strategy:
EOF

cat >"$output_dir/02_shots/keyframe_packet.md" <<'EOF'
# Keyframe Packet

## Keyframes

- first_frame_strategy:
- last_frame_strategy:
- transition_nodes:
- asset_dependencies:
- state_variant_dependencies:
- composition_keyframe_dependencies:
- first_last_frame_state_lock:
EOF

cat >"$output_dir/04_exports/video_packet.md" <<'EOF'
# Video Packet

## Final delivery prompts

- target_platform:
- packet_scope:
- review_state:
- render_ready:
EOF

cat >"$output_dir/01_assets/asset_library_manifest.json" <<'EOF'
{
  "project_name": "",
  "source_script_path": "00_script/script.md",
  "reference_index_path": "01_assets/reference-index.md",
  "character_prompts_path": "01_assets/character-prompts.md",
  "scene_prompts_path": "01_assets/scene-prompts.md",
  "prop_prompts_path": "01_assets/prop-prompts.md",
  "palette_prompts_path": "01_assets/palette-prompts.md",
  "composition_prompts_path": "01_assets/composition-prompts.md",
  "aspect_ratios": ["9:16", "16:9"],
  "characters": [],
  "locations": [],
  "props": [],
  "color_palettes": [],
  "composition_keyframes": [],
  "skills": [],
  "styleframes": [],
  "reference_policy": {
    "base_assets_are_clean_and_reusable": true,
    "mood_frames_are_separate_references": true,
    "do_not_mix_finished_atmosphere_into_base_assets": true
  },
  "notes": ""
}
EOF

cp "$reference_index_template" "$output_dir/01_assets/reference-index.md"
cp "$render_manifest_template" "$output_dir/01_assets/render_manifest.json"
cp "$audio_manifest_template" "$output_dir/03_audio/audio_manifest.json"
cp "$audio_cue_sheet_template" "$output_dir/03_audio/audio_cue_sheet.json"
cp "$voice_bible_template" "$output_dir/03_audio/voice_bible.json"
cp "$ability_registry_template" "$output_dir/01_assets/skills/ability_registry.json"
cp "$episode_loadout_template" "$output_dir/01_assets/skills/episode_loadout.json"
cp "$scene_ability_budget_template" "$output_dir/01_assets/skills/scene_ability_budget.json"
cp "$reference_analysis_registry_template" "$output_dir/01_assets/references/reference_analysis_registry.json"
cp "$compliance_profile_template" "$output_dir/00_script/compliance_profile.json"
cp "$video_manifest_template" "$output_dir/04_videos/video_manifest.json"
cp "$review_request_template" "$output_dir/05_runtime/review_request.md"
cp "$human_review_template" "$output_dir/05_runtime/human_review.md"
cp "$review_verdict_template" "$output_dir/05_runtime/review_verdict.json"
cp "$delivery_checklist_template" "$output_dir/06_delivery/delivery_checklist.md"
cp "$sequence_project_state_template" "$output_dir/05_runtime/sequence_project_state.json"
cp "$clip_contract_template" "$output_dir/05_runtime/clip_contract.json"
cp "$prompt_spec_template" "$output_dir/05_runtime/prompt_spec.json"
cp "$take_review_template" "$output_dir/05_runtime/take_review.json"
cp "$auto_edit_job_template" "$output_dir/05_runtime/auto_edit_job.json"
cp "$edit_plan_template" "$output_dir/05_runtime/edit_plan.json"
cp "$story_hierarchy_template" "$output_dir/05_runtime/story_hierarchy.json"
touch "$output_dir/05_runtime/generation_runs.jsonl"

cat >"$output_dir/05_runtime/task.json" <<EOF
{
  "task_id": "task_001",
  "task_type": "script_to_shot_package",
  "status": "draft",
  "project_name": "$project_name",
  "source_script_path": "00_script/script.md",
  "target_project_dir": ".",
  "target_models": ["seedance_2_0", "kling"],
  "shot_count_hint": null,
  "generation_unit_count_hint": $generation_unit_count,
  "internal_shot_count_hint": null,
  "render_strategy": "auto",
  "needs_assets": true,
  "needs_voice": true,
  "inputs": {
    "reference_video_paths": [],
    "character_asset_paths": [],
    "location_asset_paths": [],
    "prop_asset_paths": [],
    "asset_library_manifest_path": "01_assets/asset_library_manifest.json",
    "style_reference_paths": []
  },
  "outputs": {
    "project_manifest_path": "05_runtime/project_manifest.json",
    "sequence_project_state_path": "05_runtime/sequence_project_state.json",
    "current_clip_contract_path": "05_runtime/clip_contract.json",
    "current_prompt_spec_path": "05_runtime/prompt_spec.json",
    "current_take_review_path": "05_runtime/take_review.json",
    "generation_runs_path": "05_runtime/generation_runs.jsonl",
    "story_hierarchy_path": "05_runtime/story_hierarchy.json",
    "audio_cue_sheet_path": "03_audio/audio_cue_sheet.json",
    "auto_edit_job_path": "05_runtime/auto_edit_job.json",
    "edit_plan_path": "05_runtime/edit_plan.json",
    "auto_edit_render_report_path": "05_runtime/auto_edit_render_report.json",
    "shot_list_path": "04_exports/shot_list.csv",
    "full_prompt_pack_path": "04_exports/full_prompt_pack.md"
  },
  "constraints": {
    "aspect_ratio": "9:16",
    "language": "zh-CN",
    "avoid_analysis_columns_unless_requested": true,
    "preserve_continuity_between_shots": true
  },
  "notes": ""
}
EOF

cat >"$output_dir/05_runtime/run_log.md" <<EOF
# Run Log

## Created

- Project: $project_name
- Generation unit count: $generation_unit_count
- Status: scaffolded
EOF

manifest_path="$output_dir/05_runtime/project_manifest.json"
cp "$project_manifest_template" "$manifest_path"
tmp_manifest="$(mktemp)"
jq \
  --arg project_name "$project_name" \
  '.project_id = $project_name
  | .project_name = $project_name
  | .series_name = $project_name
  | .status = "draft"
  | .current_stage = "scaffolded"
  | .source_script_path = "00_script/script.md"
  | .reference_index_path = "01_assets/reference-index.md"
  | .targets.models = ["seedance_2_0", "kling"]
  | .stage_outputs.project_configuration_draft = "00_script/project_configuration_draft.md"
  | .stage_outputs.style_look_sound_bible = "00_script/style_look_sound_bible.json"
  | .stage_outputs.compliance_profile = "00_script/compliance_profile.json"
  | .stage_outputs.series_bible = "00_script/series_bible.md"
  | .stage_outputs.master_series_outline = "00_script/master_series_outline.md"
  | .stage_outputs.episode_map = "00_script/episode_map.md"
  | .stage_outputs.episode_outline = "00_script/episode_outline.md"
  | .stage_outputs.literary_script = "00_script/script.md"
  | .stage_outputs.story_packet = "00_script/story_packet.md"
  | .stage_outputs.asset_packet = "01_assets/asset_packet.md"
  | .stage_outputs.skill_packet = "01_assets/skills/skill_packet.md"
  | .stage_outputs.shot_packet = "02_shots/shot_packet.md"
  | .stage_outputs.keyframe_packet = "02_shots/keyframe_packet.md"
  | .stage_outputs.video_packet = "04_exports/video_packet.md"
  | .stage_outputs.full_prompt_pack = "04_exports/full_prompt_pack.md"
  | .manifests.asset_library_manifest = "01_assets/asset_library_manifest.json"
  | .manifests.render_manifest = "01_assets/render_manifest.json"
  | .manifests.audio_manifest = "03_audio/audio_manifest.json"
  | .manifests.audio_cue_sheet = "03_audio/audio_cue_sheet.json"
  | .manifests.voice_bible = "03_audio/voice_bible.json"
  | .manifests.story_hierarchy = "05_runtime/story_hierarchy.json"
  | .manifests.ability_registry = "01_assets/skills/ability_registry.json"
  | .manifests.episode_loadout = "01_assets/skills/episode_loadout.json"
  | .manifests.scene_ability_budget = "01_assets/skills/scene_ability_budget.json"
  | .manifests.reference_analysis_registry = "01_assets/references/reference_analysis_registry.json"
  | .manifests.video_manifest = "04_videos/video_manifest.json"
  | .manifests.sequence_project_state = "05_runtime/sequence_project_state.json"
  | .manifests.current_clip_contract = "05_runtime/clip_contract.json"
  | .manifests.current_prompt_spec = "05_runtime/prompt_spec.json"
  | .manifests.current_take_review = "05_runtime/take_review.json"
  | .manifests.generation_runs = "05_runtime/generation_runs.jsonl"
  | .manifests.auto_edit_job = "05_runtime/auto_edit_job.json"
  | .manifests.edit_plan = "05_runtime/edit_plan.json"
  | .manifests.auto_edit_render_report = "05_runtime/auto_edit_render_report.json"
  | .manifests.review_request = "05_runtime/review_request.md"
  | .manifests.human_review_record = "05_runtime/human_review.md"
  | .manifests.review_verdict = "05_runtime/review_verdict.json"
  | .delivery.checklist = "06_delivery/delivery_checklist.md"
  | .delivery.status = "draft"
  | .review_gates.story_packet.ai_review = "pending"
  | .review_gates.story_packet.human_review = "pending"
  | .review_gates.asset_packet.ai_review = "pending"
  | .review_gates.asset_packet.human_review = "pending"
  | .review_gates.shot_keyframe_packet.ai_review = "pending"
  | .review_gates.shot_keyframe_packet.human_review = "pending"
  | .review_gates.video_delivery_packet.ai_review = "pending"
  | .review_gates.video_delivery_packet.human_review = "pending"
  | .review_gates.final_edit_packet.ai_review = "pending"
  | .review_gates.final_edit_packet.human_review = "pending"
  | .episodes = [{
      "episode_id":"EP01",
      "episode_number":1,
      "episode_name":"第1集",
      "outline_path":"00_script/episode_outline.md",
      "literary_script_path":"00_script/script.md",
      "source_master_outline_revision":"r1",
      "outline_status":"draft",
      "literary_script_status":"missing",
      "script_path":"00_script/script.md",
      "shots":[]
    }]' \
  "$manifest_path" >"$tmp_manifest"
mv "$tmp_manifest" "$manifest_path"

story_hierarchy_path="$output_dir/05_runtime/story_hierarchy.json"
tmp_story_hierarchy="$(mktemp)"
jq \
  --arg project_name "$project_name" \
  '.series.series_name = $project_name' \
  "$story_hierarchy_path" >"$tmp_story_hierarchy"
mv "$tmp_story_hierarchy" "$story_hierarchy_path"

audio_cue_sheet_path="$output_dir/03_audio/audio_cue_sheet.json"
tmp_audio_cue_sheet="$(mktemp)"
jq \
  --arg project_name "$project_name" \
  '.project_id = $project_name' \
  "$audio_cue_sheet_path" >"$tmp_audio_cue_sheet"
mv "$tmp_audio_cue_sheet" "$audio_cue_sheet_path"

shots_json_tmp="$(mktemp)"
printf '[\n' >"$shots_json_tmp"

for i in $(seq 1 "$generation_unit_count"); do
  shot_id="$(printf "shot_%03d" "$i")"
  shot_dir="$output_dir/02_shots/$shot_id"
  previous_state=""

  if [[ "$i" -gt 1 ]]; then
    previous_shot_id="$(printf "shot_%03d" "$((i - 1))")"
    previous_state="../$previous_shot_id/continuity_state.json"
    printf ",\n" >>"$shots_json_tmp"
  fi

  generation_unit_id="$(printf "unit_%03d" "$i")"
  printf '  {"shot_id": "%s", "generation_unit_id": "%s", "internal_shot_count": 1, "shot_dir": "02_shots/%s", "status": "draft"}' "$shot_id" "$generation_unit_id" "$shot_id" >>"$shots_json_tmp"

  mkdir -p "$shot_dir/references"

  cat >"$shot_dir/shot_brief.md" <<EOF
# $shot_id

## Basic info

- Duration:
- Duration source: ai_director
- Generation unit: $generation_unit_id
- Internal shot count: 1
- Scene:
- Time of day:

## Narrative

- Narrative function:
- Emotional function:
- POV:

## Visual design

- Shot size:
- Composition:
- Camera movement:
- Lighting:
- Sound:

## State / dependency

- Character state variants:
- Location state variants:
- Prop state variants:
- Composition keyframes:

## Continuity

- Previous shot handoff:
- First frame goal:
- Last frame goal:
- Next shot handoff:
EOF

  cat >"$shot_dir/first_frame_prompt.txt" <<'EOF'
Describe the first frame for this shot here.
EOF

  cat >"$shot_dir/last_frame_prompt.txt" <<'EOF'
Describe the last frame for this shot here.
EOF

  cat >"$shot_dir/video_prompt_seedance.txt" <<'EOF'
Write the Seedance video prompt for this shot here.
EOF

  cat >"$shot_dir/video_prompt_kling.txt" <<'EOF'
Write the Kling video prompt for this shot here.
EOF

  cat >"$shot_dir/voice_direction.md" <<EOF
# $shot_id voice direction

## Dialogue

- Spoken line:
- Speaker:
- Emotion:

## Sound design

- Ambient:
- Action sound:
- Music cue:
EOF

  cat >"$shot_dir/shot_manifest.json" <<EOF
{
  "shot_id": "$shot_id",
  "generation_unit_id": "$generation_unit_id",
  "internal_shot_count": 1,
  "duration_source": "ai_director",
  "status": "draft",
  "inputs": {
    "shot_ir": "shot_ir.json",
    "previous_continuity_state": "$previous_state",
    "character_assets": [],
    "character_state_variants": [],
    "location_assets": [],
    "location_state_variants": [],
    "prop_assets": [],
    "prop_state_variants": [],
    "reference_bindings": [],
    "style_references": [],
    "composition_keyframes": []
  },
  "outputs": {
    "shot_ir": "shot_ir.json",
    "shot_brief": "shot_brief.md",
    "first_frame_prompt": "first_frame_prompt.txt",
    "last_frame_prompt": "last_frame_prompt.txt",
    "video_prompt_seedance": "video_prompt_seedance.txt",
    "video_prompt_kling": "video_prompt_kling.txt",
    "voice_direction": "voice_direction.md",
    "continuity_state": "continuity_state.json"
  },
  "checks": {
    "has_shot_ir": false,
    "has_first_frame_prompt": false,
    "has_last_frame_prompt": false,
    "has_video_prompt": false,
    "has_voice_direction": false,
    "has_continuity_state": false,
    "continues_previous_shot": false,
    "declares_state_variant_dependencies": false,
    "declares_composition_keyframes": false
  }
}
EOF

  cp "$continuity_template" "$shot_dir/continuity_state.json"
  perl -0pi -e "s/\"shot_id\": \"[^\"]*\"/\"shot_id\": \"$shot_id\"/" "$shot_dir/continuity_state.json"
  cp "$shot_ir_template" "$shot_dir/shot_ir.json"
  perl -0pi -e "s/\"shot_id\": \"[^\"]*\"/\"shot_id\": \"$shot_id\"/" "$shot_dir/shot_ir.json"
done

printf '\n]\n' >>"$shots_json_tmp"
tmp_manifest="$(mktemp)"
jq --slurpfile shots "$shots_json_tmp" '.episodes[0].shots = $shots[0]' "$manifest_path" >"$tmp_manifest"
mv "$tmp_manifest" "$manifest_path"
rm -f "$shots_json_tmp"

echo "Created AI video project scaffold at: $output_dir"
