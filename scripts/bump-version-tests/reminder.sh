#!/usr/bin/env bash
# Tests how bump_reminder.sh leaves reminders and bump_version.sh refuses to release while there are
# any. It uses throwaway repositories in a temporary directory, which is deleted after a run without
# failures.
#
# Usage: scripts/bump-version-tests/reminder.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
base=$(mktemp -d -t bump-version-tests.XXXXXX)
# The test commits are not signed, and the release tag is signed with a throwaway key.
ssh-keygen -q -t ed25519 -N '' -C test -f "$base/key" || exit 1
export GIT_CONFIG_COUNT=5
export GIT_CONFIG_KEY_0=commit.gpgsign GIT_CONFIG_VALUE_0=false
export GIT_CONFIG_KEY_1=user.name GIT_CONFIG_VALUE_1=test
export GIT_CONFIG_KEY_2=user.email GIT_CONFIG_VALUE_2=test@example.invalid
export GIT_CONFIG_KEY_3=gpg.format GIT_CONFIG_VALUE_3=ssh
export GIT_CONFIG_KEY_4=user.signingkey GIT_CONFIG_VALUE_4=$base/key.pub

# Starts a scenario in a new mod repository that is ready to be released as 1.1.0.
setup() {
    echo "## $1"
    log=$base/$1.log
    mkdir -p "$base/$1/About" "$base/$1/Source"
    cd "$base/$1" || exit 1
    ln -s "$src" scripts
    echo '<ModMetaData><modVersion>1.0.0</modVersion></ModMetaData>' >About/About.xml
    echo '<Project><VersionPrefix>1.0.0</VersionPrefix></Project>' >Directory.Build.props
    printf '%s\n' '## [Unreleased]' '' \
        '[Unreleased]: https://github.com/test/mod/compare/v1.0.0...HEAD' >CHANGELOG.md
    git init -q
    git remote add origin git@github.com:test/mod.git
    git add .
    git commit -qm "test: init"
    git tag v1.0.0
    git commit -q --allow-empty -m "test: change"
}

run() {
    "$@" >"$log" 2>&1 </dev/null
    code=$?
}
remind() { run scripts/bump_reminder.sh "$@"; }
bump() { run scripts/bump_version.sh 1.1.0 --skip-release-checks "$@"; }

# Conditions about the last run and the repository.
exited() { [ "$code" = "$1" ]; }
logged() { rg -q -F -- "$1" "$log"; }
released() { git rev-parse -q --verify refs/tags/v1.1.0 >/dev/null; }
clean() { [ -z "$(git status --porcelain)" ]; }

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        failed=1
    fi
}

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

if [ "$failed" = 0 ]; then
    cd / && rm -rf "$base"
else
    echo "Logs and repositories: $base"
fi
exit "$failed"
