#!/usr/bin/env bash
# Shared by bump_version.sh, release_preflight.sh, bump_reminder.sh, bump_check_note.sh and the
# bump-check-* skills' helper scripts. Source it from a mod's repository root; it defines functions and variables only.
#
# A release gate is satisfied by a marker file in the mod's root (BUMP_CHECK_MARKERS in lib.sh). The
# skills write a marker with a `fingerprint:` line; a hand-made marker (`touch .full_suite`) has none
# and always counts.

# shellcheck source=lib.sh
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/lib.sh"
require_rg

# RimWorld versions the test suite runs on, when the mod supports them.
BUMP_CHECK_TEST_VERSIONS=(1.6 1.7)

# RimWorld versions that get a smoke run (smoke.sh) in place of the test suite.
BUMP_CHECK_SMOKE_VERSIONS=(1.3 1.4 1.5)

# Untracked, non-ignored files other than the markers.
bump_check_untracked_files() {
    git ls-files --others --exclude-standard | rg -vxF -f <(release_marker_names) || true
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
# markers, .savedatafolder (game launches rewrite its tracked config files), and the companion tools in
# Source/*.BridgeTools/ with their own test projects (Source/*.BridgeTools.Tests/ and
# Source/*.BridgeTools.UnitTests/), which players never get. With --with-tools, it lists the companion
# tools and their tests too. Call it as a plain assignment (`listing="$(bump_check_listing)"`) so a
# failure stops the caller under `set -e`.
bump_check_listing() {
    local tree listing tools='Source/[^/]+\.BridgeTools(\.Tests|\.UnitTests)?/|'
    [[ "${1:-}" != --with-tools ]] || tools=""
    tree="$(bump_check_tree)" || return 1
    listing="$(git ls-tree -r "$tree")" || return 1
    rg -vP '\t(\.savedatafolder/|'"$tools$(release_marker_pattern)"'$|(.*/)?SteamDescription\.txt$|.*\.md$)' <<<"$listing"
}

# The fingerprint of the listing on stdin.
bump_check_hash() {
    sha1sum | cut -c1-16
}

# Identifies the content under check. Takes the option of bump_check_listing, and has to be called as a
# plain assignment like it.
bump_check_fingerprint() {
    local listing
    listing="$(bump_check_listing "$@")" || return 1
    bump_check_hash <<<"$listing"
}

# The `fingerprint:` value recorded in a marker file, empty if it has none.
bump_check_marker_fingerprint() {
    sed -n 's/^fingerprint: //p' "$1" | head -n 1
}

# Whether a release needs the marker $1. A mod without tests and without a version that gets a smoke run
# needs no .full_suite.
bump_check_marker_required() {
    [[ "$1" != .full_suite || -n "$(detect_test_framework .)" || -n "$(bump_check_unit_test_projects)" \
        || -n "$(bump_check_smoke_versions)" ]]
}

# Prints the state of the marker $1 for the fingerprint $2: missing, stale (made on other content) or done.
bump_check_marker_state() {
    local recorded
    if [[ ! -f "$1" ]]; then
        echo missing
        return
    fi
    recorded="$(bump_check_marker_fingerprint "$1")"
    if [[ -n "$recorded" && "$recorded" != "$2" ]]; then
        echo stale
    else
        echo "done"
    fi
}

# The versions in About/About.xml's <supportedVersions>, one per line.
bump_check_supported_versions() {
    supported_versions About/About.xml
}

# Those of the given versions that are in About/About.xml's <supportedVersions>.
bump_check_supported_among() {
    local supported version
    supported="$(bump_check_supported_versions)"
    for version in "$@"; do
        if rg -qxF "$version" <<<"$supported"; then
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

# The names of the sections in CHANGELOG.md's Unreleased section, one per line.
bump_check_unreleased_sections() {
    scripts/unreleased_changelog.sh | sed -nE 's/^### +(.*[^[:space:]])[[:space:]]*$/\1/p'
}

# The version that CHANGELOG.md's Unreleased section calls for: the next patch version after the last
# regular release if it only has Changed and Fixed, else the next minor version. Empty before the first
# release, or if the section has no headings. A tag of the version $1, if given, doesn't count as the
# last release. With --major as $1, it is the next major version, which is 0.(x+1).0 after 0.x.y.
bump_check_next_version() {
    local last_tag sections major minor patch breaking=false
    if [[ "${1:-}" == --major ]]; then
        breaking=true
        shift
    fi
    last_tag="$(git describe --tags --abbrev=0 --match 'v*' --exclude 'v*-*' ${1:+--exclude "v$1"} 2>/dev/null || true)"
    sections="$(bump_check_unreleased_sections)" || return 1
    [[ "$last_tag" =~ ^v([0-9]+)\.([0-9]+)\.([0-9]+)$ && -n "$sections" ]] || return 0
    major=$((10#${BASH_REMATCH[1]}))
    minor=$((10#${BASH_REMATCH[2]}))
    patch=$((10#${BASH_REMATCH[3]}))
    if [[ "$breaking" == true && "$major" -gt 0 ]]; then
        echo "$((major + 1)).0.0"
    elif [[ "$breaking" == true ]] || rg -qvx 'Changed|Fixed' <<<"$sections"; then
        echo "$major.$((minor + 1)).0"
    else
        echo "$major.$minor.$((patch + 1))"
    fi
}

# Says so if the regular release $1 isn't the version that the changelog calls for. Prints nothing if
# it is, or if there is no such version.
bump_check_version_mismatch() {
    local expected sections
    # bump_version.sh can overwrite an existing tag of the new version, which isn't the last release.
    expected="$(bump_check_next_version "$1")" || return 1
    if [[ -n "$expected" && "$1" != "$expected" ]]; then
        sections="$(bump_check_unreleased_sections)" || return 1
        echo "The changelog's Unreleased section (${sections//$'\n'/, }) calls for $expected, not $1."
    fi
}

# The newest regular release's tag (v1.2.3), empty before the first one. With --with-prereleases, it
# can also be a pre-release's tag (v1.2.3-beta.1).
bump_check_last_tag() {
    local exclude=(--exclude 'v*-*')
    [[ "${1:-}" == --with-prereleases ]] && exclude=()
    git describe --tags --abbrev=0 --match 'v*' "${exclude[@]}" 2>/dev/null || true
}
