#!/bin/bash
# Hook: SessionStart
# Remind the agent when evolution signals or pending proposals exist.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SIGNALS="$ROOT/evolution/signals.jsonl"
PROPOSALS="$ROOT/evolution/proposals.md"
MSG=""

if [ -f "$SIGNALS" ]; then
  STATUS_JSON="$(python3 "$ROOT/scripts/evolution_runner_mvp.py" --repo-root "$ROOT" --status-only 2>/dev/null || true)"
  SIGNAL_COUNT="$(printf '%s' "$STATUS_JSON" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("active_signal_count", 0))' 2>/dev/null || echo 0)"
  IGNORED_COUNT="$(printf '%s' "$STATUS_JSON" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("ignored_signal_count", 0))' 2>/dev/null || echo 0)"
  if [ "${SIGNAL_COUNT:-0}" -gt 0 ] 2>/dev/null; then
    MSG="有 ${SIGNAL_COUNT} 条有效进化信号待消化。"
  fi
  if [ "${IGNORED_COUNT:-0}" -gt 0 ] 2>/dev/null; then
    if [ -n "$MSG" ]; then
      MSG="${MSG} 另有 ${IGNORED_COUNT} 条旧噪声已隔离。"
    else
      MSG="有 ${IGNORED_COUNT} 条旧进化噪声已隔离。"
    fi
  fi
fi

if [ -f "$PROPOSALS" ]; then
  PENDING_COUNT="$(awk '/^\*\*Proposal /{proposal=1; status=""} proposal&&/^- status: pending/{c++; proposal=0} END{print c+0}' "$PROPOSALS" 2>/dev/null)"
  if [ "${PENDING_COUNT:-0}" -gt 0 ] 2>/dev/null; then
    if [ -n "$MSG" ]; then
      MSG="${MSG} 还有 ${PENDING_COUNT} 条待审批提案。"
    else
      MSG="有 ${PENDING_COUNT} 条待审批的进化提案。"
    fi
  fi
fi

[ -n "$MSG" ] && echo "$MSG"
exit 0
