#!/usr/bin/env bash
# Tests that bump_version.sh --next releases the version that the changelog's sections call for, and
# that bump_version.sh asks before it releases another one.
#
# Usage: scripts/bump-version-tests/version_mismatch.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# Starts a scenario whose Unreleased section has an entry in each of the sections $2...
setup_sections() {
    setup "$1"
    local section
    {
        printf '%s\n' '## [Unreleased]' ''
        for section in "${@:2}"; do printf '%s\n' "### $section" '' '- An entry.' ''; done
        echo '[Unreleased]: https://github.com/test/mod/compare/v1.0.0...HEAD'
    } >CHANGELOG.md
    git commit -qam "test: changelog"
    before=$(git rev-parse HEAD)
}

# Runs bump_version.sh with the answer $1 to its first prompt.
answer() {
    # shellcheck disable=SC2016
    run bash -c 'echo "$1" | scripts/bump_version.sh "${@:2}" --skip-release-checks' _ "$@"
}
stopped() {
    exited 1 && logged "Aborting" && clean && [ "$(git rev-parse HEAD)" = "$before" ] &&
        [ "$(git tag -l)" = v1.0.0 ]
}

setup_sections patch Changed Fixed
bump_to 1.1.0
stopped && logged "(Changed, Fixed) calls for 1.0.1, not 1.1.0"
check "a minor version with only Changed and Fixed stops without an answer"
answer n 1.1.0
stopped
check "it stops when the answer is no"
bump_to 1.1.0 --yes
stopped && logged "--allow-version-mismatch"
check "--yes doesn't accept it, and the option that does is named"
bump_to 1.0.1
exited 0 && tagged 1.0.1 && ! logged "calls for"
check "the patch version is released without a question"

setup_sections answered Fixed
answer y 1.1.0
exited 0 && tagged 1.1.0
check "it is released when the answer is yes"

setup_sections allowed Fixed
bump_to 1.1.0 --allow-version-mismatch
exited 0 && tagged 1.1.0
check "--allow-version-mismatch releases it without a question"

for section in Added Dependencies Removed; do
    setup_sections "minor-$section" "$section" Fixed
    bump_to 1.0.1
    stopped && logged "($section, Fixed) calls for 1.1.0, not 1.0.1"
    check "a patch version with $section stops"
    bump_to 1.1.0
    exited 0 && tagged 1.1.0 && ! logged "calls for"
    check "the minor version is released without a question"
done

setup_sections skipped Added Fixed
bump_to 1.2.0
stopped && logged "calls for 1.1.0, not 1.2.0"
check "a skipped version stops"

setup_sections prerelease Fixed
bump_to 1.1.0-beta.1
exited 0 && tagged 1.1.0-beta.1 && ! logged "calls for"
check "a pre-release isn't checked"
bump_to 1.1.0
exited 1 && ! tagged 1.1.0 && logged "calls for 1.0.1, not 1.1.0"
check "a regular release after it is compared with the last regular release"

setup_sections first-release Fixed
git tag -d v1.0.0 >/dev/null
bump_to --next
exited 1 && logged "Can't choose the next version" && clean && [ -z "$(git tag -l)" ]
check "--next doesn't choose the version of a first release"
bump_to 1.5.0
exited 0 && tagged 1.5.0 && ! logged "calls for"
check "a first release isn't checked"

setup_sections next-patch Changed Fixed
bump_to --next
exited 0 && tagged 1.0.1 && logged "1.0.0 → 1.0.1" && ! logged "calls for"
check "--next releases the patch version with only Changed and Fixed"

setup_sections next-minor Added Fixed
bump_to 1.1.0-beta.1
bump_to --next
exited 0 && tagged 1.1.0
check "--next releases the minor version with Added, also after a pre-release"

setup_sections next-empty
bump_to --next
exited 1 && logged "Can't choose the next version" && clean && [ "$(git tag -l)" = v1.0.0 ]
check "--next stops when the Unreleased section has no headings"

# Checks that a mod whose last release is $1, with an Unreleased section named $2, is released as $3
# by --next, with the option $4 if given.
check_next() {
    setup_sections "next-$1-$2-$3" "$2"
    sed -i "s/1\.0\.0/$1/" About/About.xml Directory.Build.props CHANGELOG.md
    git commit -qam "test: version"
    git tag -d v1.0.0 >/dev/null
    git tag "v$1"
    git commit -q --allow-empty -m "test: change"
    bump_to --next "${@:4}"
    exited 0 && tagged "$3" && logged "$1 → $3"
    check "$1 with $2 becomes $3 with --next${4:+ $4}"
}
check_next 0.30.2 Fixed 0.30.3
check_next 0.30.2 Added 0.31.0
check_next 0.30.2 Changed 0.31.0 --major
check_next 1.2.3 Fixed 1.2.4
check_next 1.2.3 Added 1.3.0
check_next 1.2.3 Changed 2.0.0 --major

setup_sections major-and-version Fixed
bump_to 2.0.0 --major
exited 4 && logged "--major only works with --next" && clean && [ "$(git tag -l)" = v1.0.0 ]
check "--major without --next is a usage error"

setup_sections next-and-version Fixed
bump_to 1.0.1 --next
exited 4 && clean && [ "$(git tag -l)" = v1.0.0 ]
check "--next together with a version is a usage error"

finish
