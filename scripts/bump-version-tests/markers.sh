#!/usr/bin/env bash
# Tests that every release marker in the BUMP_CHECK_MARKERS table is left out of what the release checks
# look at, with a copy of the scripts whose table has one more marker.
#
# Usage: scripts/bump-version-tests/markers.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

utils=$base/utils
mkdir -p "$utils/.claude/skills"
cp -R "$src" "$utils/scripts"
cp -R "$src/../.claude/skills/bump-check-rimbridge" "$utils/.claude/skills/"
sed -i 's/^declare -A BUMP_CHECK_MARKERS=(/&\n    [.new_gate]=bump-check-new/' "$utils"/scripts/*lib.sh
src=$utils/scripts
rimbridge=$utils/.claude/skills/bump-check-rimbridge/rimbridge.sh

fingerprint() { (source scripts/bump_check_lib.sh && bump_check_fingerprint); }
untracked() { (source scripts/bump_check_lib.sh && bump_check_untracked_files); }
markers=(.full_suite .rimbridge_run .rimbridge_run_partial .new_gate)

setup markers
before=$(fingerprint)
touch "${markers[@]}"
[ "$(untracked)" = "" ]
check "markers don't count as untracked files"
[ -n "$before" ] && [ "$(fingerprint)" = "$before" ]
check "markers don't change the fingerprint"
rm .rimbridge_run_partial
run "$rimbridge" context
exited 0 && ! logged .full_suite && ! logged .rimbridge_run && ! logged .new_gate
check "markers aren't listed as changed files"

setup similar-names
before=$(fingerprint)
touch xfull_suite .full_suite2 Source/.full_suite
[ "$(untracked | sort | xargs)" = ".full_suite2 Source/.full_suite xfull_suite" ]
check "files with similar names count as untracked files"
[ "$(fingerprint)" != "$before" ]
check "files with similar names change the fingerprint"

setup gate
touch .full_suite .rimbridge_run
run scripts/bump_version.sh 1.1.0 --skip-changelog-check
exited 1 && logged ".new_gate  →  /bump-check-new" && ! logged ".full_suite  →"
check "a release needs every marker in the table"

finish
