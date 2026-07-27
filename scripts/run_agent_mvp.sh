#!/usr/bin/env bash

set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  run_agent_mvp.sh TASK_JSON

This MVP reads an agent task JSON, creates a project scaffold, copies the
source script into the project when available, and initializes runtime state.
EOF
}

if [[ $# -ne 1 ]]; then
  usage
  exit 1
fi

if ! command -v jq >/dev/null 2>&1; then
  echo "jq is required to read agent task JSON." >&2
  exit 1
fi

task_json="$1"

if [[ ! -f "$task_json" ]]; then
  echo "Task JSON not found: $task_json" >&2
  exit 1
fi

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project_name="$(jq -r '.project_name // "untitled_ai_video"' "$task_json")"
workflow_mode="$(jq -r '.workflow_mode // "manual_render"' "$task_json")"
entry_stage="$(jq -r '.entry_stage // "auto"' "$task_json")"
sequence_state_mode="$(jq -r '.sequence_state_mode // "auto"' "$task_json")"
target_project_dir="$(jq -r '.target_project_dir // empty' "$task_json")"
source_script_path="$(jq -r '.source_script_path // empty' "$task_json")"
legacy_shot_count="$(jq -r '.shot_count_hint // empty' "$task_json")"
generation_unit_count="$(jq -r '.generation_unit_count_hint // empty' "$task_json")"
internal_shot_count="$(jq -r '.internal_shot_count_hint // .shot_count_hint // 1' "$task_json")"
render_strategy="$(jq -r '.render_strategy // "auto"' "$task_json")"
target_platform="$(jq -r '(.creative_context.platform // .constraints.platform // "") as $platform | if ($platform | length) > 0 then $platform else "seedance_2_0" end' "$task_json")"
target_duration_seconds="$(jq -r '.creative_context.duration_seconds // empty' "$task_json")"

within_seedance_single_generation=true
if [[ -n "$target_duration_seconds" ]] && [[ "$target_duration_seconds" =~ ^[0-9]+([.][0-9]+)?$ ]]; then
  if ! awk "BEGIN { exit !($target_duration_seconds <= 15) }"; then
    within_seedance_single_generation=false
  fi
fi

if [[ -z "$generation_unit_count" ]]; then
  if [[ "$render_strategy" == "one_prompt_multishot" ]]; then
    generation_unit_count=1
  elif [[ "$render_strategy" == "auto" && "$target_platform" == seedance* && "$within_seedance_single_generation" == true ]]; then
    generation_unit_count=1
  elif [[ -n "$legacy_shot_count" ]]; then
    generation_unit_count="$legacy_shot_count"
  else
    generation_unit_count=1
  fi
fi

if [[ "$render_strategy" == "auto" ]]; then
  if [[ "$target_platform" == seedance* && "$within_seedance_single_generation" == true && "$generation_unit_count" -eq 1 ]]; then
    render_strategy="one_prompt_multishot"
  else
    render_strategy="shot_per_clip"
  fi
fi

if [[ -z "$target_project_dir" ]]; then
  echo "target_project_dir is required in task JSON." >&2
  exit 1
fi

if ! [[ "$generation_unit_count" =~ ^[1-9][0-9]*$ ]]; then
  echo "generation_unit_count_hint must be a positive integer when provided." >&2
  exit 1
fi

if ! [[ "$internal_shot_count" =~ ^[1-9][0-9]*$ ]]; then
  echo "internal_shot_count_hint must be a positive integer when provided." >&2
  exit 1
fi

case "$render_strategy" in
  one_prompt_multishot|shot_per_clip) ;;
  *)
    echo "render_strategy must resolve to one_prompt_multishot or shot_per_clip." >&2
    exit 1
    ;;
esac

if [[ "$render_strategy" == "one_prompt_multishot" && "$within_seedance_single_generation" != true ]]; then
  echo "one_prompt_multishot exceeds the Seedance 15-second single-generation limit; split or re-plan the generation units." >&2
  exit 1
fi

case "$workflow_mode" in
  manual_render|full_auto_render) ;;
  *)
    echo "workflow_mode must be manual_render or full_auto_render." >&2
    exit 1
    ;;
esac

case "$entry_stage" in
  auto|universal_intake|scriptwriting|script_breakdown) ;;
  *)
    echo "entry_stage must be auto, universal_intake, scriptwriting (legacy alias), or script_breakdown." >&2
    exit 1
    ;;
