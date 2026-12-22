#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
ok=1
for p in 8300/api/healthz 8100/healthz 8200/healthz; do curl -fsS --max-time 5 "http://127.0.0.1:$p" >/dev/null 2>&1 || ok=0; done
if [ $ok = 1 ]; then silent "all healthy" '{}'; else wake "ARS service unhealthy" '{}'; fi