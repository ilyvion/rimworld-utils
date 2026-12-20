#!/usr/bin/env bash
# Converts Markdown on stdin to the Steam markup that release_mod.yml uploads as the Workshop change
# note, and prints it: inline code becomes [b]...[/b], the result goes through the steamdown action's
# committed bundle at its origin/main, and list items lose their indentation.
#
# Usage: scripts/unreleased_changelog.sh | scripts/steam_markup.sh [| wc -c]
#
# The steamdown checkout is found at STEAMDOWN_DIR, by default ../../steamdown from rimworld-utils.
# Its origin/main is what the workflow's ilyvion/steamdown@main runs; fetch it to pick up changes.
# Prints a warning to stderr if the markup contains a double quote, which fails the Steam upload.
#
# Exit codes:
#   0  the markup is printed
#   1  the steamdown checkout or node was not found, or the conversion failed

set -euo pipefail

utils_dir="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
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

# Same transformation as release_mod.yml's 'Prepare Changelog for Steam' step.
prepared=$(python3 -c '
import re
import sys

text = sys.stdin.read()


def bold(m):
    escaped = re.sub(r"([\\`*_{}\[\]()#+\-.!|~<>:@])", r"\\\1", m.group(2))
    return f"[b]{escaped}[/b]"


text = re.sub(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", bold, text)
print(text)
')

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
    "$tmp/output" | sed 's/^[[:space:]]\+\[\*\]/[*]/')

if [[ "$markup" == *\"* ]]; then
    echo "warning: the markup contains a double quote, which would fail the Steam upload" >&2
fi

printf '%s\n' "$markup"
