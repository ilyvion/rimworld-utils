#!/usr/bin/env bash
# Gathers what the in-game (GABS/RimBridge) release check has to look at, and records its result.
#
# Usage: rimbridge.sh [--mod <folder>] <command>
#
#   --mod <folder>     The mod. Only needed if the script isn't called through the mod's .claude/skills
#                      link, which otherwise decides it. The current folder never does.
#
#   context [--full]   Print what to check. "Mode: recheck" if .rimbridge_run_partial or .rimbridge_run
#                      records a check for this release: that record, and what changed since it.
#                      Otherwise, or with --full, "Mode: full": the CHANGELOG Unreleased section and
#                      what changed since the last release tag. Both print the notes that
#                      bump_check_note.sh keeps; a recheck leaves out those that are checked.
#   finish             Write .rimbridge_run from the report read on stdin: everything passed.
#                      Removes .rimbridge_run_partial.
#   partial            Write .rimbridge_run_partial from the report read on stdin: some things
#                      passed. Removes .rimbridge_run.
#   usage              Print what the calls to the game since the last context command cost, and
#                      which of them are costly. usage.py, next to this script, says how it counts.
#
# finish and partial write nothing and exit with 1 if usage lists costly steps and the report has no
# item that starts with "- Costly:".
#
# finish and partial also delete the check's own saves: BumpCheck-*.rws and .rws.old in
# .savedatafolder/<version>/Saves/. They keep those named in an open entry of RR.md, or in an item of
# the report that starts with "- Problem:" or "- Blocked:".

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

UTILS_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../../.." && pwd)"
# shellcheck source=../../../scripts/bump_check_lib.sh
source "$UTILS_DIR/scripts/bump_check_lib.sh"

mod="$(dirname "${BASH_SOURCE[0]}")/../../.."
if [[ "${1:-}" == --mod && $# -ge 2 ]]; then
    mod="$2"
    shift 2
fi
case "${1:-}" in
    context|finish|partial|usage) ;;
    *)
        sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"
        [[ "${1:-}" == -h || "${1:-}" == --help ]] && exit 0
        exit 4
        ;;
esac
enter_mod "$mod" "pass --mod <folder> before the command" .claude/skills/bump-check-rimbridge

USAGE="$UTILS_DIR/.claude/skills/bump-check-rimbridge/usage.py"
MARKER=".rimbridge_run"
PARTIAL="$BUMP_CHECK_PARTIAL_RIMBRIDGE"

# Code that draws UI or reacts to input, which unit tests don't cover; matched against changed lines.
UI_PATTERN='\b(Window|Dialog_\w+|ITab\w*|Gizmo\w*|Command_\w+|FloatMenu\w*|Widgets|Listing_Standard|Listing_\w+|Text\.(Anchor|Font|CalcSize|CalcHeight)|GUI\.|GUILayout|TooltipHandler|MainTabWindow\w*|Alert\w*|Letter\w*|DoWindowContents|DoSettingsWindowContents|OnGUI|DrawGUIOverlay|GetGizmos|GetFloatMenuOptions|Messages\.Message|Find\.WindowStack)\b'

