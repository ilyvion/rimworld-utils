#!/usr/bin/env bash
# Prints the size in bytes of CHANGELOG.md's Unreleased section once converted to Steam markup, and
# warns if it is over Steam's 7999-byte change note limit. Also warns about each line of the section
# containing '.-', which means two entries are joined on one line, and about double quotes, which fail
# the Steam upload. It finds the project from its own path, so it must be called through the project's
# scripts symlink (scripts/steam_changelog_check.sh).
#
# Usage: scripts/steam_changelog_check.sh [<tag>]
#
# The size includes the header with the release's tag. Without <tag>, it counts one as long as v10.10.10.
#
# Exit codes:
#   0  no problems
#   1  the size is over the limit, entries are joined, there is a double quote, or the conversion failed
#   4  usage error

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

if [[ $# -gt 1 || "${1:-}" == -* ]]; then
    echo "Usage: scripts/steam_changelog_check.sh [<tag>]" >&2
    exit 4
fi

SCRIPT_DIR="$(dirname "${BASH_SOURCE[0]}")"
tag="${1:-v10.10.10}"
status=0

unreleased=$("$SCRIPT_DIR/unreleased_changelog.sh")
markup=""
# steam_markup.sh rejects empty input.
if [[ -n "$unreleased" ]]; then
    markup=$(printf '%s\n' "$unreleased" | "$SCRIPT_DIR/steam_markup.sh" "$tag")$'\n'
fi

printf 'Unreleased changelog as Steam markup: '
printf '%s' "$markup" | "$SCRIPT_DIR/steam_change_note.py" check || status=1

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
}
