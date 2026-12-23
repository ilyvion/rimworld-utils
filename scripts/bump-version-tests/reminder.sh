#!/usr/bin/env bash
# Tests how bump_reminder.sh leaves reminders and bump_version.sh refuses to release while there are
# any.
#
# Usage: scripts/bump-version-tests/reminder.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

remind() { run scripts/bump_reminder.sh "$@"; }
bump() { bump_to 1.1.0 "$@"; }
released() { tagged 1.1.0; }

reminders=.git/bump-version-reminder

setup without
bump
exited 0 && released
check "a release without reminders goes through"

setup with
remind update the wiki
# shellcheck disable=SC2016
exited 0 && remind 'then $(touch executed) `x`' && exited 0
check "reminders are accepted with and without quotes"
# shellcheck disable=SC2016
[ "$(<"$reminders")" = $'- update the wiki\n- then $(touch executed) `x`' ] && clean
check "each reminder becomes one unchanged line, outside the working tree"
bump --yes --allow-dirty --allow-staged --skip-refs-check
exited 1 && logged "update the wiki" && logged "then \$(touch executed)" && logged "rm $reminders"
check "the release is refused, and shows the reminders and how to delete them"
! released && clean && [ -e "$reminders" ] && [ "$(git log -1 --format=%s)" = "test: change" ]
check "a refused release changes nothing"
rm "$reminders"
bump
exited 0 && released
check "the release goes through once the reminders are deleted"

setup elsewhere
cd Source || exit 1
run ../scripts/bump_reminder.sh from a subfolder
cd / || exit 1
run "$base/elsewhere/scripts/bump_reminder.sh" from outside
cd "$base/elsewhere" || exit 1
[ "$(<"$reminders")" = $'- from a subfolder\n- from outside' ]
check "reminders go to the mod whose scripts symlink is used, from any folder"

setup rejected
remind
exited 4 && remind " " && exited 4 && remind --list && exited 4 && [ ! -e "$reminders" ]
check "no text, blank text and unknown options are rejected"

finish
