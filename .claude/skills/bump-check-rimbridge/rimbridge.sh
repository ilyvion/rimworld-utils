#!/usr/bin/env bash
# Gathers what changed since the last release for the in-game (GABS/RimBridge) release check, and
# writes the .rimbridge_run release marker once the check is done. Run it from the mod's
# repository root.
#
# Usage: rimbridge.sh <command>
#
#   context   Print the last release tag, the CHANGELOG Unreleased section, the commits since the
#             tag, and the changed files, with those likely to need an in-game check flagged.
#   finish    Write .rimbridge_run from the report read on stdin.

set -euo pipefail

UTILS_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../../.." && pwd)"
# shellcheck source=../../../scripts/bump_check_lib.sh
source "$UTILS_DIR/scripts/bump_check_lib.sh"

if [[ ! -f About/About.xml ]]; then
    echo "Run this from the mod's repository root (no About/About.xml here)." >&2
    exit 4
fi

MARKER=".rimbridge_run"

# Code that draws UI or reacts to input, which unit tests don't cover; matched against changed lines.
UI_PATTERN='\b(Window|Dialog_\w+|ITab\w*|Gizmo\w*|Command_\w+|FloatMenu\w*|Widgets|Listing_Standard|Listing_\w+|Text\.(Anchor|Font|CalcSize|CalcHeight)|GUI\.|GUILayout|TooltipHandler|MainTabWindow\w*|Alert\w*|Letter\w*|DoWindowContents|DoSettingsWindowContents|OnGUI|DrawGUIOverlay|GetGizmos|GetFloatMenuOptions|Messages\.Message|Find\.WindowStack)\b'

case "${1:-}" in
    context)
        tag="$(bump_check_last_tag)"
        if [[ -n "$tag" ]]; then
            range="$tag..HEAD"
            echo "Last release: $tag ($(git log -1 --format=%cs "$tag"))"
        else
            range="HEAD"
            echo "No release tagged yet: everything in the repository is new."
        fi
        echo "Versions in About.xml: $(bump_check_supported_versions | tr '\n' ' ')"
        echo
        echo "== CHANGELOG.md, Unreleased =="
        "$UTILS_DIR/scripts/unreleased_changelog.sh" CHANGELOG.md
        echo
        echo "== Commits ($range) =="
        git log --no-merges --format='%h %s' "$range"
        echo
        echo "== Changed files ($range, plus uncommitted) =="
        if [[ -n "$tag" ]]; then
            files="$( { git diff --name-only "$tag" -- . ':(exclude).savedatafolder'; bump_check_untracked_files; } | sort -u)"
        else
            files="$(git ls-files | grep -v '^\.savedatafolder/' || true)"
        fi
        ui=() tests=() content=() other=()
        while IFS= read -r file; do
            [[ -n "$file" ]] || continue
            case "$file" in
                Source/*.Tests/*|TestPlans/*) tests+=("$file") ;;
                *.cs)
                    if [[ -n "$tag" ]] && git ls-files --error-unmatch -- "$file" >/dev/null 2>&1; then
                        changed_lines="$(git diff "$tag" -- "$file" | grep -E '^[+-]' | grep -vE '^(\+\+\+|---) ' || true)"
                    else
                        changed_lines="$(cat -- "$file" 2>/dev/null || true)"
                    fi
                    if grep -qE "$UI_PATTERN" <<<"$changed_lines"; then
                        ui+=("$file")
                    else
                        other+=("$file")
                    fi
                    ;;
                */Defs/*|*/Patches/*|*/Languages/*|*/Textures/*|*/Sounds/*|Defs/*|Patches/*|Languages/*|Textures/*|Sounds/*|About/*)
                    content+=("$file") ;;
                *) other+=("$file") ;;
            esac
        done <<<"$files"
        print_group() {
            local title="$1"
            shift
            echo "-- $title ($#)"
            [[ $# -gt 0 ]] && printf '   %s\n' "$@"
            return 0
        }
        print_group "Source whose changed lines touch UI or input (check in game)" "${ui[@]}"
        print_group "Defs, patches, translations, textures, sounds (check in game)" "${content[@]}"
        print_group "Other source and files" "${other[@]}"
        print_group "Tests" "${tests[@]}"
        echo
        echo "Show a file's change with: git diff ${tag:-<first commit>} -- <file>"
        ;;
    finish)
        report="$(cat)"
        if [[ -z "${report//[[:space:]]/}" ]]; then
            echo "Empty report on stdin; $MARKER not written." >&2
            exit 4
        fi
        fingerprint="$(bump_check_fingerprint)"
        {
            echo "fingerprint: $fingerprint"
            echo "date: $(date -Iseconds)"
            echo "since: $(bump_check_last_tag)"
            echo
            echo "$report"
        } >"$MARKER"
        echo "Wrote $MARKER."
        ;;
    *)
        sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'
        [[ "${1:-}" == -h || "${1:-}" == --help ]] && exit 0
        exit 4
        ;;
esac
