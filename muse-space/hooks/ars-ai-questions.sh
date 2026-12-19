#!/usr/bin/env bash
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
F="$HOME/workspace/ars-muse-space/tunnel/ai-request.json"
STATE_FILE="$HOME/hooks/state/ars-ai-questions.last-wake"
mkdir -p "$HOME/hooks/state"
if [[ ! -f "$F" ]]; then silent "no ai question request" '{}'; exit 0; fi
mtime=$(stat -c %Y "$F")
last=0
[[ -f "$STATE_FILE" ]] && last=$(cat "$STATE_FILE" 2>/dev/null || echo 0)
if (( mtime <= last )); then silent "already handled" "{\"mtime\":$mtime}"; exit 0; fi
if [[ "${HATCH_HOOK_DRY_RUN:-0}" != "1" ]]; then echo "$mtime" > "$STATE_FILE"; fi
wake "ars ai question generation requested" "{\"mtime\":$mtime}"
