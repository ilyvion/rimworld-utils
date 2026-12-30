#!/usr/bin/env bash
# Tests that bump_version.sh prints its usage on request and doesn't release a version twice.
#
# Usage: scripts/bump-version-tests/version_argument.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# The last run stopped without changing, committing or tagging anything since the commit $1.
nothing_released_since() {
    exited 1 && clean && [ "$(git rev-parse HEAD)" = "$1" ] && ! tagged 1.1.0
}

setup help
for option in -h --help; do
    run scripts/bump_version.sh "$option"
    exited 0 && logged "Usage: scripts/bump_version.sh <new-version>" &&
        logged "--skip-release-checks" && ! logged "set -euo" && clean && [ "$(git tag -l)" = v1.0.0 ]
    check "$option prints the usage and releases nothing"
done

setup released
bump_to 1.1.0
git tag -d v1.1.0 >/dev/null
released=$(git rev-parse HEAD)
bump_to 1.1.0
nothing_released_since "$released" && logged "already 1.1.0"
check "the version the mod already has isn't released again"

setup in-changelog
printf '%s\n' '## [Unreleased]' '' '## [1.1.0] - 2025-02-01' '' '- An entry.' '' \
    '[Unreleased]: https://github.com/test/mod/compare/v1.0.0...HEAD' >CHANGELOG.md
git commit -qam "test: changelog"
before=$(git rev-parse HEAD)
bump_to 1.1.0
nothing_released_since "$before" && logged "CHANGELOG.md already has a section for 1.1.0"
check "a version with a changelog section isn't released"

setup first-release
git tag -d v1.0.0 >/dev/null
bump_to 1.0.0
exited 0 && tagged 1.0.0 && [ "$(rg -c '^## \[1\.0\.0\]' CHANGELOG.md)" = 1 ]
check "a mod's first release can have the version the mod already has"

setup same-prerelease
bump_to 1.1.0-beta.1
git tag -d v1.1.0-beta.1 >/dev/null
bump_to 1.1.0-beta.1
exited 1 && logged "already 1.1.0-beta.1" && ! tagged 1.1.0-beta.1 && clean
check "the pre-release version the mod already has isn't released again"

setup other
other=$PWD
setup elsewhere
before=$(git rev-parse HEAD)
run ../other/scripts/bump_version.sh 1.1.0 --skip-release-checks
exited 0 && git -C "$other" rev-parse -q --verify refs/tags/v1.1.0 >/dev/null &&
    [ "$(git rev-parse HEAD)" = "$before" ] && ! tagged 1.1.0 && clean
check "the mod whose link is used is released, not the one in the current folder"
run "$src/bump_version.sh" 1.1.0 --skip-release-checks
exited 4 && logged "<mod>/scripts/bump_version.sh" && [ "$(git rev-parse HEAD)" = "$before" ] && ! tagged 1.1.0
check "called by its own path, it releases nothing"

finish