esac

case "$sequence_state_mode" in
  auto|off|required) ;;
  *)
    echo "sequence_state_mode must be auto, off, or required." >&2
    exit 1
    ;;
esac

resolved_entry_stage="$entry_stage"
script_source_mode="development_required"

if [[ "$entry_stage" == "auto" ]]; then
  if [[ -n "$source_script_path" && -f "$source_script_path" ]]; then
    resolved_entry_stage="script_breakdown"
    script_source_mode="provided_script"
  else
    resolved_entry_stage="universal_intake"
    script_source_mode="development_required"
  fi
elif [[ "$entry_stage" == "script_breakdown" ]]; then
  if [[ -z "$source_script_path" || ! -f "$source_script_path" ]]; then
    echo "entry_stage=script_breakdown requires a valid source_script_path." >&2
    exit 1
  fi
  script_source_mode="provided_script"
elif [[ "$entry_stage" == "scriptwriting" ]]; then
  # Compatibility for pre-v18 task files. `scriptwriting` is a legacy task
  # label, not an installed Skill; new work enters universal-intake.
  resolved_entry_stage="universal_intake"
  script_source_mode="development_required"
else
  script_source_mode="development_required"
fi

"$repo_root/scripts/scaffold_ai_video_project.sh" "$target_project_dir" "$generation_unit_count"

cp "$task_json" "$target_project_dir/05_runtime/task.json"

if [[ -n "$source_script_path" && -f "$source_script_path" ]]; then
  cp "$source_script_path" "$target_project_dir/00_script/script.md"
  ext="${source_script_path##*.}"
  cp "$source_script_path" "$target_project_dir/00_script/source_script.${ext}" 2>/dev/null || true
fi

tmp_manifest="$(mktemp)"
jq \
  --arg project_name "$project_name" \
  --arg workflow_mode "$workflow_mode" \
  --arg entry_stage "$entry_stage" \
  --arg resolved_entry_stage "$resolved_entry_stage" \
  --arg script_source_mode "$script_source_mode" \
  --arg sequence_state_mode "$sequence_state_mode" \
  --arg render_strategy "$render_strategy" \
  --argjson generation_unit_count "$generation_unit_count" \
  --argjson internal_shot_count "$internal_shot_count" \
  '.project_name = $project_name
  | .status = "planning"
  | .current_stage = (if $resolved_entry_stage == "script_breakdown" then "project_configuration_draft_ready" else ($resolved_entry_stage + "_ready") end)
  | .pipeline.workflow_mode = $workflow_mode
  | .pipeline.entry_stage = $entry_stage
  | .pipeline.resolved_entry_stage = $resolved_entry_stage
  | .pipeline.script_source_mode = $script_source_mode
  | .pipeline.sequence_state_mode = $sequence_state_mode
  | .pipeline.render_strategy = $render_strategy
  | .pipeline.generation_unit_count = $generation_unit_count
  | .pipeline.internal_shot_count = $internal_shot_count
  | .episodes[0].shots = (.episodes[0].shots | map(
      .generation_unit_id = (.generation_unit_id // (.shot_id | sub("shot_"; "unit_")))
      | .internal_shot_count = (if $render_strategy == "one_prompt_multishot" then $internal_shot_count else 1 end)
    ))' \
  "$target_project_dir/05_runtime/project_manifest.json" >"$tmp_manifest"
mv "$tmp_manifest" "$target_project_dir/05_runtime/project_manifest.json"

python3 "$repo_root/scripts/prepare_sequence_state_mvp.py" "$target_project_dir" >/dev/null

cat >>"$target_project_dir/05_runtime/run_log.md" <<EOF

## Agent MVP Run

- Task file: $task_json
- Workflow mode: $workflow_mode
- Entry stage: $entry_stage
- Resolved entry stage: $resolved_entry_stage
- Source script: ${source_script_path:-not provided}
- Script source mode: $script_source_mode
- Sequence state mode: $sequence_state_mode
- Render strategy: $render_strategy
- Generation unit count: $generation_unit_count
- Internal shot count: $internal_shot_count
- Status: $( [[ "$resolved_entry_stage" == "script_breakdown" ]] && printf 'project_configuration_draft_ready' || printf '%s_ready' "$resolved_entry_stage" )
EOF

echo "Agent MVP initialized project at: $target_project_dir"
