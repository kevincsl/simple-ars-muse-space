#!/usr/bin/env bash
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

STATE_FILE="$HOME/hooks/state/ars-relay-health.last-wake"
down=""
curl --fail --silent --max-time 5 --noproxy '*' http://127.0.0.1:8100/healthz >/dev/null 2>&1 || down="relay(8100)"
curl --fail --silent --max-time 5 --noproxy '*' http://127.0.0.1:8200/healthz >/dev/null 2>&1 || down="${down:+$down }ai-bridge(8200)"
if [[ -z "$down" ]]; then
  silent "ars relay and ai bridge healthy" '{}'
  exit 0
fi

now=$(date +%s)
last=0
if [[ -f "$STATE_FILE" ]]; then
  last=$(cat "$STATE_FILE" 2>/dev/null || echo 0)
fi
if (( now - last < 3600 )); then
  silent "ars service down ($down), wake cooldown" "{\"last_wake\":$last}"
  exit 0
fi
if [[ "${HATCH_HOOK_DRY_RUN:-0}" != "1" ]]; then
  echo "$now" > "$STATE_FILE"
fi
wake "ars service down: $down — reinstall systemd unit(s) from ~/workspace/ars-muse-space/ (relay/ars-relay.service, muse-ai-bridge.service) and restart" "{\"down\":\"$down\"}"
