#!/usr/bin/env bash
# Split <workspace>/source/*.pdf into <workspace>/sections/NN-<name>.pdf
# by page ranges supplied in <workspace>/sections.tsv (auto-created on first run).
#
# sections.tsv format — one section per line, tab-separated:
#
#   01-cover.pdf              1       11
#   02-exhibits.pdf           12      58
#   03-medical-records.pdf    59      200
#
# Idempotent: sections/*.pdf that already exist are skipped.
#
# Usage: split_sections.sh <workspace>
set -euo pipefail

WORKSPACE="${1:?usage: split_sections.sh <workspace>}"
cd "$WORKSPACE"
mkdir -p sections page_pdfs

# The "canonical" single source PDF is source/*.pdf. If there are multiple, we
# concatenate them in filename order into _tmp_combined.pdf for splitting.
shopt -s nullglob
src_files=(source/*.pdf)
if [ ${#src_files[@]} -eq 0 ]; then
  echo "no PDFs in source/"; exit 1
elif [ ${#src_files[@]} -eq 1 ]; then
  SRC="${src_files[0]}"
else
  SRC="_tmp_combined.pdf"
  if [ ! -f "$SRC" ]; then
    pdfunite "${src_files[@]}" "$SRC"
  fi
fi

# Explode once (cached) so we can cheaply build arbitrary section ranges.
if ! ls page_pdfs/p-1.pdf >/dev/null 2>&1; then
  pdfseparate "$SRC" "page_pdfs/p-%d.pdf"
fi

# Bootstrap a default sections.tsv if the user hasn't written one.
if [ ! -f sections.tsv ]; then
  total=$(pdfinfo "$SRC" | awk '/^Pages:/ {print $2}')
  cat > sections.tsv <<EOF
# One tab-separated line per section: <filename>\t<start_page>\t<end_page>
# Edit this file, then rerun split_sections.sh. Lines starting with # are ignored.
01-full-corpus.pdf	1	$total
EOF
  echo "created default sections.tsv — edit it and rerun to get meaningful sections"
fi

while IFS=$'\t' read -r name start end; do
  [[ -z "$name" || "$name" =~ ^# ]] && continue
  out="sections/$name"
  if [ -f "$out" ]; then echo "skip $name"; continue; fi
  files=()
  for i in $(seq "$start" "$end"); do files+=("page_pdfs/p-$i.pdf"); done
  pdfunite "${files[@]}" "$out"
  echo "built $out (pages $start-$end)"
done < sections.tsv

echo "sections:"
ls -lh sections/ 2>/dev/null || true
