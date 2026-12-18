#!/bin/bash
set -eu
umask 077
base="$HOME/Library/Application Support/EchoSales"
if [ -f "$base/startup.log" ] && [ "$(wc -c < "$base/startup.log")" -gt 524288 ]; then
  tail -c 65536 "$base/startup.log" > "$base/startup.previous.log"
  : > "$base/startup.log"
fi
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
if ! (cd "$base/current" && exec "$base/runtime/bin/python" -B -E -s server.py); then
  /usr/bin/osascript -e 'display alert "Echo Sales" message "Η εφαρμογή δεν μπόρεσε να ξεκινήσει. Δες το αρχείο ~/Library/Application Support/EchoSales/startup.log."'
  exit 1
fi
