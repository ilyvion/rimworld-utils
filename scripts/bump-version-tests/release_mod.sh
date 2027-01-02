#!/usr/bin/env bash
# Tests the release-mod skill's release.sh, and bump_version.sh --dry-run, with a copy of the scripts in a
# repository of its own, local remotes, and stand-ins for uv and gh, so nothing is read from Steam or
# started on GitHub.
#
# Usage: scripts/bump-version-tests/release_mod.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

utils=$base/utils
mkdir -p "$utils/.claude/skills" "$utils/.github/workflows" "$utils/AssetPackBaker/Waylith"
cp -R "$src" "$utils/scripts"
for skill in release-mod bump-check-full-suite bump-check-rimbridge; do
    cp -R "$src/../.claude/skills/$skill" "$utils/.claude/skills/"
done
cp "$src/../.github/workflows/release_mod.yml" "$utils/.github/workflows/"
cp "$src/../AssetPackBaker/Waylith/NOTICE.md" "$utils/AssetPackBaker/Waylith/"
# steam_markup.sh looks for it next to the folder of the real repository.
export STEAMDOWN_DIR=${STEAMDOWN_DIR:-$src/../../../steamdown}
src=$utils/scripts
release=.claude/skills/release-mod/release.sh

# Makes a bare repository, as the origin of the repository $1, and pushes main to it.
add_remote() {
    git init -q --bare --initial-branch=main "$1.remote"
    git -C "$1" branch -M main
    git -C "$1" remote remove origin 2>/dev/null
    git -C "$1" remote add origin "$1.remote"
    git -C "$1" push -q -u origin main
}
git -C "$utils" init -q
git -C "$utils" add . && git -C "$utils" commit -qm "test: init"
add_remote "$utils"

mkdir "$base/bin"
printf '%s\n' '#!/usr/bin/env bash' 'echo "uv $*"' >"$base/bin/uv"
# Run 2 is the release workflow's, whose status and conclusion are in RUN_RESULT.
cat >"$base/bin/gh" <<'STUB'
#!/usr/bin/env bash
case "$*" in
    "run list"*"--branch v1.1.0"*) echo "${RELEASE_RUN-2}" ;;
    "run view"*--json*) echo "${RUN_RESULT:-completed success}" ;;
    "run view"*--log-failed*) echo "the failed step" ;;
    "release view"*) echo https://example.invalid/v1.1.0 ;;
esac
STUB
# Stands in for GitHub: runs git's command on the remote repository of the mod in the current scenario.
cat >"$base/bin/ssh" <<'STUB'
#!/usr/bin/env bash
echo "$*" >>"$SSH_CALLS"
command="${!#}"
exec "${command%% *}" "$MOD_REMOTE"
STUB
chmod +x "$base/bin/"*
export GIT_SSH=$base/bin/ssh GIT_SSH_VARIANT=ssh SSH_CALLS=$base/ssh-calls
export PATH=$base/bin:$PATH POLL_SECONDS=0 STEAM_COMMON=$base/no-steam

# Starts a scenario with a mod that has a remote, and one unpushed commit. Its origin's address is that of
# a GitHub repository, which the stand-in for ssh replaces with the local one.
setup_mod() {
    setup "$1"
    echo '<ModMetaData><name>Test Mod</name><supportedVersions><li>1.7</li></supportedVersions><modVersion>1.0.0</modVersion></ModMetaData>' >About/About.xml
    echo '.*_run*' >.gitignore
    git add . && git commit -qm "test: pushed"
    add_remote "$PWD"
    export MOD_REMOTE=$PWD.remote
    git remote set-url origin git@github.com:test/mod.git
    git push -q origin v1.0.0
    git fetch -q
    # Without the key, GitHub is read through HTTPS.
    git config "url.$MOD_REMOTE.insteadOf" https://github.com/test/mod.git
    : >"$SSH_CALLS"
    git commit -q --allow-empty -m "fix: unpushed"
}
on_remote() { [ -n "$(git ls-remote origin "$1")" ]; }

setup_mod ready
run "$release" prepare
exited 0 && ! logged PROBLEM && logged "Version: 1.1.0" && logged "Release command: scripts/bump_version.sh --next" &&
    logged "Dry run: all checks passed" && logged "Test Mod Updated"
