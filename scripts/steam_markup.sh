#!/usr/bin/env bash
# Converts Markdown on stdin to the Steam markup that release_mod.yml uploads as the Workshop change
# note, and prints it: inline code becomes [b]...[/b], the result goes through the steamdown action's
# committed bundle at its origin/main, list items lose their indentation, and the release's tag, such as
# v1.2.0, becomes the header if it is given. The first and the last two are steam_change_note.py's, which
# the workflow runs too.
#
# Usage: scripts/unreleased_changelog.sh | scripts/steam_markup.sh [<tag>] [| scripts/steam_change_note.py check]
#
# The steamdown checkout is found at STEAMDOWN_DIR, by default ../../steamdown from rimworld-utils.
# Its origin/main is what the workflow's ilyvion/steamdown@main runs; fetch it to pick up changes.
#
# Exit codes:
#   0  the markup is printed
#   1  the steamdown checkout, node or ripgrep was not found, or the conversion failed

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

utils_dir="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
# shellcheck source=lib.sh
source "$utils_dir/scripts/lib.sh"
require_rg 1
steamdown_dir="${STEAMDOWN_DIR:-$utils_dir/../../steamdown}"

if ! git -C "$steamdown_dir" rev-parse --verify -q origin/main >/dev/null 2>&1; then
    echo "steamdown checkout with an origin/main not found at $steamdown_dir; set STEAMDOWN_DIR" >&2
    exit 1
fi
if ! command -v node >/dev/null; then
    echo "node not found" >&2
    exit 1
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

prepared=$("$utils_dir/scripts/steam_change_note.py" prepare)

git -C "$steamdown_dir" archive origin/main dist | tar -x -C "$tmp"
: >"$tmp/output"
INPUT_MARKDOWN="$prepared" GITHUB_OUTPUT="$tmp/output" \
    env 'INPUT_ESCAPE-QUOTES=false' node "$tmp/dist/index.js" >"$tmp/log" || {
    cat "$tmp/log" >&2
    exit 1
}
if rg -q '^::error::' "$tmp/log"; then
    cat "$tmp/log" >&2
    exit 1
fi

# GITHUB_OUTPUT holds 'steam-markup<<DELIMITER', the value, then 'DELIMITER'.
markup=$(awk 'NR == 1 { sub(/^steam-markup<</, ""); delim = $0; next } $0 == delim { exit } { print }' \
    "$tmp/output" | "$utils_dir/scripts/steam_change_note.py" finish "$@")

printf '%s\n' "$markup"
exit
}
