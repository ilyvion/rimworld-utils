#!/usr/bin/env bash
# Tests that bump_version.sh releases nothing while the changelog has problems.
#
# Usage: scripts/bump-version-tests/changelog.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# Commits a changelog with these lines in the Unreleased section.
unreleased() {
    printf '%s\n' '## [Unreleased]' '' '### Added' '' "$@" '' \
        '[Unreleased]: https://github.com/test/mod/compare/v1.0.0...HEAD' >CHANGELOG.md
    git commit -qam "test: changelog"
}
not_released() { exited 1 && [ "$(git tag -l)" = v1.0.0 ] && clean; }

setup valid
unreleased "- An entry."
bump_to 1.1.0
exited 0 && tagged 1.1.0
check "a changelog without problems is released"

setup empty
printf '%s\n' '## [Unreleased]' '' \
    '[Unreleased]: https://github.com/test/mod/compare/v1.0.0...HEAD' >CHANGELOG.md
git commit -qam "test: changelog"
bump_to 1.1.0
not_released && logged "no entries"
check "an Unreleased section without entries stops the release"
bump_to 1.1.0-beta.1
not_released && logged "no entries"
check "it also stops a pre-release"
bump_to 1.1.0 --skip-changelog-check
exited 0 && tagged 1.1.0
check "--skip-changelog-check releases without entries"

setup date
unreleased "- An entry." "" "## [1.0.0] - 2025-02-30" "" "- Older."
bump_to 1.1.0
not_released && logged "2025-02-30"
check "a date that doesn't exist stops the release"
bump_to 1.1.0-beta.1
not_released && logged "2025-02-30"
check "it also stops a pre-release"
bump_to 1.1.0 --skip-changelog-check
exited 0 && tagged 1.1.0
check "--skip-changelog-check releases anyway"

setup size
unreleased "- $(printf 'word %.0s' {1..2000})"
bump_to 1.1.0
not_released && logged "over Steam's change note limit"
check "a change note over Steam's limit stops the release"
bump_to 1.1.0-beta.1
exited 0 && tagged 1.1.0-beta.1
check "a pre-release, which isn't uploaded to Steam, can be over the limit"

# The markup around the entry is 34 bytes, and the header '[h2]v1.1.0[/h2]' with its line breaks 17.
setup header
unreleased "- $(printf 'a%.0s' {1..7949})"
bump_to 1.1.0
not_released && logged "1 bytes over Steam's change note limit"
check "the version's header counts toward Steam's limit"
unreleased "- $(printf 'a%.0s' {1..7948})"
bump_to 1.1.0
exited 0 && tagged 1.1.0
check "a change note that fits exactly with its header is released"

setup quote
unreleased '- A "quoted" word.'
bump_to 1.1.0
not_released && logged "double quote"
check "a double quote, which fails the Steam upload, stops the release"

setup joined
unreleased "- An entry.- Another entry."
bump_to 1.1.0
not_released && logged "entries joined on one line"
check "entries joined on one line stop the release"

finish
