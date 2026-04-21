#!/usr/bin/env bash
# Rasterize every PDF under <workspace>/source/ to <workspace>/pages/p-NNN.png.
# Idempotent: each page PNG that already exists is skipped.
#
# Usage: rasterize.sh <workspace> [dpi]
set -euo pipefail

WORKSPACE="${1:?usage: rasterize.sh <workspace> [dpi]}"
DPI="${2:-200}"

cd "$WORKSPACE"
mkdir -p pages

# Global page counter across all source PDFs, so pages/p-NNN.png is unique.
counter=0
for src in source/*.pdf; do
  [ -e "$src" ] || { echo "no PDFs in source/"; exit 1; }
  total=$(pdfinfo "$src" | awk '/^Pages:/ {print $2}')
  for i in $(seq 1 "$total"); do
    counter=$((counter + 1))
    out=$(printf "pages/p-%03d.png" "$counter")
    if [ -f "$out" ]; then continue; fi
    # pdftoppm writes "<prefix>-N.png" — render single page then rename to global N.
    tmp_prefix=$(printf "pages/.tmp-%03d" "$counter")
    pdftoppm -r "$DPI" -png -gray -f "$i" -l "$i" "$src" "$tmp_prefix"
    mv "${tmp_prefix}-${i}.png" "$out" 2>/dev/null || mv "${tmp_prefix}.png" "$out"
  done
done

echo "rasterized: $(ls pages/p-*.png 2>/dev/null | wc -l | tr -d ' ') pages"
