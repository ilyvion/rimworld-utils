#!/usr/bin/env bash
# Tests that bump_version.sh requires right filename and copyright headers in a mod that uses them.
#
# Usage: scripts/bump-version-tests/headers.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# Commits source files as the author whom update_headers.py writes the lines for.
commit_source() {
    git add Source
    git -c user.name='Alexander Krivács Schrøder' -c user.email=alexschrod@gmail.com commit -qm "test: source"
}

add_file() { printf '%s\n' "// $1.cs" "// Copyright (c) $2 Alexander Krivács Schrøder" '' 'class C;' >"Source/$1.cs"; }

year=$(date +%Y)

setup unused
echo 'class C;' >Source/Foo.cs
commit_source
bump_to 1.1.0 --skip-harmony-check
exited 0 && tagged 1.1.0
check "a mod without headers is released"

setup right
add_file Foo "$year"
commit_source
bump_to 1.1.0 --skip-harmony-check
exited 0 && tagged 1.1.0
check "a mod with right headers is released"

setup wrong
add_file Foo 2001
commit_source
bump_to 1.1.0 --skip-harmony-check
exited 1 && ! tagged 1.1.0 && clean && logged "Source/Foo.cs: copyright: 2001 -> $year" && logged "--skip-headers-check"
check "a wrong header stops the release, and is listed"
bump_to 1.1.0 --skip-harmony-check --dry-run
exited 1 && logged "Source/Foo.cs"
check "--dry-run finds it too"
bump_to 1.1.0 --skip-harmony-check --skip-headers-check
exited 0 && tagged 1.1.0
check "--skip-headers-check releases without the check"

setup missing
add_file Foo "$year"
add_file Bar "$year"
echo 'class C;' >Source/New.cs
commit_source
bump_to 1.1.0 --skip-harmony-check
exited 1 && ! tagged 1.1.0 && logged "Source/New.cs: added header"
check "a file without a header stops the release of a mod that uses them"

finish
