#!/usr/bin/env bash
# One-shot bootstrap for a new corpus workspace.
#
#   bootstrap.sh <workspace> <source_pdf_or_dir>
#
# - Creates the workspace layout (source/, pages/, text/, sections/, index/).
# - Copies source PDF(s) into <workspace>/source/.
# - Checks that poppler + tesseract are installed, installs with brew on macOS
#   if they aren't (asks first).
set -euo pipefail

WORKSPACE="${1:?usage: bootstrap.sh <workspace> <source_pdf_or_dir>}"
SRC_INPUT="${2:?missing source pdf or directory}"

mkdir -p "$WORKSPACE"/{source,pages,text,sections,index}

if [ -d "$SRC_INPUT" ]; then
  cp "$SRC_INPUT"/*.pdf "$WORKSPACE/source/"
elif [ -f "$SRC_INPUT" ]; then
  cp "$SRC_INPUT" "$WORKSPACE/source/"
else
  echo "not a file or directory: $SRC_INPUT" >&2
  exit 1
fi

need_install=()
command -v pdfinfo     >/dev/null || need_install+=(poppler)
command -v tesseract   >/dev/null || need_install+=(tesseract)

if [ ${#need_install[@]} -gt 0 ]; then
  if [[ "$OSTYPE" == "darwin"* ]] && command -v brew >/dev/null; then
    echo "missing tools: ${need_install[*]}"
    read -p "install via brew? [y/N] " -n 1 -r; echo
    [[ $REPLY =~ ^[Yy]$ ]] && brew install "${need_install[@]}"
  else
    echo "install these tools before continuing: ${need_install[*]}" >&2
    echo "  Debian/Ubuntu: apt install poppler-utils tesseract-ocr"  >&2
    exit 1
  fi
fi

echo "workspace ready at $WORKSPACE"
echo "next steps:"
echo "  1. rasterize.sh $WORKSPACE"
echo "  2. ocr.sh $WORKSPACE"
echo "  3. python3 build_index.py $WORKSPACE"
echo "  4. edit $WORKSPACE/sections.tsv (created on first split_sections.sh run)"
echo "  5. split_sections.sh $WORKSPACE"
