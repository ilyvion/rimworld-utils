#!/usr/bin/env bash
# Makes a release of the mod: sets the version, commits, and creates the signed tag that starts the
# release workflow when pushed. The mod is the one whose scripts symlink it is called through, whatever
# the current folder.
#
# Usage: scripts/bump_version.sh <new-version>|--next [--major] [--yes] [--allow-staged] [--allow-dirty]
#                                [--skip-changelog-check] [--skip-headers-check] [--skip-refs-check]
#                                [--skip-harmony-check] [--skip-patch-check] [--skip-release-checks]
#                                [--allow-version-mismatch] [--allow-recent-laboratory] [--dry-run]
#        scripts/bump_version.sh -h|--help
#
# --next releases the version that the changelog's Unreleased section calls for: the next patch version
# if that only has Changed and Fixed, else the next minor version. --next --major, for a release with
# breaking changes, releases the next major version. In 0.x.y, x is raised for both major and minor
# versions, so 1.0.0 has to be passed as a version. --next can't choose the version of a mod's first
# release or of a pre-release. The script asks before it makes a regular release with
# another version than this. --yes doesn't answer this question; --allow-version-mismatch does.
#
# A version with a suffix (1.2.0-beta.1) is a pre-release. The release workflow only publishes it on
# GitHub, marked as a pre-release. The changelog in its tag lists the unreleased changes under its
# version. A second commit moves them back to Unreleased, so the next regular release has all changes
# since the last regular release.
#
# If the mod requires a version of ilyvion's Laboratory that was released less than 24 hours ago, the
# script asks before it makes a regular release. --yes doesn't answer this question either;
# --allow-recent-laboratory does.
#
# --dry-run makes all the checks, in the same way, and stops before the first change.
#
# If the release can't be completed, such as when signing the tag fails, its changes are undone.
#
# After a regular release, it offers to push the mod's wiki (../<mod>.wiki) if that has unpushed
# commits. With --yes, it only shows the command.
#
# Tests: scripts/bump-version-tests/
{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

# --- Check for flags ---
auto_yes="false"
allow_staged="false"
allow_dirty="false"
skip_changelog_check="false"
skip_headers_check="false"
skip_refs_check="false"
skip_harmony_check="false"
skip_patch_check="false"
skip_release_checks="false"
allow_version_mismatch="false"
allow_recent_laboratory="false"
dry_run="false"
choose_next="false"
major_option=()
args=()
for arg in "$@"; do
    if [[ "$arg" == "--next" ]]; then
        choose_next="true"
    elif [[ "$arg" == "--major" ]]; then
        major_option=(--major)
    elif [[ "$arg" == "--yes" ]]; then
        auto_yes="true"
    elif [[ "$arg" == "--allow-staged" ]]; then
        allow_staged="true"
    elif [[ "$arg" == "--allow-dirty" ]]; then
        allow_dirty="true"
    elif [[ "$arg" == "--skip-changelog-check" ]]; then
        skip_changelog_check="true"
    elif [[ "$arg" == "--skip-headers-check" ]]; then
        skip_headers_check="true"
    elif [[ "$arg" == "--skip-refs-check" ]]; then
        skip_refs_check="true"
    elif [[ "$arg" == "--skip-harmony-check" ]]; then
        skip_harmony_check="true"
    elif [[ "$arg" == "--skip-patch-check" ]]; then
        skip_patch_check="true"
    elif [[ "$arg" == "--skip-release-checks" ]]; then
        skip_release_checks="true"
    elif [[ "$arg" == "--allow-version-mismatch" ]]; then
        allow_version_mismatch="true"
    elif [[ "$arg" == "--allow-recent-laboratory" ]]; then
        allow_recent_laboratory="true"
    elif [[ "$arg" == "--dry-run" ]]; then
        dry_run="true"
    elif [[ "$arg" == "-h" || "$arg" == "--help" ]]; then
        # The comment block at the top of this file.
        sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"
        exit 0
    elif [[ "$arg" == -* ]]; then
        echo "Unknown option: $arg" >&2
        exit 4
    else
        args+=("$arg")
    fi
done
set -- "${args[@]}"

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/bump_check_lib.sh"
enter_mod "$(dirname "${BASH_SOURCE[0]}")/.."

# --- Config ---
about_file="About/About.xml"
props_file="Directory.Build.props"
changelog_file="CHANGELOG.md"

# --- Get old version from props ---
old_version=$(rg -oPm1 '(?<=<VersionPrefix>)[^<]+' "$props_file") || {
    echo "Failed to detect old version in $props_file"
    exit 1
}

# --- Detect whether any regular release has been tagged yet ---
first_release="false"
if [[ -z "$(git tag -l 'v*' | rg -v -e '-')" ]]; then
    first_release="true"
fi

# --- Choose the new version for --next ---
if [[ "$choose_next" != "true" && ${#major_option[@]} -gt 0 ]]; then
    echo "--major only works with --next" >&2
    exit 4
fi
if [[ "$choose_next" == "true" ]]; then
    if [[ $# -gt 0 ]]; then
        echo "Expected either --next or a version, got both: $*" >&2
        exit 4
    fi
    next_version="$(bump_check_next_version "${major_option[@]}")"
    if [[ -z "$next_version" ]]; then
        echo "Can't choose the next version: there is no regular release yet, or the Unreleased section of $changelog_file has no '### ' headings. Pass the version instead."
        exit 1
    fi
    set -- "$next_version"
fi

# --- Require new version ---
if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <new-version>|--next [--major] [--yes] [--allow-staged] [--allow-dirty] [--skip-changelog-check] [--skip-headers-check] [--skip-refs-check] [--skip-harmony-check] [--skip-patch-check] [--skip-release-checks] [--allow-version-mismatch] [--allow-recent-laboratory] [--dry-run]"
    if [[ "$first_release" == "true" ]]; then
        echo "No regular release has been tagged yet (in-project version is: $old_version)"
    else
        echo "Current version is: $old_version"
    fi
    exit 1
fi
if [[ $# -gt 1 ]]; then
    echo "Expected one version, got: $*" >&2
    exit 4
fi
new_version="$1"
if [[ ! "$new_version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z]+(\.[0-9A-Za-z]+)*)?$ ]]; then
    echo "Not a valid version: $new_version (expected 1.2.3, or 1.2.3-beta.1 for a pre-release)" >&2
    exit 4
fi
prerelease="false"
if [[ "$new_version" == *-* ]]; then
    prerelease="true"
fi

# --- Don't release a version twice ---
# The project can already have the version of its first release, which isn't tagged yet.
if [[ "$new_version" == "$old_version" && ("$prerelease" == "true" || "$first_release" != "true") ]]; then
    echo "Aborting: the mod's version is already $new_version."
    exit 1
fi
if rg -q "^## \[${new_version//./\\.}\]" "$changelog_file"; then
    echo "Aborting: $changelog_file already has a section for $new_version."
    exit 1
fi

# --- Don't release while there are reminders left by bump_reminder.sh ---
reminder_file="$(bump_check_reminder_file)"
if [[ -e "$reminder_file" ]]; then
    echo "Aborting: you left yourself reminders for this release:"
    sed 's/^/  /' <<<"$(<"$reminder_file")"
    echo "Once they are dealt with, delete them and run this again:"
    echo "  rm $reminder_file"
    exit 1
fi

# --- Don't allow any changes to the files this script edits and commits ---
own_changes="$(git status --porcelain -- "$about_file" "$props_file" "$changelog_file")"
if [[ -n "$own_changes" ]]; then
    echo "Aborting: files that the release commit edits have uncommitted changes. Commit or stash them first:"
    echo "$own_changes"
    exit 1
fi

# --- Don't allow staged changes ---
if [[ "$allow_staged" != "true" ]] && ! git diff --cached --quiet; then
    echo "There are already staged changes. Please commit or unstage them first (or pass --allow-staged)."
    exit 1
fi

# --- Don't allow other unstaged changes or untracked files ---
# The release checks' markers and .savedatafolder don't count: running those checks changes them.
if [[ "$allow_dirty" != "true" ]]; then
    dirty_files="$(
        git diff --name-only -- . ':!.savedatafolder'
        bump_check_untracked_files | { rg -v '^\.savedatafolder/' || true; }
    )"
    if [[ -n "$dirty_files" ]]; then
        echo "Aborting: the working tree has unstaged changes or untracked files (pass --allow-dirty to release without them):"
        sed 's/^/  /' <<<"$dirty_files"
        exit 1
    fi
fi

# --- Require commits since the last release ---
# A regular release can follow a pre-release without new commits. The commit that a pre-release makes
# after its tag doesn't count.
move_back_message() { echo "chore: move the changes of $1 back to Unreleased"; }
if [[ "$prerelease" == "true" ]]; then
    last_tag="$(bump_check_last_tag --with-prereleases)"
else
    last_tag="$(bump_check_last_tag)"
fi
if [[ -n "$last_tag" && "$(git rev-list --count --fixed-strings --invert-grep \
    --grep="$(move_back_message "$last_tag")" "$last_tag..HEAD")" == 0 ]]; then
    echo "Aborting: there are no commits since $last_tag."
    exit 1
fi

# --- Don't release members that are to be gone by this version ---
# The build reports them (LAB0005) only once the source has the new version. The index is what the
# release commit will contain. A project that turns LAB0005 off in its NoWarn puts removals on hold.
IFS=. read -r new_major new_minor _ <<<"${new_version%%-*}"
removals="$(git grep --cached -nE 'Will be removed in [0-9]+\.[0-9]+\.0\."' -- '*.cs')" || [[ $? == 1 ]]
due_removals=()
while IFS= read -r line; do
    [[ "$line" =~ 'Will be removed in '([0-9]+)\.([0-9]+)\.0\.\" ]] || continue
    major=$((10#${BASH_REMATCH[1]}))
    minor=$((10#${BASH_REMATCH[2]}))
    if ((major < 10#$new_major || (major == 10#$new_major && minor <= 10#$new_minor))); then
        due_removals+=("$line")
    fi
done <<<"$removals"
if [[ ${#due_removals[@]} -gt 0 ]]; then
    hold="$(git grep --cached -lE '^[[:space:]]*<NoWarn[^>]*>[^<]*\bLAB0005\b' -- '*.csproj')" || [[ $? == 1 ]]
    if [[ -n "$hold" ]]; then
        echo "NOTE: Removals are on hold, since LAB0005 is turned off in ${hold//$'\n'/, }. The [Obsolete] messages of these members say that they are gone by $new_version, but the release keeps them:"
        printf '  %s\n' "${due_removals[@]}"
    else
        echo "Aborting: the [Obsolete] messages of these members say that they are gone by $new_version. Remove the members first:"
        printf '  %s\n' "${due_removals[@]}"
        exit 1
    fi
fi

# --- Ask about a version that doesn't fit the changelog ---
if [[ "$choose_next" != "true" && "$prerelease" != "true" && "$first_release" != "true" \
    && "$allow_version_mismatch" != "true" ]]; then
    mismatch="$(bump_check_version_mismatch "$new_version")"
    if [[ -n "$mismatch" ]]; then
        echo "$mismatch"
        ans=""
        if [[ "$auto_yes" != "true" ]]; then
            # Without input, read fails, which counts as a no.
            read -r -p "Release as $new_version anyway? [y/N] " ans || true
        fi
        case "$ans" in
            [yY]|[yY][eE][sS]) ;;
            *) echo "Aborting (pass --allow-version-mismatch to release as $new_version anyway)."; exit 1 ;;
        esac
    fi
fi

# --- Today date ---
today=$(date +%Y-%m-%d)

# --- Pre-flight: check if tag exists ---
overwrite_tag="false"
if git rev-parse -q --verify "refs/tags/v${new_version}" >/dev/null; then
    if [[ "$auto_yes" == "true" ]]; then
        overwrite_tag="true"
        echo "Tag v${new_version} already exists. Auto-overwriting (--yes given)."
    else
        read -r -p "Tag v${new_version} already exists. Overwrite? [y/N] " ans
        case "$ans" in
            [yY]|[yY][eE][sS]) overwrite_tag="true" ;;
            *) echo "Aborting."; exit 1 ;;
        esac
    fi
fi

if [[ "$prerelease" == "true" ]]; then
    echo "Preparing pre-release: $old_version → $new_version ($today)"
elif [[ "$first_release" == "true" ]]; then
    echo "Preparing first release: $new_version ($today)"
else
    echo "Bumping version: $old_version → $new_version ($today)"
fi

# --- Detect repo URL from changelog ---
unreleased_line=$(rg "^\[Unreleased\]:" "$changelog_file") || {
    echo "No [Unreleased] link found in $changelog_file"
    exit 1
}
repo_url=$(echo "$unreleased_line" | sed -E 's/^\[Unreleased\]: (.*)\/compare\/v.*$/\1/')
echo "Detected repo URL: $repo_url"

# --- Validate repo URL against git origin ---
origin_url=$(git remote get-url origin)
if [[ "$origin_url" == git@github.com:* ]]; then
    origin_normalized="https://github.com/${origin_url#git@github.com:}"
    origin_normalized="${origin_normalized%.git}"
elif [[ "$origin_url" == https://github.com/* ]]; then
    origin_normalized="${origin_url%.git}"
else
    echo "Unsupported git remote format: $origin_url"
    exit 1
fi

if [[ "$repo_url" != "$origin_normalized" ]]; then
    echo "Repo URL mismatch: changelog=$repo_url, origin=$origin_normalized"
    exit 1
fi

# --- Check the changelog while its Unreleased section still holds this release's entries ---
# A pre-release isn't uploaded to Steam, so its notes don't have to fit there.
if [[ "$skip_changelog_check" != "true" ]]; then
    changelog_ok="true"
    if [[ -z "$(scripts/unreleased_changelog.sh)" ]]; then
        echo "The Unreleased section of $changelog_file has no entries, so the release would have empty notes."
        changelog_ok="false"
    fi
    scripts/changelog_lint.py "$changelog_file" || changelog_ok="false"
    if [[ "$prerelease" != "true" ]]; then
        scripts/steam_changelog_check.sh "v$new_version" || changelog_ok="false"
    fi
    if [[ "$changelog_ok" != "true" ]]; then
        echo "Aborting: the changelog has the problems above (pass --skip-changelog-check to release anyway)."
        exit 1
    fi
fi

# --- Remind of commits that may belong in .git-blame-ignore-revs ---
blame_reminder="$(scripts/blame_ignore.py check --summary)" || true
if [[ -n "$blame_reminder" ]]; then
    echo "Reminder: $blame_reminder"
fi

# --- Check the filename and copyright headers, in a mod that uses them ---
if [[ "$skip_headers_check" != "true" ]] && ! scripts/update_headers.py --check --if-used; then
    echo "Aborting: the check of the source files' headers failed (pass --skip-headers-check to release anyway)."
    exit 1
fi

# --- Ask about a Laboratory version that players may not have yet ---
# A pre-release isn't uploaded to Steam, whose updates are what players would be waiting for.
if [[ "$prerelease" != "true" && "$allow_recent_laboratory" != "true" ]] \
    && ! scripts/check_laboratory_release.py; then
    ans=""
    if [[ "$auto_yes" != "true" ]]; then
        # Without input, read fails, which counts as a no.
        read -r -p "Release anyway? [y/N] " ans || true
    fi
    case "$ans" in
        [yY]|[yY][eE][sS]) ;;
        *) echo "Aborting (pass --allow-recent-laboratory to release anyway)."; exit 1 ;;
    esac
fi

# --- Check that the mod still builds against the current versions of the mods it references ---
if [[ "$skip_refs_check" != "true" && -f .deps/originals_config.sh ]]; then
    if ! scripts/check_refs.sh; then
        echo "Aborting: the mod doesn't build against the current versions of the mods it references (pass --skip-refs-check to release anyway)."
        exit 1
    fi
fi

# --- Release checks: each needs its marker file, written by its bump-check-* skill ---
# A marker with a fingerprint from other code is stale; a hand-made one (touch) skips its check.
# --skip-release-checks requires no markers.
required_markers=()
if [[ "$skip_release_checks" == "true" ]]; then
    echo "Skipping the release checks (--skip-release-checks given)."
else
    for marker in "${!BUMP_CHECK_MARKERS[@]}"; do
        if ! bump_check_marker_required "$marker"; then
            echo "No test project, and no supported version that needs a smoke run; not requiring $marker."
            continue
        fi
        required_markers+=("$marker")
    done
fi
missing_markers=()
stale_markers=()
fingerprint="$(bump_check_fingerprint)"
for marker in "${required_markers[@]}"; do
    case "$(bump_check_marker_state "$marker" "$fingerprint")" in
        missing) missing_markers+=("$marker") ;;
        stale) stale_markers+=("$marker") ;;
    esac
done
if [[ ${#missing_markers[@]} -gt 0 ]]; then
    echo "Aborting: release checks not done. For each, type its command in Claude Code (agents can't start it), or 'touch' the marker to skip it (--skip-release-checks skips them all):"
    for marker in "${missing_markers[@]}"; do
        echo "  $marker  →  /${BUMP_CHECK_MARKERS[$marker]}"
    done
    exit 1
fi
if [[ ${#stale_markers[@]} -gt 0 ]]; then
    echo "The mod's files (other than documentation) changed since these checks ran:"
    for marker in "${stale_markers[@]}"; do
        echo "  $marker (rerun /${BUMP_CHECK_MARKERS[$marker]})"
    done
    if [[ "$auto_yes" != "true" ]]; then
        read -r -p "Release anyway? [y/N] " ans
        case "$ans" in
            [yY]|[yY][eE][sS]) ;;
            *) echo "Aborting."; exit 1 ;;
        esac
    else
        echo "Releasing anyway (--yes given)."
    fi
fi

# --- Check that players' Harmony has the API that the mod uses ---
# After the release checks, which build the current code; this reads the assemblies as last built.
if [[ "$skip_harmony_check" != "true" ]] && ! scripts/check_harmony.sh; then
    echo "Aborting: the check of the mod's Harmony API failed (pass --skip-harmony-check to release anyway)."
    exit 1
fi

# --- Check that the methods which the mod patches or looks up exist ---
# This reads the assemblies as last built, too.
if [[ "$skip_patch_check" != "true" ]] && ! scripts/check_patches.sh; then
    echo "Aborting: the check of the mod's Harmony patches failed (pass --skip-patch-check to release anyway)."
    exit 1
fi

if [[ "$dry_run" == "true" ]]; then
    echo "Dry run: all checks passed, and nothing was changed."
    exit
fi

# --- Undo the changes below if the release isn't completed ---
# The files edited here had no uncommitted changes. Everything else stays as it is, staged or not.
base_commit="$(git rev-parse HEAD)"
undo_release() {
    git reset -q --soft "$base_commit"
    git restore --source="$base_commit" --staged --worktree -- "$about_file" "$props_file" "$changelog_file"
    echo "Aborting: v${new_version} was not released, and this script's changes were undone. Fix the problem above and run it again." >&2
    exit 1
}
trap undo_release EXIT

# --- Update About.xml ---
if rg -q "<modVersion" "$about_file"; then
    sed -i -E "s|(<modVersion[^>]*>)[^<]+(</modVersion>)|\1${new_version}\2|" "$about_file"
else
    echo "No <modVersion> element found in $about_file"
    exit 1
fi

# --- Update Directory.Build.props ---
if rg -q "<VersionPrefix>$old_version</VersionPrefix>" "$props_file"; then
    sed -i "s|<VersionPrefix>$old_version</VersionPrefix>|<VersionPrefix>$new_version</VersionPrefix>|" "$props_file"
else
    echo "Expected <VersionPrefix>$old_version</VersionPrefix> not found in $props_file"
    exit 1
fi

# --- Insert new changelog header ---
if rg -q "^## \[Unreleased\]" "$changelog_file"; then
    sed -i "/^## \[Unreleased\]/a\\
\\
## [${new_version}] - ${today}" "$changelog_file"
else
    echo "Expected '## [Unreleased]' section not found in $changelog_file"
    exit 1
fi

# --- Update [Unreleased] link ---
# It compares with the last regular release, while old_version can be a pre-release.
previous_release="$old_version"
if [[ "$old_version" == *-* ]]; then
    previous_release="$(bump_check_last_tag)"
    previous_release="${previous_release#v}"
fi
if [[ "$first_release" == "true" ]]; then
    # There is no prior release to diff against, so the new version links to
    # its tag directly instead of a compare range.
    unreleased_pattern="^\[Unreleased\]: $repo_url/compare/v[^.]+\.[^.]+\.[^.]+\.\.\.HEAD"
    if rg -q "$unreleased_pattern" "$changelog_file"; then
        sed -i -E "s|(\[Unreleased\]: ${repo_url}/compare/v)[^.]+\.[^.]+\.[^.]+(\.\.\.HEAD)|\1${new_version}\2|" "$changelog_file"
        sed -i "/^\[Unreleased\]:/a[${new_version}]: ${repo_url}/releases/tag/v${new_version}" "$changelog_file"
    else
        echo "Expected [Unreleased] compare link not found in $changelog_file"
        exit 1
    fi
else
    unreleased_pattern="^\[Unreleased\]: $repo_url/compare/v${previous_release}\.\.\.HEAD"
    if rg -q "$unreleased_pattern" "$changelog_file"; then
        sed -i "s|v${previous_release}...HEAD|v${new_version}...HEAD|" "$changelog_file"
        sed -i "/^\[Unreleased\]:/a[${new_version}]: ${repo_url}/compare/v${previous_release}..v${new_version}" "$changelog_file"
    else
        echo "Expected [Unreleased] link with v${previous_release} not found in $changelog_file"
        exit 1
    fi
fi

# --- Commit only intended files ---
git add "$about_file" "$props_file" "$changelog_file"
git commit -m "chore: prepare for v${new_version} release"

release_commit="$(git rev-parse HEAD)"

# --- Move a pre-release's changes back to Unreleased ---
if [[ "$prerelease" == "true" ]]; then
    git restore --source="$base_commit" --staged --worktree -- "$changelog_file"
    git commit -m "$(move_back_message "v${new_version}")"
fi

# --- Signed tag ---
# Last, so that a failure leaves an existing tag as it was.
tag_options=(-s)
if [[ "$overwrite_tag" == "true" ]]; then
    tag_options+=(-f)
fi
git tag "${tag_options[@]}" "v${new_version}" -m "Release v${new_version}" "$release_commit"
trap - EXIT

# --- Clear the release checks for the next release ---
rm -f "${!BUMP_CHECK_MARKERS[@]}" "$BUMP_CHECK_PARTIAL_RIMBRIDGE" .savedatafolder/bump-check-full-suite.state
# The check for the regular release after a pre-release covers the pre-release's changes again.
if [[ "$prerelease" != "true" ]]; then
    bump_check_clear_checked_notes
fi

echo "Version bump complete, committed, and tagged."
echo "Review the commit and tag; push when ready:"
echo "  git push --follow-tags"

# --- Offer to push the wiki, which documents the regular releases' features ---
wiki_dir="../$(basename "$PWD").wiki"
if [[ "$prerelease" != "true" ]] && git -C "$wiki_dir" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    if [[ -n "$(git -C "$wiki_dir" status --porcelain)" ]]; then
        echo "The wiki ($wiki_dir) has uncommitted changes, which this release doesn't publish:"
        git -C "$wiki_dir" status --short | sed 's/^/  /'
    fi
    if unpushed=$(git -C "$wiki_dir" rev-list --count '@{u}..HEAD' 2>/dev/null); then
        if [[ "$unpushed" -gt 0 ]]; then
            echo "The wiki has $unpushed unpushed commit(s)."
            ans=""
            if [[ "$auto_yes" != "true" ]]; then
                # Without input, read fails; the release is already made, so that counts as a no.
                read -r -p "Push the wiki now? [y/N] " ans || true
            fi
            wiki_pushed="false"
            case "$ans" in
                [yY]|[yY][eE][sS])
                    if git -C "$wiki_dir" push; then
                        wiki_pushed="true"
                    else
                        echo "Pushing the wiki failed."
                    fi
                    ;;
            esac
            if [[ "$wiki_pushed" != "true" ]]; then
                echo "Push the wiki with the release:"
                echo "  git -C $wiki_dir push"
            fi
        fi
    else
        echo "The wiki's branch has no upstream to compare against; push it with the release if needed:"
        echo "  git -C $wiki_dir push"
    fi
fi
exit
}
