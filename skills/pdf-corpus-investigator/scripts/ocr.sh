#!/usr/bin/env bash
# Parallel OCR over <workspace>/pages/p-NNN.png -> <workspace>/text/p-NNN.txt.
# Idempotent: each page .txt that already exists is skipped. Safe to resume.
#
# Usage: ocr.sh <workspace> [parallelism] [tesseract_psm]
set -euo pipefail

WORKSPACE="${1:?usage: ocr.sh <workspace> [parallelism] [tesseract_psm]}"
PARALLEL="${2:-8}"
PSM="${3:-6}"

cd "$WORKSPACE"
mkdir -p text

ls pages/p-*.png 2>/dev/null | xargs -n1 -P"$PARALLEL" -I{} bash -c '
  f="$1"; psm="$2"
  base=$(basename "$f" .png)
  out="text/$base"
  if [ ! -f "$out.txt" ]; then
    tesseract "$f" "$out" -l eng --psm "$psm" 2>/dev/null
  fi
' _ {} "$PSM"

echo "ocr: $(ls text/*.txt 2>/dev/null | wc -l | tr -d ' ') text files"
