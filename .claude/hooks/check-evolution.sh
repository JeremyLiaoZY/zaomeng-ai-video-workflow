#!/bin/bash
# Hook: SessionStart
# Remind the agent when evolution signals or pending proposals exist.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SIGNALS="$ROOT/evolution/signals.jsonl"
PROPOSALS="$ROOT/evolution/proposals.md"
MSG=""

if [ -f "$SIGNALS" ]; then
  SIGNAL_COUNT="$(grep -vc '"_placeholder"' "$SIGNALS" 2>/dev/null || true)"
  if [ "${SIGNAL_COUNT:-0}" -gt 0 ] 2>/dev/null; then
    MSG="有 ${SIGNAL_COUNT} 条新的进化信号待消化。"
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