print_group() {
    local title="$1"
    shift
    echo "-- $title ($#)"
    [[ $# -gt 0 ]] && printf '   %s\n' "$@"
    return 0
}

# Prints the files that differ between two trees, grouped by whether they need an in-game check.
print_changed_files() {
    local old="$1" new="$2" file files changed_lines markers
    local ui=() tests=() content=() other=()
    mapfile -t markers < <(release_marker_names)
    files="$(git diff --name-only --no-renames "$old" "$new" -- . \
        ':(exclude).savedatafolder' "${markers[@]/#/:(exclude)}")"
    while IFS= read -r file; do
        [[ -n "$file" ]] || continue
        case "$file" in
            Source/*.Tests/*|Source/*.UnitTests/*|Source/*.BridgeTools/*|TestPlans/*) tests+=("$file") ;;
            *.cs)
                changed_lines="$(git diff --no-renames "$old" "$new" -- "$file" | rg '^[+-]' | rg -v '^(\+\+\+|---) ' || true)"
                if rg -q "$UI_PATTERN" <<<"$changed_lines"; then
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
    print_group "Source whose changed lines touch UI or input (check in game)" "${ui[@]}"
    print_group "Defs, patches, translations, textures, sounds (check in game)" "${content[@]}"
    print_group "Other source and files" "${other[@]}"
    print_group "Tests and companion tools" "${tests[@]}"
}

# The file with the record of the last check. There is at most one of the two, except by hand.
RECORD="$PARTIAL"
[[ -f "$PARTIAL" ]] || RECORD="$MARKER"

# The value of a header line in the record.
record_field() {
    sed -n "/^\$/q; s/^$1: //p" "$RECORD"
}

# Writes the report on stdin to a file, below a header that identifies the code it is about.
write_record() {
    local file="$1" report costly fingerprint tree
    report="$(cat)"
    if [[ -z "${report//[[:space:]]/}" ]]; then
        echo "Empty report on stdin; $file not written." >&2
        exit 4
    fi
    # Without a transcript of the check, such as in a terminal, nobody can say what it cost.
    if costly="$("$USAGE" --costly 2>/dev/null)" && [[ -n "$costly" ]] \
        && ! rg -q '^- Costly:' <<<"$report"; then
        {
            echo "$file not written: these steps were costly, and the report has no '- Costly:' item that says what would replace them:"
            echo "$costly"
            echo "Run 'rimbridge.sh usage' for the sequences they are part of."
        } >&2
        exit 1
    fi
    fingerprint="$(bump_check_fingerprint)"
    tree="$(bump_check_tree)"
    {
        echo "fingerprint: $fingerprint"
        echo "date: $(date -Iseconds)"
        echo "since: $(bump_check_last_tag)"
        echo "commit: $(git rev-parse HEAD)"
        echo "tree: $tree"
        echo
        echo "$report"
    } >"$file"
    echo "Wrote $file."
}

# Deletes the saves that the check made, except those that the next round needs. $1: the record.
delete_check_saves() {
    local needed save name
    needed="$(sed '1,/^$/d' "$1" | awk '/^- /{open = /^- (Problem|Blocked):/} open')"
    if [[ -f RR.md ]]; then
        needed+=$'\n'"$(awk '/^##+ /{open = /^### / && !/^### *(✅|❌)/} open' RR.md)"
    fi
    for save in .savedatafolder/*/Saves/BumpCheck-*.rws{,.old}; do
        [[ -f "$save" ]] || continue
        name="${save##*/}"
        name="${name%.old}"
        name="${name%.rws}"
        if [[ "$needed" == *"$name"* ]]; then
            echo "Kept $save: an open problem or a blocked item names it."
        else
            rm -f -- "$save"
            echo "Deleted $save."
        fi
    done
}

print_recheck_context() {
    local tree commit base new
    tree="$(record_field tree)"
    commit="$(record_field commit)"
    echo "Mode: recheck (recorded $(record_field date))"
    echo
    echo "== $RECORD =="
    sed '1,/^$/d' "$RECORD"
    echo
    echo "== Notes for this check that aren't marked as checked =="
    bump_check_print_notes --open
    echo
    if git cat-file -e "$tree^{tree}" 2>/dev/null; then
        base="$tree"
    elif git cat-file -e "$commit^{commit}" 2>/dev/null; then
        base="$commit"
        echo "The files of the recorded check are gone from git, so the changes below are those since the commit it ran on. Some may have been there, uncommitted, during that check."
        echo
    else
        echo "Neither the files nor the commit of the recorded check are in git anymore, so what changed since is unknown. Run 'rimbridge.sh context --full'."
        return
    fi
    if git merge-base --is-ancestor "$commit" HEAD 2>/dev/null; then
        echo "== Commits since then =="
        git log --no-merges --format='%h %s' "$commit..HEAD"
        echo
    fi
    new="$(bump_check_tree)"
    echo "== Changed files since then, committed or not =="
    print_changed_files "$base" "$new"
    echo
    echo "Show a file's change with: git diff $base $new -- <file>"
}

print_full_context() {
    local tag base range new
    tag="$(bump_check_last_tag)"
    echo "Mode: full"
    if [[ -n "$tag" ]]; then
        base="$tag"
        range="$tag..HEAD"
        echo "Last release: $tag ($(git log -1 --format=%cs "$tag"))"
    else
        base="$(git hash-object -t tree /dev/null)"
        range="HEAD"
        echo "No release tagged yet: everything in the repository is new."
    fi
    echo "Versions in About.xml: $(bump_check_supported_versions | tr '\n' ' ')"
    echo
    echo "== CHANGELOG.md, Unreleased =="
    "$UTILS_DIR/scripts/unreleased_changelog.sh" CHANGELOG.md
    echo
    echo "== Notes for this check =="
    bump_check_print_notes
    echo
    echo "== Commits ($range) =="
    git log --no-merges --format='%h %s' "$range"
    echo
    new="$(bump_check_tree)"
    echo "== Changed files ($range, plus uncommitted) =="
    print_changed_files "$base" "$new"
    echo
    echo "Show a file's change with: git diff $base $new -- <file>"
}

case "${1:-}" in
    context)
        if [[ -f "$RECORD" && "${2:-}" != --full ]]; then
            if [[ -n "$(record_field tree)" && "$(record_field since)" == "$(bump_check_last_tag)" ]]; then
                print_recheck_context
                exit 0
            fi
            # A marker made by hand never has a record.
            [[ "$RECORD" == "$MARKER" ]] || echo "Ignoring $RECORD: it has no record of a check, or one for another release."
        fi
        print_full_context
        ;;
    finish)
        write_record "$MARKER"
        rm -f "$PARTIAL"
        delete_check_saves "$MARKER"
        ;;
    partial)
        write_record "$PARTIAL"
        rm -f "$MARKER"
        delete_check_saves "$PARTIAL"
        ;;
    usage)
        "$USAGE"
        ;;
esac
exit
}
