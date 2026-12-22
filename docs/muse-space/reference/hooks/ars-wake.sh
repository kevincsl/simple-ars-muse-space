#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
W="$HOME/workspace/ars-muse-space/wake.json"
S="$HATCH_HOOK_STATE_DIR/seen"
if [ -f "$W" ]; then
  M=$(stat -c %Y "$W")
  if [ ! -f "$S" ] || [ "$M" != "$(cat "$S")" ]; then
    echo "$M" > "$S"
    wake "ARS console unreachable, repair requested" '{}'
    exit 0
  fi
fi
silent "no wake request" '{}'