check "a mod that is ready has no problems, and the version is the one that the changelog calls for"
logged "fix: unpushed" && ! logged "test: pushed"
check "the unpushed commits are listed"
clean && ! tagged 1.1.0
check "nothing is changed"
[ ! -s "$SSH_CALLS" ]
check "the SSH key, which needs the user's touch, isn't used"
run "$release" prepare 2.0.0
exited 1 && logged "PROBLEM: bump_version.sh would stop." && logged "calls for 1.1.0, not 2.0.0"
check "a version that the changelog doesn't call for is a problem"
run "$release" prepare 2.0.0 --allow-version-mismatch
exited 0 && logged "Release command: scripts/bump_version.sh 2.0.0 --allow-version-mismatch"
check "options are passed on to bump_version.sh, and shown in the release command"
run "$release" prepare 1.1.0-beta.1
exited 0 && ! logged "release_preflight.sh"
check "a pre-release isn't rehearsed for Steam and Discord"
run "$release" prepare 1.1.0 1.2.0
exited 4
check "two versions are a usage error"

git commit -q --allow-empty -m "feat(ui)!: break something"
run "$release" prepare
exited 0 && logged "call for --major" && logged "feat(ui)!: break something"
check "a commit marked as a breaking change is pointed out"
sed -i 's/1\.0\.0/1.0.0 /' About/About.xml
run "$release" prepare
exited 1 && logged "PROBLEM: bump_version.sh would stop."
check "uncommitted changes are a problem"

setup_mod behind
git push -q origin HEAD
git reset -q --hard HEAD~1
git commit -q --allow-empty -m "fix: other"
run "$release" prepare
exited 1 && logged "PROBLEM: origin/main has 1 commit(s)"
check "a branch that is behind origin is a problem"
git switch -q -c feature
run "$release" prepare
exited 1 && logged "PROBLEM: The current branch is 'feature'"
check "another branch than main is a problem"

setup_mod utils_unpushed
git -C "$utils" commit -q --allow-empty -m "test: unpushed"
run "$release" prepare
exited 1 && logged "PROBLEM: rimworld-utils has 1 unpushed commit(s)"
check "unpushed commits in rimworld-utils are a problem"
git -C "$utils" push -q

setup_mod dry_run
run scripts/bump_version.sh 1.1.0 --dry-run
exited 1 && logged ".rimbridge_run  →" && clean && ! tagged 1.1.0
check "a dry run checks the markers"
bump_to 1.1.0 --dry-run
exited 0 && logged "Dry run: all checks passed" && clean && ! tagged 1.1.0
check "a dry run that passes changes nothing"

setup_mod checks
fingerprint() { (source scripts/bump_check_lib.sh && bump_check_fingerprint); }
run "$release" checks
exited 1 && logged ".full_suite: not required" && logged ".rimbridge_run: missing" &&
    logged "skill: $PWD/.claude/skills/bump-check-rimbridge/SKILL.md" && logged "model: " && logged "effort: "
check "a missing marker is shown with its skill, model and effort"
.claude/skills/bump-check-rimbridge/rimbridge.sh partial <<<"- Problem: RR-001" >/dev/null
run "$release" checks
exited 1 && logged ".rimbridge_run: missing" && logged "an earlier check found problems"
check "an unfinished in-game check is pointed out"
.claude/skills/bump-check-rimbridge/rimbridge.sh finish <<<"- Costly: 40 clicks: a tool
  that opens the menu
- OK: everything" >/dev/null
run "$release" checks
exited 0 && logged ".rimbridge_run: done"
check "it passes when every required marker is there"
logged "- Costly: 40 clicks: a tool" && logged "that opens the menu" && ! logged "- OK: everything"
check "the in-game check's costly steps are shown"
mkdir -p Source/Mod.BridgeTools Source/Mod/Mod.BridgeTools
echo 'class Tool;' >Source/Mod.BridgeTools/Tool.cs
run "$release" checks
exited 0 && logged ".rimbridge_run: done"
check "a companion tool added after the in-game check keeps its marker"
mkdir -p Source/Mod.BridgeTools.{Tests,UnitTests}
echo 'class InGameToolTests;' >Source/Mod.BridgeTools.Tests/InGameToolTests.cs
echo 'class UnitToolTests;' >Source/Mod.BridgeTools.UnitTests/UnitToolTests.cs
run "$release" checks
exited 0 && logged ".rimbridge_run: done"
check "tests of a companion tool added after the in-game check keep its marker"
echo 'class New;' | tee Source/New.cs >Source/Mod/Mod.BridgeTools/Nested.cs
echo 'Text.' >NOTES.md
run "$release" checks
exited 1 && logged ".rimbridge_run: stale" && logged "Source/New.cs" && logged "Nested.cs" \
    && ! logged "NOTES.md" && ! logged "Tool.cs" && ! logged "ToolTests.cs"
check "a stale marker is shown with the files that count and changed since"

