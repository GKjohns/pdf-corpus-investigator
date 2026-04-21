#!/usr/bin/env bash
# Second-pass pattern discovery. Greps <workspace>/text/*.txt for a regex and
# prints a compact "page: matching line" table, sorted by page.
#
# Usage: find_pattern.sh <workspace> '<regex>' [context_lines]
# Example: find_pattern.sh ws 'Exhibit [A-Z]\b' 0
set -euo pipefail

WORKSPACE="${1:?usage: find_pattern.sh <workspace> <regex> [context]}"
PATTERN="${2:?missing regex}"
CTX="${3:-0}"

cd "$WORKSPACE"

# Extract page number from filename like text/p-042.txt -> 42
# Print as "PPP\tFIRST_MATCH_LINE" for easy eyeballing.
grep -nH -E -C"$CTX" "$PATTERN" text/p-*.txt 2>/dev/null \
  | awk -F: '
    {
      # $1 is the path (text/p-NNN.txt)
      n=$1
      sub(/.*\/p-0*/, "", n)
      sub(/\.txt.*/, "", n)
      # reconstruct the rest of the line after the first two colons
      rest=$0
      sub(/^[^:]*:[^:]*:/, "", rest)
      printf "%s\t%s\n", n, rest
    }
  ' \
  | sort -n \
  | head -500
