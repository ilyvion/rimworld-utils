#!/usr/bin/env bash
# Checks a mod's user-facing documentation in one call, to decide whether a change needs the
# sync-documentation skill. It finds the project from its own path, so it must be called through the
# project's scripts symlink (scripts/doc_check.sh).
#
# Usage: scripts/doc_check.sh [KEYWORD...]
#
# Prints:
#   - whether About/About.xml's <modVersion> matches Directory.Build.props's <VersionPrefix>, and
#     whether it has IgnoreIfNoMatchingField="True" exactly when <supportedVersions> lists a version
#     older than 1.4
#   - SteamDescription.txt's size against the 8000-character limit, and any RimWorld version it mentions
#   - case-insensitive hits for each KEYWORD in README.md, SteamDescription.txt, About/About.xml and
#     the sibling <repo>.wiki repository's .md files, at most 15 per file
#
# Exit codes:
#   0  no problems (keyword hits are not problems)
#   1  a version, size or version-mention problem; each is printed with PROBLEM
#   4  usage error

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
PROJECT_DIR="$(cd "$(dirname "$SCRIPT")/.." && pwd)"
WIKI_DIR="$(dirname "$PROJECT_DIR")/$(basename "$PROJECT_DIR").wiki"
STEAM_LIMIT=8000

case "${1:-}" in
    -h|--help) sed -n '2,19p' "$SCRIPT" | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*) echo "Unknown option: $1" >&2; exit 4 ;;
esac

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
    fi
fi

echo "== SteamDescription.txt"
steam="SteamDescription.txt"
if [[ -f "$steam" ]]; then
    size="$(wc -c <"$steam")"
    if (( size >= STEAM_LIMIT )); then
        problem "$size characters, limit is under $STEAM_LIMIT"
    else
        echo "OK: $size characters (limit under $STEAM_LIMIT)"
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
