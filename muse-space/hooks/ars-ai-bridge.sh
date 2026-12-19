#!/usr/bin/env bash
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

PENDING_DIR="$HOME/workspace/ars-muse-space/ai-bridge/pending"
STATE_FILE="$HOME/hooks/state/ars-ai-bridge.last-wake"
mkdir -p "$PENDING_DIR" "$HOME/hooks/state"

count=$(find "$PENDING_DIR" -name '*.json' -type f 2>/dev/null | wc -l)
if (( count == 0 )); then
  silent "no pending ai requests" '{}'
  exit 0
fi

now=$(date +%s)
last=0
if [[ -f "$STATE_FILE" ]]; then
  last=$(cat "$STATE_FILE" 2>/dev/null || echo 0)
fi
if (( now - last < 15 )); then
  silent "ai bridge wake cooldown" "{\"pending\":$count}"
  exit 0
fi
if [[ "${HATCH_HOOK_DRY_RUN:-0}" != "1" ]]; then
  echo "$now" > "$STATE_FILE"
fi
wake "simple-ars AI grouping request pending" "{\"pending\":$count}"
