#!/usr/bin/env bash
# Keeps notes for the mod's next in-game release check (the bump-check-rimbridge skill), about what
# its changelog, commits and diff don't show. The check reads them with rimbridge.sh context. They are
# files inside the .git directory, shared by all worktrees. The script finds the project from its own
# path, so it must be called through the project's scripts symlink (scripts/bump_check_note.sh).
#
# Usage: scripts/bump_check_note.sh add [TEXT]     Add a note. Without TEXT, it is read from stdin.
#        scripts/bump_check_note.sh list [--open]  Print the notes. --open leaves out the checked ones.
#        scripts/bump_check_note.sh checked ID...  Mark notes as checked and found working.
#        scripts/bump_check_note.sh reopen ID...   Undo checked.
#        scripts/bump_check_note.sh remove ID...   Delete notes that no longer apply.
#
# After a regular release, bump_version.sh deletes the notes that are checked. The others stay for the
# next release.
#
# Exit codes:
#   0  success
#   4  usage error, or an ID without a note; nothing changed
#
# Tests: scripts/bump-version-tests/note.sh

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"

usage() { sed -n '2,18p' "$SCRIPT" | sed 's/^# \{0,1\}//'; }
usage_error() {
    echo "$1" >&2
    usage >&2
    exit 4
}

# shellcheck source=scripts/bump_check_lib.sh
source "$(dirname "$(readlink -f "$SCRIPT")")/bump_check_lib.sh"

command="${1:-}"
[[ $# -gt 0 ]] && shift
case "$command" in
    -h|--help) usage; exit 0 ;;
    add)
        [[ $# -le 1 ]] || usage_error "Expected one text; put quotes around it."
        [[ "${1:-}" != -* ]] || usage_error "Unknown option: $1"
        if [[ $# -eq 1 ]]; then text="$1"; else text="$(cat)"; fi
        [[ -n "${text//[[:space:]]/}" ]] || usage_error "The note is empty."
        ;;
    list)
        [[ $# -eq 0 || ($# -eq 1 && "$1" == --open) ]] || usage_error "Unknown arguments: $*"
        ;;
    checked|reopen|remove)
        [[ $# -gt 0 ]] || usage_error "Which note? Give its ID."
        ;;
    *) usage_error "Unknown command: $command" ;;
esac

cd "$(dirname "$SCRIPT")/.."
notes_dir="$(bump_check_notes_dir)"

case "$command" in
    add)
        mkdir -p "$notes_dir"
        id=1
        for file in "$notes_dir"/*.md; do
            [[ -e "$file" ]] || continue
            number="$(basename "$file" .md)"
            if ((number >= id)); then id=$((number + 1)); fi
        done
        # With noclobber, creating the file fails if another session just took the ID.
        until (
            set -o noclobber
            printf 'date: %s\ncommit: %s\n\n%s\n' \
                "$(date +%Y-%m-%d)" "$(git rev-parse --short HEAD)" "$text" >"$notes_dir/$id.md"
        ) 2>/dev/null; do
            [[ -e "$notes_dir/$id.md" ]] || { echo "Can't write to $notes_dir." >&2; exit 1; }
            id=$((id + 1))
        done
        echo "Added note $id for the next in-game release check of $(basename "$PWD")."
        ;;
    list)
        bump_check_print_notes "$@"
        ;;
    *)
        for id in "$@"; do
            if [[ ! "$id" =~ ^[0-9]+$ || ! -e "$notes_dir/$id.md" ]]; then
                echo "There is no note $id. Nothing changed." >&2
                exit 4
            fi
        done
        for id in "$@"; do
            file="$notes_dir/$id.md"
            case "$command" in
                checked) bump_check_note_is_checked "$file" || sed -i '1i checked: yes' "$file" ;;
                reopen) if bump_check_note_is_checked "$file"; then sed -i 1d "$file"; fi ;;
                remove) rm "$file" ;;
            esac
        done
        echo "$command: note $*"
        ;;
esac
exit
}
