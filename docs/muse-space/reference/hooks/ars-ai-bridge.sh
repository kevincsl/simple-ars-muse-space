#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
shopt -s nullglob
files=("$HOME"/workspace/ars-muse-space/ai-bridge/pending/*.json)
if [ ${#files[@]} -eq 0 ]; then silent "no pending AI request" '{}'; else wake "AI bridge request pending" "{\"count\":${#files[@]}}"; fi