#!/usr/bin/env bash
# Shared by bump_version.sh, bump_reminder.sh and the bump-check-* skills' helper scripts. Source it
# from a mod's repository root; it defines functions only.
#
# A release gate is satisfied by a marker file in the mod's root (BUMP_CHECK_MARKERS). The skills
# write a marker with a `fingerprint:` line; a hand-made marker (`touch .full_suite`) has none and
# always counts.

# Marker file → the skill that writes it.
# shellcheck disable=SC2034 # used by the scripts that source this file
declare -A BUMP_CHECK_MARKERS=(
    [.full_suite]=bump-check-full-suite
    [.rimbridge_run]=bump-check-rimbridge
)

# RimWorld versions the test suite runs on, when the mod supports them.
BUMP_CHECK_TEST_VERSIONS=(1.6 1.7)

# RimWorld versions that get a smoke run (smoke.sh) in place of the test suite.
BUMP_CHECK_SMOKE_VERSIONS=(1.3 1.4 1.5)

# Records an in-game check that found problems, so that the next one checks only what changed since.
# It satisfies no release gate.
# shellcheck disable=SC2034 # used by the scripts that source this file
BUMP_CHECK_PARTIAL_RIMBRIDGE=.rimbridge_run_partial

# Untracked, non-ignored files other than the markers.
bump_check_untracked_files() {
    git ls-files --others --exclude-standard \
        | grep -vxF -e .full_suite -e .rimbridge_run -e "$BUMP_CHECK_PARTIAL_RIMBRIDGE" || true
}

# Stores the working tree, with every tracked and untracked, non-ignored file, as a git tree object
# and prints its id. No ref points to it, so git deletes it in time (by default, after two weeks or
# more).
bump_check_tree() {
    local dir tree
    dir="$(mktemp -d)"
    if ! tree="$(
        set -eo pipefail
        export GIT_INDEX_FILE="$dir/index"
        git read-tree HEAD
        git add -A -- .
        git write-tree
    )"; then
        rm -rf "$dir"
        echo "Couldn't record the working tree." >&2
        return 1
    fi
    rm -rf "$dir"
    echo "$tree"
}

# Identifies the content under check: every tracked and untracked, non-ignored file in the working
# tree, committed or not, except documentation (*.md, SteamDescription.txt), the markers, and
# .savedatafolder (game launches rewrite its tracked config files).
# Call it as a plain assignment (`fingerprint="$(bump_check_fingerprint)"`) so a failure stops the
# caller under `set -e`.
bump_check_fingerprint() {
    local tree listing
    tree="$(bump_check_tree)" || return 1
    listing="$(git ls-tree -r "$tree")" || return 1
    grep -vP '\t(\.savedatafolder/|\.full_suite$|\.rimbridge_run(_partial)?$|(.*/)?SteamDescription\.txt$|.*\.md$)' <<<"$listing" \
        | sha1sum | cut -c1-16
}

# The `fingerprint:` value recorded in a marker file, empty if it has none.
bump_check_marker_fingerprint() {
    sed -n 's/^fingerprint: //p' "$1" | head -n 1
}

# The versions in About/About.xml's <supportedVersions>, one per line.
bump_check_supported_versions() {
    tr '\n' ' ' <About/About.xml \
        | grep -oP '<supportedVersions>.*?</supportedVersions>' \
        | grep -oP '(?<=<li>)\s*[^<]+?(?=\s*</li>)' | tr -d ' \t' || true
}

# Those of the given versions that are in About/About.xml's <supportedVersions>.
bump_check_supported_among() {
    local supported version
    supported="$(bump_check_supported_versions)"
    for version in "$@"; do
        if grep -qxF "$version" <<<"$supported"; then
            echo "$version"
        fi
    done
}

# The versions from About/About.xml's <supportedVersions> that the test suite runs on.
bump_check_test_versions() {
    bump_check_supported_among "${BUMP_CHECK_TEST_VERSIONS[@]}"
}

# The versions from About/About.xml's <supportedVersions> that need a smoke run.
bump_check_smoke_versions() {
    bump_check_supported_among "${BUMP_CHECK_SMOKE_VERSIONS[@]}"
}

# The mod's unit test projects, which run without the game, one per line; empty if it has none.
bump_check_unit_test_projects() {
    scripts/run_unit_tests.sh --list
}

# The framework of the mod's in-game tests (DevTools or RimTest), empty if it has no such project.
bump_check_test_framework() {
    local csproj
    for csproj in Source/*.Tests/*.csproj; do
        [[ -f "$csproj" ]] || continue
        if grep -q 'DevTools.csproj' "$csproj"; then
            echo DevTools
            return
        elif grep -q 'RimTestRedux.csproj' "$csproj"; then
            echo RimTest
            return
        fi
    done
}

# The path of the file with the reminders for the next release, which exists only while there are any.
bump_check_reminder_file() {
    git rev-parse --git-path bump-version-reminder
}

# The newest regular release's tag (v1.2.3), empty before the first one. With --with-prereleases, it
# can also be a pre-release's tag (v1.2.3-beta.1).
bump_check_last_tag() {
    local exclude=(--exclude 'v*-*')
    [[ "${1:-}" == --with-prereleases ]] && exclude=()
    git describe --tags --abbrev=0 --match 'v*' "${exclude[@]}" 2>/dev/null || true
}
