#!/usr/bin/env bash
# Console MUST run in agent environment: engine+tunnel inherit egress proxy.
# systemd processes cannot use proxy credentials. Clean NO_PROXY: bracketed
# IPv6 entries crash httpx (gate check) with InvalidURL.
set -euo pipefail
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
if curl -fsS --max-time 3 http://127.0.0.1:8300/api/healthz >/dev/null 2>&1; then echo "console already up"; exit 0; fi
cd "$HOME/workspace/ars-muse-space"
setsid nohup ./venv/bin/simple-ars-console --data-dir "$HOME/workspace/ars-muse-space/data" --port 8300 --no-browser --agent-mode >> console.log 2>&1 < /dev/null &
for i in $(seq 1 20); do curl -fsS --max-time 3 http://127.0.0.1:8300/api/healthz >/dev/null 2>&1 && { echo "console up"; exit 0; }; sleep 1; done
echo "console failed to start"; tail -20 console.log; exit 1
