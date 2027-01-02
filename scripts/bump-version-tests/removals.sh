#!/usr/bin/env bash
# Tests that bump_version.sh doesn't release a version with members that their [Obsolete] message
# says are gone by then.
#
# Usage: scripts/bump-version-tests/removals.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# Commits a source file with a member that is to be removed in the version $1.
add_member() {
    printf '%s\n' '    [Obsolete(' '        "Use the other one. "' \
        "            + \"Will be removed in $1.\"" '    )]' >"Source/Member-$1.cs"
    git add Source
    git commit -qm "test: member"
}

# Starts a scenario with a mod that has a member to be removed in the version $2.
setup_member() {
    setup "$1"
    add_member "$2"
    before=$(git rev-parse HEAD)
}

stopped() {
    exited 1 && logged "Aborting" && clean && [ "$(git rev-parse HEAD)" = "$before" ] &&
        [ "$(git tag -l)" = v1.0.0 ]
}

setup_member due 1.1.0
bump_to 1.1.0
stopped && logged "Source/Member-1.1.0.cs:3:"
check "a member due in the new version stops the release, and is listed"
bump_to 1.1.0-beta.1
stopped
check "it stops a pre-release of that version"
bump_to 1.2.0
stopped
check "it stops a later minor version"
bump_to 2.0.0
stopped
check "it stops a later major version"
bump_to 1.0.1 --allow-version-mismatch
exited 0 && tagged 1.0.1
check "it doesn't stop an earlier version"

setup_member later 1.10.0
add_member 2.0.0
bump_to 1.9.0 --allow-version-mismatch
exited 0 && tagged 1.9.0
check "versions are compared as numbers, and later removals are left out"
git commit -q --allow-empty -m "test: change"
bump_to 1.10.0
exited 1 && ! tagged 1.10.0 && logged "Member-1.10.0.cs" && ! logged "Member-2.0.0.cs"
check "only the members that are due are listed"

setup comment
echo '// A message ends with: Will be removed in 1.1.0.' >Source/Comment.cs
git add Source
git commit -qm "test: comment"
bump_to 1.1.0
exited 0 && tagged 1.1.0
check "text that isn't the end of a string doesn't count"

setup_member staged 1.1.0
git rm -q --cached Source/Member-1.1.0.cs
bump_to 1.1.0 --allow-staged --allow-dirty
exited 0 && tagged 1.1.0
check "a member whose removal is staged for the release doesn't count"

# Commits a project file with the line $1 in it.
add_project() {
    printf '%s\n' '<Project>' "    $1" '</Project>' >Source/Mod.csproj
    git add Source
    git commit -qm "test: project"
    before=$(git rev-parse HEAD)
}

setup_member on-hold 1.1.0
# shellcheck disable=SC2016 # an MSBuild property
add_project '<NoWarn>$(NoWarn);LAB0005</NoWarn>'
bump_to 1.1.0 --skip-harmony-check --skip-patch-check
exited 0 && tagged 1.1.0 && logged "Removals are on hold" && logged "Source/Member-1.1.0.cs:3:"
check "a project that turns LAB0005 off puts removals on hold, and the due members are listed"

setup_member not-on-hold 1.1.0
add_project '<!-- LAB0005 reports due removals --><NoWarn>CS1591</NoWarn>'
bump_to 1.1.0 --skip-harmony-check --skip-patch-check
stopped && logged "Remove the members first"
check "LAB0005 outside of NoWarn doesn't put removals on hold"
# shellcheck disable=SC2016 # an MSBuild property
add_project '<!-- <NoWarn>$(NoWarn);LAB0005</NoWarn> -->'
bump_to 1.1.0 --skip-harmony-check --skip-patch-check
stopped && logged "Remove the members first"
check "a NoWarn in a comment doesn't put removals on hold"

finish
