#!/usr/bin/env bash
# Tests how the in-game release check's rimbridge.sh records finished and unfinished checks, and what
# it says to check after each.
#
# Usage: scripts/bump-version-tests/rimbridge.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

rimbridge=$src/../.claude/skills/bump-check-rimbridge/rimbridge.sh

context() { run "$rimbridge" context "$@"; }
record() {
    "$rimbridge" "$1" >"$log" 2>&1 <<<"$2"
    code=$?
}
fingerprint() { (source scripts/bump_check_lib.sh && bump_check_fingerprint); }

setup full
echo 'Widgets.Label(rect);' >Source/New.cs
context
exited 0 && logged "Mode: full" && logged "Last release: v1.0.0" && logged "Source/New.cs"
check "without a record, everything since the release is listed"

setup recheck
echo 'Widgets.Label(rect);' >Source/Checked.cs
before=$(fingerprint)
record partial "- Problem: RR-001: wrong label"
exited 0 && [ -e .rimbridge_run_partial ] && [ ! -e .rimbridge_run ] && [ "$(fingerprint)" = "$before" ]
check "an unfinished check is recorded, without changing the fingerprint"
context
exited 0 && logged "Mode: recheck" && logged "RR-001: wrong label" && ! logged "Source/Checked.cs"
check "files that were there during the recorded check, even uncommitted, aren't listed"
git add Source && git commit -qm "test: commit what was checked"
echo 'Widgets.Label(other);' >Source/Fixed.cs
context
logged "Source/Fixed.cs" && ! logged "Source/Checked.cs" && logged "test: commit what was checked"
check "only files changed since the recorded check are listed"
context --full
logged "Mode: full" && logged "Source/Checked.cs" && logged "Source/Fixed.cs"
check "--full lists everything since the release"
record finish "- OK: everything"
exited 0 && [ -e .rimbridge_run ] && [ ! -e .rimbridge_run_partial ]
check "a finished check replaces the record of the unfinished one"
context
exited 0 && logged "Mode: recheck" && logged "- OK: everything" && ! logged "Source/Fixed.cs"
check "after a finished check, nothing that it covered is listed"
echo 'Widgets.Label(third);' >Source/Later.cs
context
logged "Mode: recheck" && logged "Source/Later.cs" && ! logged "Source/Fixed.cs"
check "after a finished check, only files changed since are listed"
record partial "- Problem: RR-002: new"
[ ! -e .rimbridge_run ] && [ -e .rimbridge_run_partial ]
check "an unfinished check replaces the marker of an earlier finished one"

setup empty
record partial "  "
exited 4 && [ ! -e .rimbridge_run_partial ]
check "an empty report is rejected"
touch .rimbridge_run_partial
context
exited 0 && logged "Ignoring .rimbridge_run_partial" && logged "Mode: full"
check "a partial file without a record leads to a full check"
rm .rimbridge_run_partial
touch .rimbridge_run
context
exited 0 && logged "Mode: full"
check "a marker made by hand leads to a full check"

setup released
record partial "- Problem: RR-001: wrong label"
git tag v1.0.1
context
exited 0 && logged "Ignoring .rimbridge_run_partial" && logged "Mode: full"
check "a record from before the last release is ignored"

setup collected
record partial "- Problem: RR-001: wrong label"
sed -i 's/^tree: .*/tree: 0123456789012345678901234567890123456789/' .rimbridge_run_partial
echo 'Widgets.Label(rect);' >Source/New.cs
context
exited 0 && logged "Mode: recheck" && logged "gone from git" && logged "Source/New.cs"
check "without the recorded files, the changes since the recorded commit are listed"

setup gate
record partial "- Problem: RR-001: wrong label"
run scripts/bump_version.sh 1.1.0
exited 1 && logged "/bump-check-rimbridge" && ! logged "untracked files" && ! tagged 1.1.0
check "an unfinished check doesn't satisfy the release, nor count as an untracked file"
bump_to 1.1.0
exited 0 && tagged 1.1.0 && [ ! -e .rimbridge_run_partial ]
check "a release removes the record"

finish
