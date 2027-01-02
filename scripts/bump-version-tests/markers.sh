#!/usr/bin/env bash
# Tests what the fingerprint of the release checks covers. That every release marker in the
# BUMP_CHECK_MARKERS table is left out of it is tested with a copy of the scripts whose table has one more.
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
rimbridge=.claude/skills/bump-check-rimbridge/rimbridge.sh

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

setup exclusions
mkdir -p .savedatafolder/1.7/Config docs About/sub
echo old | tee .savedatafolder/1.7/Config/Prefs.xml README.md docs/guide.md About/SteamDescription.txt >/dev/null
git add . && git commit -qm "test: documentation"
before=$(fingerprint)
echo new | tee .savedatafolder/1.7/Config/Prefs.xml .savedatafolder/new README.md docs/guide.md docs/new.md \
    About/SteamDescription.txt About/sub/SteamDescription.txt SteamDescription.txt >/dev/null
[ -n "$before" ] && [ "$(fingerprint)" = "$before" ]
check "documentation and .savedatafolder don't change the fingerprint"
git add . && git commit -qm "test: more documentation"
[ "$(fingerprint)" = "$before" ]
check "committing them doesn't change the fingerprint"
mkdir -p Source/Mod.BridgeTools/Sub Source/Mod.Tests
echo '<Compile Include="..\Mod.BridgeTools\Used.cs" />' >Source/Mod.Tests/Mod.Tests.csproj
echo old | tee Source/Mod.BridgeTools/{Used.cs,Mod.BridgeTools.csproj} >/dev/null
git add . && git commit -qm "test: companion tools"
before=$(fingerprint)
echo new | tee Source/Mod.BridgeTools/{Used.cs,New.cs,Sub/New.cs,Mod.BridgeTools.csproj} >/dev/null
[ -n "$before" ] && [ "$(fingerprint)" = "$before" ]
check "companion tools don't change the fingerprint, also when a test project compiles them"
mkdir -p Source/Mod.BridgeTools.{Tests,UnitTests}/Sub
echo new | tee Source/Mod.BridgeTools.{Tests,UnitTests}/{Mod.csproj,New.cs,Sub/New.cs} >/dev/null
[ "$(fingerprint)" = "$before" ]
check "the companion tools' own test projects don't change the fingerprint"
for file in Source/A.cs About/About.xml Source/SteamDescription.txt.cs Source/notes.md.txt \
    Source/.savedatafolder/file OldSteamDescription.txt .savedatafolder2 Source/Mod.BridgeTools.cs \
    Source/Mod.BridgeTools.Tests.cs Source/Mod.BridgeTools.Other/A.cs Source/Mod.Tests/A.cs \
    Source/Mod.UnitTests/A.cs Source/Mod/Mod.BridgeTools/A.cs Source/Mod/Mod.BridgeTools.Tests/A.cs \
    1.7/BridgeTools/A.xml; do
    before=$(fingerprint)
    mkdir -p "$(dirname "$file")"
    echo new >>"$file"
    [ -n "$before" ] && [ "$(fingerprint)" != "$before" ]
    check "$file changes the fingerprint"
done
before=$(fingerprint)
git add . && git commit -qm "test: other files"
[ "$(fingerprint)" = "$before" ]
check "committing them doesn't change it again"
rm Source/A.cs
[ "$(fingerprint)" != "$before" ]
check "deleting a file changes the fingerprint"

setup gate
touch .full_suite .rimbridge_run
run scripts/bump_version.sh 1.1.0 --skip-changelog-check
exited 1 && logged ".new_gate  →  /bump-check-new" && ! logged ".full_suite  →"
check "a release needs every marker in the table"

finish
