#!/bin/bash
# PostToolUse
# If a substantive production artifact was just written, remind the workflow to send it to review.

set -euo pipefail

INPUT="$(cat)"
FILE_PATH="$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty' 2>/dev/null || true)"
HIT=""

if [ -n "$FILE_PATH" ]; then
  case "$FILE_PATH" in
    *script_breakdown.md|*story_packet.md|*asset_packet.md|*character-prompts.md|*scene-prompts.md|*prop-prompts.md|*palette-prompts.md|*shot_packet.md|*keyframe_packet.md|*video_packet.md)
      HIT=1
      ;;
  esac
else
  PATCH_PATHS="$(printf '%s' "$INPUT" | jq -r '.tool_input.patch // empty' 2>/dev/null | sed -nE 's/^\*\*\* (Add|Update) File: //p')"
  while IFS= read -r PATCH_PATH; do
    case "$PATCH_PATH" in
      *script_breakdown.md|*story_packet.md|*asset_packet.md|*character-prompts.md|*scene-prompts.md|*prop-prompts.md|*palette-prompts.md|*shot_packet.md|*keyframe_packet.md|*video_packet.md)
        HIT=1
        break
        ;;
    esac
  done <<< "$PATCH_PATHS"
fi

[ -n "$HIT" ] && printf '%s\n' '{"decision":"block","reason":"你刚产出或改动了实质产物。先走对应 packet 的 AI审，再等人审通过后继续下一阶段。"}'
exit 0
