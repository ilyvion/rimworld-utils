#!/usr/bin/env bash
# Tests that bump_version.sh reminds of commits that may belong in .git-blame-ignore-revs, and releases anyway.
#
# Usage: scripts/bump-version-tests/blame_ignore.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

setup missing
echo 'class  C;' >Source/Foo.cs
git add Source
git commit -qm "feat: add Foo"
echo 'class C;' >Source/Foo.cs
git commit -qam "style: format Foo"
bump_to 1.1.0 --skip-harmony-check --dry-run
exited 0 && logged "Reminder: .git-blame-ignore-revs: 1 commit(s)"
check "--dry-run reminds of a commit that only changes whitespace"
bump_to 1.1.0 --skip-harmony-check
exited 0 && tagged 1.1.0 && logged "Reminder: .git-blame-ignore-revs: 1 commit(s)"
check "the reminder doesn't stop the release"

setup listed
echo 'class  C;' >Source/Foo.cs
git add Source
git commit -qm "feat: add Foo"
echo 'class C;' >Source/Foo.cs
git commit -qam "style: format Foo"
scripts/blame_ignore.py add HEAD "Formatting." >/dev/null
git add .git-blame-ignore-revs
git commit -qm "chore: list a commit"
bump_to 1.1.0 --skip-harmony-check
exited 0 && tagged 1.1.0 && ! logged "Reminder"
check "there is no reminder once the commit is listed"

finish
