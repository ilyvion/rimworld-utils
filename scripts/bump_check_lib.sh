#!/usr/bin/env bash
# Shared by bump_version.sh, bump_reminder.sh, bump_check_note.sh and the bump-check-* skills' helper
# scripts. Source it from a mod's repository root; it defines functions only.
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

# Lists the content under check, as `git ls-tree -r` does: every tracked and untracked, non-ignored
# file in the working tree, committed or not, except documentation (*.md, SteamDescription.txt), the
# markers, and .savedatafolder (game launches rewrite its tracked config files).
# Call it as a plain assignment (`listing="$(bump_check_listing)"`) so a failure stops the caller
# under `set -e`.
bump_check_listing() {
    local tree listing
    tree="$(bump_check_tree)" || return 1
    listing="$(git ls-tree -r "$tree")" || return 1
    grep -vP '\t(\.savedatafolder/|\.full_suite$|\.rimbridge_run(_partial)?$|(.*/)?SteamDescription\.txt$|.*\.md$)' <<<"$listing"
}

# The fingerprint of the listing on stdin.
bump_check_hash() {
    sha1sum | cut -c1-16
}

# Identifies the content under check. Call it as a plain assignment, like bump_check_listing.
bump_check_fingerprint() {
    local listing
    listing="$(bump_check_listing)" || return 1
    bump_check_hash <<<"$listing"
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

# The folder with the notes for the next in-game release check (bump_check_note.sh), which exists only
# once there was one. Each note is a file <ID>.md: header lines, an empty line, and the text.
bump_check_notes_dir() {
    echo "$(git rev-parse --git-common-dir)/bump-check-instructions"
}

# The files of the notes, one per line, in the order they were added.
bump_check_note_files() {
    local dir
    dir="$(bump_check_notes_dir)"
    [[ -d "$dir" ]] || return 0
    find "$dir" -maxdepth 1 -name '*.md' | sort -V
}

bump_check_note_is_checked() {
    [[ "$(head -n 1 "$1")" == "checked: yes" ]]
}

# Prints the notes; with --open, only those that aren't checked.
bump_check_print_notes() {
    local file state files found=false
    files="$(bump_check_note_files)"
    while IFS= read -r file; do
        [[ -n "$file" ]] || continue
        state=""
        if bump_check_note_is_checked "$file"; then
            [[ "${1:-}" == --open ]] && continue
            state=", checked"
        fi
        found=true
        echo "Note $(basename "$file" .md) ($(sed -n 's/^date: //p; /^$/q' "$file"), at commit $(sed -n 's/^commit: //p; /^$/q' "$file")$state):"
        sed '1,/^$/d; s/^/  /' "$file"
    done <<<"$files"
    [[ "$found" == true ]] || echo "(none)"
}

# Deletes the notes that are checked, and says how many are left.
bump_check_clear_checked_notes() {
    local file files left=0
    files="$(bump_check_note_files)"
    while IFS= read -r file; do
        [[ -n "$file" ]] || continue
        if bump_check_note_is_checked "$file"; then
            rm -f "$file"
        else
            left=$((left + 1))
        fi
    done <<<"$files"
    if [[ "$left" -gt 0 ]]; then
        echo "$left note(s) for the in-game release check weren't marked as checked, and stay for the next release (scripts/bump_check_note.sh list)."
    fi
}

# The newest regular release's tag (v1.2.3), empty before the first one. With --with-prereleases, it
# can also be a pre-release's tag (v1.2.3-beta.1).
bump_check_last_tag() {
    local exclude=(--exclude 'v*-*')
    [[ "${1:-}" == --with-prereleases ]] && exclude=()
    git describe --tags --abbrev=0 --match 'v*' "${exclude[@]}" 2>/dev/null || true
}
