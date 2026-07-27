#!/bin/bash
# Hook: UserPromptSubmit
# Collect explicit user correction signals into evolution/signals.jsonl.

set -euo pipefail
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
exec bash "$ROOT/.codex/hooks/detect-feedback-signal.sh"
