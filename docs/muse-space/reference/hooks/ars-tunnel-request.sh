#!/usr/bin/env bash
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

REQ="$HOME/workspace/ars-muse-space/tunnel/request.json"
STATE_FILE="$HOME/hooks/state/ars-tunnel-request.last-wake"
mkdir -p "$HOME/hooks/state"

if [[ ! -f "$REQ" ]]; then
  silent "no tunnel request" '{}'
  exit 0
fi
mtime=$(stat -c %Y "$REQ")
now=$(date +%s)
last=0
if [[ -f "$STATE_FILE" ]]; then
  last=$(cat "$STATE_FILE" 2>/dev/null || echo 0)
fi
# Wake once per request file version.
if (( mtime <= last )); then
  silent "tunnel request already handled" "{\"mtime\":$mtime}"
  exit 0
fi
if [[ "${HATCH_HOOK_DRY_RUN:-0}" != "1" ]]; then
  echo "$mtime" > "$STATE_FILE"
fi
wake "ars tunnel request pending" "{\"mtime\":$mtime}"
