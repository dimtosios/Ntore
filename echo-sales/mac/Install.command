#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
if [ "$(uname -m)" != arm64 ]; then echo "Χρειάζεται Mac με Apple Silicon χωρίς Rosetta."; exit 1; fi
base="$HOME/Library/Application Support/EchoSales"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
# Prefer the permanent runtime. Accept old version folders, even with numeric suffixes.
legacy='^Echo[[:space:]]?(Mac|8|9|10|11)([[:space:]](\([0-9]+\)|[0-9]+))?$'
for folder in "$base/runtime" "$HOME/Downloads/Echo11/.venv" "$HOME"/Downloads/Echo*/.venv; do
  if [ "$folder" != "$base/runtime" ]; then
    prev="$(basename "$(dirname "$folder")")"
    [[ "$prev" =~ $legacy ]] || continue
  fi
  py="$folder/bin/python"
  [ -x "$py" ] || continue
  if "$py" -B -E -s -c 'import numpy, mlx_whisper, mlx_lm, sherpa_onnx, huggingface_hub' >/dev/null 2>&1; then
    echo "Βρέθηκαν οι βιβλιοθήκες στο $folder"
    exec "$py" -B -E -s install.py
  fi
done
echo 'Δεν βρέθηκε ολοκληρωμένη εγκατάσταση Echo. Δεν ξεκίνησε λήψη. Βεβαιώσου ότι ολοκληρώθηκε το Echo 11 και ότι ο φάκελός του παραμένει στις Λήψεις.'
exit 1
