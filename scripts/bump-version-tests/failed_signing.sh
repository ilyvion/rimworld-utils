#!/usr/bin/env bash
# Tests that bump_version.sh undoes its changes when it can't sign the release.
#
# Usage: scripts/bump-version-tests/failed_signing.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# Runs a release that can't be signed. It signs with OpenPGP because git 2.43 creates an unsigned tag
# when signing with an SSH key fails.
bump_to_without_signing() {
    GIT_CONFIG_VALUE_3=openpgp GIT_CONFIG_KEY_4=gpg.program GIT_CONFIG_VALUE_4=false bump_to "$@"
}
# The last run failed and left the branch at $1 with the changes in `git status` $2.
undone_to() {
    exited 1 && logged "undone" && [ "$(git rev-parse HEAD)" = "$1" ] &&
        [ "$(git status --porcelain)" = "$2" ]
}

setup regular
before=$(git rev-parse HEAD)
bump_to_without_signing 1.1.0
undone_to "$before" "" && ! tagged 1.1.0
check "a tag that can't be signed leaves no release commit or changed files"
bump_to 1.1.0
exited 0 && tagged 1.1.0
check "the same release can be made once signing works"

setup prerelease
before=$(git rev-parse HEAD)
bump_to_without_signing 1.1.0-beta.1
undone_to "$before" "" && ! tagged 1.1.0-beta.1
check "both commits of a pre-release are undone"
bump_to 1.1.0-beta.1
exited 0 && tagged 1.1.0-beta.1
check "the same pre-release can be made once signing works"

setup commit
before=$(git rev-parse HEAD)
GIT_CONFIG_VALUE_0=true bump_to_without_signing 1.1.0
undone_to "$before" "" && ! tagged 1.1.0
check "a commit that can't be signed leaves no changed files"

setup other-changes
echo tracked >Source/Tracked.cs
git add . && git commit -qm "test: tracked"
echo staged >Source/Staged.cs
git add Source/Staged.cs
echo changed >Source/Tracked.cs
before=$(git rev-parse HEAD)
status=$(git status --porcelain)
bump_to_without_signing 1.1.0 --allow-staged --allow-dirty
undone_to "$before" "$status"
check "other staged and unstaged changes are kept as they were"

setup existing-tag
git tag v1.1.0
old=$(git rev-parse v1.1.0)
git commit -q --allow-empty -m "test: change"
bump_to_without_signing 1.1.0 --yes
exited 1 && [ "$(git rev-parse v1.1.0)" = "$old" ]
check "a tag that was to be overwritten is kept"
bump_to 1.1.0 --yes
exited 0 && [ "$(git rev-parse 'v1.1.0^{commit}')" = "$(git rev-parse HEAD)" ]
check "an existing tag is overwritten once signing works"

finish
