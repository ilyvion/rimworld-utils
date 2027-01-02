# shellcheck shell=bash
# Shared by the tests in this folder, which source it. It provides throwaway mod repositories in a
# temporary directory, which finish deletes after a run without failures.
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder "bump-version-tests.$(basename "$0" .sh)") || exit 1
# The test commits are not signed, and the release tag is signed with a throwaway key.
ssh-keygen -q -t ed25519 -N '' -C test -f "$base/key" || exit 1
# The user's git config can rewrite GitHub's addresses.
export GIT_CONFIG_GLOBAL=/dev/null
export GIT_CONFIG_COUNT=5
export GIT_CONFIG_KEY_0=commit.gpgsign GIT_CONFIG_VALUE_0=false
export GIT_CONFIG_KEY_1=user.name GIT_CONFIG_VALUE_1=test
export GIT_CONFIG_KEY_2=user.email GIT_CONFIG_VALUE_2=test@example.invalid
export GIT_CONFIG_KEY_3=gpg.format GIT_CONFIG_VALUE_3=ssh
export GIT_CONFIG_KEY_4=user.signingkey GIT_CONFIG_VALUE_4=$base/key.pub
# The in-game check's transcript is looked for in the Claude Code session that runs the tests.
unset CLAUDE_CODE_SESSION_ID

# Starts a scenario in a new mod repository that is ready to be released as 1.1.0.
setup() {
    echo "## $1"
    log=$base/$1.log
    mkdir -p "$base/$1/About" "$base/$1/Source" "$base/$1/.claude"
    cd "$base/$1" || exit 1
    ln -s "$src" scripts
    ln -s "$(dirname "$src")/.claude/skills" .claude/skills
    echo '<ModMetaData><modVersion>1.0.0</modVersion></ModMetaData>' >About/About.xml
    echo '<Project><VersionPrefix>1.0.0</VersionPrefix></Project>' >Directory.Build.props
    printf '%s\n' '## [Unreleased]' '' '### Added' '' '- An entry.' '' \
        '[Unreleased]: https://github.com/test/mod/compare/v1.0.0...HEAD' >CHANGELOG.md
    git init -q
    git remote add origin git@github.com:test/mod.git
    git add .
    git commit -qm "test: init"
    git tag v1.0.0
    git commit -q --allow-empty -m "test: change"
}

run() {
    "$@" >"$log" 2>&1 </dev/null
    code=$?
}
bump_to() { run scripts/bump_version.sh "$1" --skip-release-checks "${@:2}"; }

# Conditions about the last run and the repository.
exited() { [ "$code" = "$1" ]; }
logged() { rg -q -F -- "$1" "$log"; }
tagged() { git rev-parse -q --verify "refs/tags/v$1" >/dev/null; }
clean() { [ -z "$(git status --porcelain)" ]; }

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        failed=1
    fi
}

finish() {
    if [ "$failed" = 0 ]; then
        cd / && rm -rf "$base"
    else
        echo "Logs and repositories: $base"
    fi
    exit "$failed"
}
