#!/usr/bin/env bash
# Muse hook, every 5 s, delivery: main chat. Wakes Muse only when there is work. Prompt: README.md in this folder.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
export ARS_HOST_HOME="$HOME/workspace/simple-ars-host"
if work=$(python3 "$ARS_HOST_HOME/simple-ars/console/docs/agent-hosting/ars_host.py" work); then
  wake "simple-ars has work" "$work"
else
  silent "no simple-ars work" '{}'
fi
