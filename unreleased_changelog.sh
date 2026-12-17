#!/usr/bin/env bash
# Prints the body of CHANGELOG.md's Unreleased section: the lines between the
# '## [Unreleased]' heading and the next '## ' heading or link reference
# definition, without the blank lines that surround them.
set -euo pipefail

changelog="${1:-$(dirname "$0")/CHANGELOG.md}"

awk '
    /^## \[?Unreleased\]?[[:space:]]*$/ { inside = 1; next }
    inside && (/^## / || /^\[[^]]+\]: /) { exit }
    inside {
        if (!started && $0 ~ /^[[:space:]]*$/) next
        started = 1
        if ($0 ~ /^[[:space:]]*$/) { blanks = blanks $0 "\n"; next }
        printf "%s%s\n", blanks, $0
        blanks = ""
    }
' "$changelog"
