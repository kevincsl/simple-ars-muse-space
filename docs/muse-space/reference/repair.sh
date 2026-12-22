#!/usr/bin/env bash
# Repair ARS services after VM replacement. Run in agent environment
# (console needs egress proxy inheritance; never systemd for console).
set -uo pipefail
W="$HOME/workspace/ars-muse-space"
# shim + bridge: systemd units (wiped on VM replacement)
for u in ars-shim ars-bridge; do
  if ! systemctl is-active --quiet $u 2>/dev/null; then
    sudo cp $W/units/$u.service /etc/systemd/system/$u.service
    sudo systemctl daemon-reload
    sudo systemctl enable --now $u
  fi
done
# console: agent-launched
$W/start_console.sh
for p in 8300/api/healthz 8100/healthz 8200/healthz; do
  curl -fsS --max-time 5 "http://127.0.0.1:$p" >/dev/null && echo "$p ok" || echo "$p DOWN"
done
rm -f $W/wake.json
