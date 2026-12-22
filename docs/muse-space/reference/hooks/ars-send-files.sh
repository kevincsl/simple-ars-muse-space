#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
shopt -s nullglob
files=("$HOME"/workspace/ars-muse-space/notify.d/*.json)
if [ ${#files[@]} -eq 0 ]; then silent "no pending notifications" '{}'; else wake "ARS notifications to deliver to main chat" "{\"count\":${#files[@]}}"; fi
