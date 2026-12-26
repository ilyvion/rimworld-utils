#!/usr/bin/env bash
# Prints the size in bytes of CHANGELOG.md's Unreleased section once converted to Steam markup, and
# warns if it is over Steam's 8000-byte change note limit. Also warns about each line of the section
# containing '.-', which means two entries are joined on one line, and about double quotes, which fail
# the Steam upload. It finds the project from its own path, so it must be called through the project's
# scripts symlink (scripts/steam_changelog_check.sh).
#
# Exit codes:
#   0  no problems
#   1  the size is over the limit, entries are joined, there is a double quote, or the conversion failed

set -euo pipefail

SCRIPT_DIR="$(dirname "${BASH_SOURCE[0]}")"
limit=8000
status=0

unreleased=$("$SCRIPT_DIR/unreleased_changelog.sh")
size=0
# steam_markup.sh rejects empty input.
if [[ -n "$unreleased" ]]; then
    markup=$(printf '%s\n' "$unreleased" | "$SCRIPT_DIR/steam_markup.sh")
    size=$(printf '%s\n' "$markup" | wc -c)
    # steam_markup.sh has printed the warning.
    [[ "$markup" != *\"* ]] || status=1
fi

echo "Unreleased changelog as Steam markup: $size bytes (limit $limit)"
if ((size > limit)); then
    echo "warning: $((size - limit)) bytes over Steam's change note limit" >&2
    status=1
fi

while IFS= read -r line; do
    if [[ "$line" == *.-* ]]; then
        before="${line%%.-*}."
        after="-${line#*.-}"
        ((${#before} <= 40)) || before="${before: -40}"
        echo "warning: entries joined on one line, missing a line break at: $before${after:0:40}" >&2
        status=1
    fi
done <<<"$unreleased"

exit "$status"
