#!/usr/bin/env bash
# Checks a mod's user-facing documentation in one call, to decide whether a change needs the
# sync-documentation skill. It finds the project from its own path, so it must be called through the
# project's scripts symlink (scripts/doc_check.sh).
#
# Usage: scripts/doc_check.sh [KEYWORD...]
#
# Prints:
#   - whether About/About.xml's <modVersion> matches Directory.Build.props's <VersionPrefix>, whether it
#     comes right after <supportedVersions>, and whether it has IgnoreIfNoMatchingField="True" exactly
#     when <supportedVersions> lists a version older than 1.4
#   - SteamDescription.txt's size in bytes against Steam's limit (steam_change_note.py), and any RimWorld
#     version it mentions
#   - case-insensitive hits for each KEYWORD in README.md, SteamDescription.txt, About/About.xml and
#     the sibling <repo>.wiki repository's .md files, at most 15 per file
#
# Exit codes:
#   0  no problems (keyword hits are not problems)
#   1  a problem with <modVersion> or SteamDescription.txt; each is printed with PROBLEM
#   4  usage error, or ripgrep is missing

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
PROJECT_DIR="$(cd "$(dirname "$SCRIPT")/.." && pwd)"
WIKI_DIR="$(dirname "$PROJECT_DIR")/$(basename "$PROJECT_DIR").wiki"

case "${1:-}" in
    -h|--help) sed -n '2,20p' "$SCRIPT" | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*) echo "Unknown option: $1" >&2; exit 4 ;;
esac

# shellcheck source=lib.sh
source "$PROJECT_DIR/scripts/lib.sh"
require_rg

cd "$PROJECT_DIR"
problems=0
problem() { echo "PROBLEM: $*"; problems=1; }

echo "== Version"
about="About/About.xml"
props="Directory.Build.props"
prefix=""
[[ -f "$props" ]] && prefix="$(sed -n -E 's|.*<VersionPrefix>([^<]+)</VersionPrefix>.*|\1|p' "$props" | head -1)"
if [[ ! -f "$about" ]]; then
    problem "$about not found"
else
    mod_line="$(rg -m1 '<modVersion' "$about" || true)"
    mod_version="$(sed -n -E 's|.*<modVersion[^>]*>([^<]+)</modVersion>.*|\1|p' <<<"$mod_line")"
    if [[ -z "$prefix" ]]; then
        problem "no <VersionPrefix> in $props"
    elif [[ -z "$mod_line" ]]; then
        problem "no <modVersion> in $about (VersionPrefix is $prefix)"
    elif [[ "$mod_version" != "$prefix" ]]; then
        problem "<modVersion> is $mod_version, <VersionPrefix> is $prefix"
    else
        echo "OK: modVersion and VersionPrefix are both $prefix"
    fi
    if [[ -n "$mod_line" ]]; then
        old_versions="$(sed -n '/<supportedVersions>/,/<\/supportedVersions>/p' "$about" \
            | sed -n -E 's|.*<li>1\.([0-3])</li>.*|1.\1|p' | tr '\n' ' ')"
        has_attr=false
        [[ "$mod_line" == *'IgnoreIfNoMatchingField="True"'* ]] && has_attr=true
        if [[ -n "$old_versions" && "$has_attr" == false ]]; then
            problem "<supportedVersions> lists ${old_versions% } but <modVersion> lacks IgnoreIfNoMatchingField=\"True\""
        elif [[ -z "$old_versions" && "$has_attr" == true ]]; then
            problem "<modVersion> has IgnoreIfNoMatchingField=\"True\" but no supported version is older than 1.4"
        fi
        if ! rg -q -U '</supportedVersions>(\s|<!--(?s:.*?)-->)*<modVersion\b' "$about"; then
            problem "<modVersion> doesn't come right after <supportedVersions>"
        fi
    fi
fi

echo "== SteamDescription.txt"
steam="SteamDescription.txt"
if [[ -f "$steam" ]]; then
    if size="$(scripts/steam_change_note.py check-description <"$steam")"; then
        echo "OK: $size"
    else
        problem "${size:-its size could not be checked}"
    fi
    mentions="$(rg -n -i -M 200 --max-columns-preview '\b(1\.[0-9]|b1[89])\b|rimworld (version|[0-9])' "$steam" || true)"
    if [[ -n "$mentions" ]]; then
        problem "mentions a RimWorld version, which it must not:"
        echo "$mentions"
    fi
else
    echo "(none)"
fi

if [[ $# -gt 0 ]]; then
    targets=()
    for f in README.md "$steam" "$about"; do [[ -f "$f" ]] && targets+=("$f"); done
    [[ -d "$WIKI_DIR" ]] && targets+=("../$(basename "$WIKI_DIR")")
    patterns=()
    for k in "$@"; do patterns+=(-e "$k"); done
    echo "== Keyword hits: $*"
    if [[ ${#targets[@]} -eq 0 ]]; then
        echo "(no documents)"
    else
        rg -n -i -F --sort path -m 15 --no-heading --with-filename -M 200 --max-columns-preview -g '*.md' -g '*.txt' -g '*.xml' \
            "${patterns[@]}" "${targets[@]}" || echo "(none)"
    fi
    [[ -d "$WIKI_DIR" ]] || echo "(no wiki repository at ../$(basename "$WIKI_DIR"))"
fi

exit "$problems"
}
