#!/usr/bin/env bash
# Prints the size in bytes of CHANGELOG.md's Unreleased section once converted to Steam markup, and
# warns if it is over Steam's 8000-byte change note limit. It finds the project from its own path, so
# it must be called through the project's scripts symlink (scripts/steam_changelog_check.sh).
#
# Exit codes:
#   0  the size is within the limit
#   1  the size is over the limit, or the conversion failed

set -euo pipefail

SCRIPT_DIR="$(dirname "${BASH_SOURCE[0]}")"
limit=8000

markup=$("$SCRIPT_DIR/unreleased_changelog.sh" | "$SCRIPT_DIR/steam_markup.sh")
size=$(printf '%s\n' "$markup" | wc -c)

echo "Unreleased changelog as Steam markup: $size bytes (limit $limit)"
if ((size > limit)); then
    echo "warning: $((size - limit)) bytes over Steam's change note limit" >&2
    exit 1
fi