setup_mod pushed
git clone -q --bare "$utils.remote" ../pushed.wiki.remote
git clone -q ../pushed.wiki.remote ../pushed.wiki 2>/dev/null
git -C ../pushed.wiki commit -q --allow-empty -m "test: unpushed"
git tag -m other other
run "$release" push 1.1.0
exited 1 && logged "no tag v1.1.0" && ! on_remote refs/tags/v1.1.0
check "a version that wasn't released can't be pushed"
bump_to 1.1.0
run "$release" prepare
exited 3 && logged "v1.1.0 is tagged but not pushed"
check "a release that isn't pushed yet has to be finished first"
run "$release" push 1.1.0
exited 0 && on_remote refs/tags/v1.1.0 && ! on_remote refs/tags/other &&
    [ "$(git ls-remote origin refs/heads/main | cut -f1)" = "$(git rev-parse HEAD)" ]
check "the branch and the version's tag are pushed, and no other tag"
[ "$(git -C ../pushed.wiki rev-list --count '@{u}..HEAD')" = 0 ]
check "the wiki is pushed with a regular release"
git commit -q --allow-empty -m "test: next"
run "$release" prepare
! exited 3
check "a pushed release doesn't have to be finished"

setup_mod prerelease
git clone -q ../pushed.wiki.remote ../prerelease.wiki 2>/dev/null
git -C ../prerelease.wiki commit -q --allow-empty -m "test: unpushed"
bump_to 1.1.0-beta.1
run "$release" push 1.1.0-beta.1
exited 0 && on_remote refs/tags/v1.1.0-beta.1 &&
    [ "$(git -C ../prerelease.wiki rev-list --count '@{u}..HEAD')" = 1 ]
check "a pre-release is pushed without the wiki"

setup_mod watched
echo 123 >About/PublishedFileId.txt
run "$release" watch 1.1.0
exited 0 && logged "https://example.invalid/v1.1.0" && logged "filedetails/?id=123"
check "a finished release workflow is shown with the release's and the item's pages"
RUN_RESULT="completed failure" run "$release" watch 1.1.0
exited 1 && logged "the failed step"
check "a failed release workflow is shown with its log"
RUN_RESULT="in_progress " run "$release" watch 1.1.0
exited 2
check "a workflow that goes on has its own exit code"
RELEASE_RUN='' run "$release" watch 1.1.0
exited 1 && logged "no run of release.yml"
check "a release without a workflow run is a problem"

run "$release" publish
exited 4
check "an unknown command is a usage error"

# The mod is the one whose link is used, or that --mod names, and never the one in the current folder.
setup_mod chosen
chosen=$PWD
echo "NOTE FOR CHOSEN" | scripts/bump_check_note.sh add >/dev/null
sed -i 's/<li>1.7/<li>1.5<\/li>&/' About/About.xml
setup_mod current
for call in "../chosen/.claude/skills" "$utils/.claude/skills --mod ../chosen"; do
    read -r skills options <<<"$call"
    # shellcheck disable=SC2086
    run "$skills/bump-check-rimbridge/rimbridge.sh" $options context
    exited 0 && logged "NOTE FOR CHOSEN"
    check "rimbridge.sh works on the chosen mod: $call"
    # shellcheck disable=SC2086
    run "$skills/release-mod/release.sh" $options checks
    exited 1 && logged ".full_suite: missing" && logged "skill: $chosen/.claude/skills/"
    check "release.sh works on the chosen mod: $call"
    # shellcheck disable=SC2086
    run "$skills/bump-check-full-suite/full_suite.sh" $options plan
    exited 0 && logged "run 1.5 smoke"
    check "full_suite.sh works on the chosen mod: $call"
    # The command as printed, from any folder.
    command=$(sed -n 's/^  \(.*\) run 1\.5 smoke$/\1/p' "$log")
    # shellcheck disable=SC2086
    cd / && run $command skip 1.5 smoke "test"
    exited 0 && [ -f "$chosen/.savedatafolder/bump-check-full-suite.state" ]
    check "the command that full_suite.sh prints works from another folder: $call"
    rm -f "$chosen/.savedatafolder/bump-check-full-suite.state"
    cd "$base/current" || exit 1
done
for script in "release-mod/release.sh checks" "bump-check-rimbridge/rimbridge.sh finish" \
    "bump-check-full-suite/full_suite.sh reset"; do
    # shellcheck disable=SC2086
    run "$utils/.claude/skills/"$script
    exited 4 && logged "--mod <folder>" && [ ! -e .rimbridge_run ]
    check "called by its path in rimworld-utils, it doesn't take the current folder: $script"
done

finish
