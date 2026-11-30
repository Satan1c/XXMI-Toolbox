#!/usr/bin/env bash
# Print the body of the "## <heading>" section of a changelog without its surrounding blank lines.
# Exits 1 with a message on stderr when the section is missing or empty.
set -euo pipefail

heading=${1:?usage: changelog_section.sh <heading> [file]}
file=${2:-CHANGELOG.md}

body=$(awk -v heading="$heading" '
  /^## / { in_section = ($0 == "## " heading); next }
  !in_section { next }
  /^[[:space:]]*$/ { pending = pending $0 "\n"; next }
  { if (started) printf "%s", pending; pending = ""; started = 1; print }
' "$file")

if [[ -z "$body" ]]; then
  echo "$file has no entries under \"## $heading\"" >&2
  exit 1
fi

printf '%s\n' "$body"
