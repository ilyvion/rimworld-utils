#!/usr/bin/env bash
# Adds entries to CHANGELOG.md's Unreleased section and prints the resulting section. It finds the
# project from its own path, so it must be called through the project's scripts symlink
# (scripts/changelog_add.sh).
#
# Usage: scripts/changelog_add.sh [-f CHANGELOG] <Dependencies|Added|Changed|Fixed> ENTRY...
#
# Each ENTRY becomes one '- ENTRY' line (a leading '- ' in ENTRY is dropped) at the bottom of that
# section's list, in the order given. A missing section is created in the order Dependencies, Added,
# Changed, Fixed. An entry with a double quotation mark or a line break is rejected; use apostrophes.
# The section name is case-insensitive.
#
# Exit codes:
#   0  entries added; the Unreleased section is printed
#   1  the changelog or its '## [Unreleased]' heading was not found; nothing changed
#   4  usage error or rejected entry; nothing changed

set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
SCRIPT_DIR="$(dirname "$SCRIPT")"
changelog="$(cd "$SCRIPT_DIR/.." && pwd)/CHANGELOG.md"

usage() { sed -n '2,17p' "$SCRIPT" | sed 's/^# \{0,1\}//'; }

case "${1:-}" in
    -h|--help) usage; exit 0 ;;
    -f) [[ $# -ge 2 ]] || { echo "-f needs a path" >&2; exit 4; }; changelog="$2"; shift 2 ;;
    -*) echo "Unknown option: $1" >&2; exit 4 ;;
esac

if [[ $# -lt 2 ]]; then
    usage >&2
    exit 4
fi

lower="${1,,}"
case "$lower" in
    dependencies|added|changed|fixed) section="${lower^}" ;;
    *) echo "Unknown section '$1'; use Dependencies, Added, Changed or Fixed" >&2; exit 4 ;;
esac
shift

entries=""
for entry in "$@"; do
    entry="${entry#"${entry%%[![:space:]]*}"}"
    entry="${entry%"${entry##*[![:space:]]}"}"
    entry="${entry#- }"
    if [[ -z "$entry" ]]; then
        echo "Rejected an empty entry" >&2; exit 4
    fi
    if [[ "$entry" == *$'\n'* || "$entry" == *$'\r'* ]]; then
        echo "Rejected an entry with a line break: $entry" >&2; exit 4
    fi
    if [[ "$entry" == *'"'* || "$entry" == *'“'* || "$entry" == *'”'* ]]; then
        echo "Rejected an entry with a double quotation mark; use apostrophes: $entry" >&2; exit 4
    fi
    entries+="- $entry"$'\n'
done

if [[ ! -f "$changelog" ]]; then
    echo "$changelog not found" >&2; exit 1
fi

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT

SECTION="$section" ENTRIES="${entries%$'\n'}" awk '
    function rank(name) {
        if (name == "Dependencies") return 1
        if (name == "Added") return 2
        if (name == "Changed") return 3
        if (name == "Fixed") return 4
        return 0
    }
    function heading_name(line) {
        sub(/^###[[:space:]]+/, "", line)
        sub(/[[:space:]]+$/, "", line)
        return line
    }
    function blank(i) { return lines[i] ~ /^[[:space:]]*$/ }
    function emit_entries() { for (k = 1; k <= ne; k++) print entry[k] }

    { lines[++n] = $0 }

    END {
        section = ENVIRON["SECTION"]
        ne = split(ENVIRON["ENTRIES"], entry, "\n")

        for (i = 1; i <= n; i++) if (lines[i] ~ /^## \[?Unreleased\]?[[:space:]]*$/) { u = i; break }
        if (!u) exit 3
        e = n + 1
        for (i = u + 1; i <= n; i++) if (lines[i] ~ /^## / || lines[i] ~ /^\[[^]]+\]: /) { e = i; break }

        for (i = u + 1; i < e; i++) if (lines[i] ~ /^###[[:space:]]/ && heading_name(lines[i]) == section) { s = i; break }

        if (s) {
            # Bottom of the existing section: after its last list item and that item'"'"'s indented
            # continuation lines.
            send = e
            for (i = s + 1; i < e; i++) if (lines[i] ~ /^##/) { send = i; break }
            last = 0
            for (i = s + 1; i < send; i++) {
                if (lines[i] ~ /^[-*] /) last = i
                else if (last == i - 1 && lines[i] ~ /^[[:space:]]+[^[:space:]]/) last = i
            }
            for (i = 1; i <= n; i++) {
                print lines[i]
                if (last && i == last) emit_entries()
                if (!last && i == s) {
                    print ""
                    emit_entries()
                    if (s + 1 <= n && !blank(s + 1)) print ""
                }
            }
            exit 0
        }

        # A new section goes before the first section that ranks after it, else at the end of the
        # Unreleased block.
        before = 0
        for (i = u + 1; i < e; i++) if (lines[i] ~ /^###[[:space:]]/ && rank(heading_name(lines[i])) > rank(section)) { before = i; break }
        if (before) {
            for (i = 1; i <= n; i++) {
                if (i == before) { print "### " section; print ""; emit_entries(); print "" }
                print lines[i]
            }
            exit 0
        }
        after = u
        for (i = u + 1; i < e; i++) if (!blank(i)) after = i
        for (i = 1; i <= n; i++) {
            print lines[i]
            if (i == after) {
                print ""
                print "### " section
                print ""
                emit_entries()
                if (e <= n && after + 1 == e) print ""
            }
        }
    }
' "$changelog" >"$tmp" || {
    status=$?
    if [[ $status -eq 3 ]]; then
        echo "No '## [Unreleased]' heading in $changelog" >&2; exit 1
    fi
    exit "$status"
}

cat "$tmp" >"$changelog"
"$SCRIPT_DIR/unreleased_changelog.sh" "$changelog"
