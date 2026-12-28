#!/usr/bin/env bash
# Tests how bump_check_note.sh keeps notes for the in-game release check, rimbridge.sh shows them, and
# bump_version.sh deletes those that are checked.
#
# Usage: scripts/bump-version-tests/note.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

rimbridge=$src/../.claude/skills/bump-check-rimbridge/rimbridge.sh

note() { run scripts/bump_check_note.sh "$@"; }
context() { run "$rimbridge" context; }
fingerprint() { (source scripts/bump_check_lib.sh && bump_check_fingerprint); }

setup add
note list
exited 0 && logged "(none)"
check "there are no notes at first"
before=$(fingerprint)
# shellcheck disable=SC2016
note add 'Look for $(touch executed) `x`' && exited 0 && logged "note 1"
check "a note can be given as an argument"
printf 'First line\n\nchecked: yes\n' | scripts/bump_check_note.sh add >"$log" 2>&1
note list
# shellcheck disable=SC2016
exited 0 && logged 'Look for $(touch executed) `x`' && logged "Note 2 (" && logged "  First line" \
    && logged "  checked: yes" && ! logged ", checked)" && logged "at commit $(git rev-parse --short HEAD)"
check "a note keeps all its lines unchanged, and says when it was added"
clean && [ "$(fingerprint)" = "$before" ]
check "notes don't change the working tree or the fingerprint"

setup rejected
note add "  "
exited 4 && note add && exited 4 && note add two texts && exited 4 && note add --open && exited 4 \
    && note && exited 4 && note checked && exited 4 && note list --all && exited 4
check "blank notes, unknown commands and unknown options are rejected"
note add "One"
note checked 1 2
exited 4 && logged "no note 2" && note list && ! logged ", checked)"
check "an ID without a note is rejected, and nothing is changed"
note remove ../../config
exited 4 && [ -e .git/config ]
check "an ID that isn't a number is rejected"

setup states
for i in 1 2 3 4 5 6 7 8 9 10; do note add "Text $i"; done
note checked 2 && note checked 2 && note list
logged "Text 2" && [ "$(rg -c ', checked\)' "$log")" = 1 ] && rg -U -q 'Text 9\nNote 10 ' "$log"
check "a checked note is marked once, and the notes are in the order they were added"
note list --open
! logged "Text 2" && logged "Text 3"
check "--open leaves out the checked ones"
note reopen 2 && note list --open && logged "Text 2" && ! logged "checked:"
check "a checked note can be opened again"
note remove 3 && note add "New" && logged "note 11" && note list && ! logged "Text 3"
check "a removed note is gone, and its ID isn't used again while later ones exist"

setup worktree
git worktree add -q "$base/other" -b other
(cd "$base/other" && scripts/bump_check_note.sh add "From the worktree") >"$log" 2>&1
note list
logged "From the worktree"
check "a note from another worktree is found"
cd Source || exit 1
run ../scripts/bump_check_note.sh add "From a subfolder"
cd / || exit 1
run "$base/worktree/scripts/bump_check_note.sh" add "From outside"
cd "$base/worktree" || exit 1
note list
logged "From a subfolder" && logged "From outside"
check "notes go to the mod whose scripts symlink is used, from any folder"

setup context
context
exited 0 && logged "== Notes for this check ==" && logged "(none)"
check "a full check without notes says so"
note add "Seen before"
note add "Still to check"
note checked 1
context
exited 0 && logged "Mode: full" && logged "Seen before" && logged "Still to check"
check "a full check shows all notes, also the checked ones"
"$rimbridge" partial >"$log" 2>&1 <<<"- Problem: RR-001: wrong label"
note add "Added since"
context
exited 0 && logged "Mode: recheck" && ! logged "Seen before" && logged "Still to check" && logged "Added since"
check "a recheck shows the notes that aren't checked, also those added since"

setup release
note add "Seen"
note add "Not checked"
note checked 1
bump_to 1.1.0-beta.1
exited 0 && tagged 1.1.0-beta.1 && note list && logged "  Seen" && logged "Not checked"
check "a pre-release keeps all notes"
git commit -q --allow-empty -m "test: another change"
bump_to 1.1.0
exited 0 && tagged 1.1.0 && logged "1 note(s)"
check "a release says how many notes weren't checked"
note list
! logged "  Seen" && logged "Not checked"
check "a release deletes only the notes that are checked"

setup refused
note add "Seen"
note checked 1
touch untracked
bump_to 1.1.0
exited 1 && note list && logged "Seen"
check "a refused release keeps the notes"

finish
