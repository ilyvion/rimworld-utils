#!/usr/bin/env bash
set -euo pipefail

# --- Check for --yes / --allow-staged / --allow-dirty / --skip-refs-check / --skip-release-checks flags ---
auto_yes="false"
allow_staged="false"
allow_dirty="false"
skip_refs_check="false"
skip_release_checks="false"
args=()
for arg in "$@"; do
    if [[ "$arg" == "--yes" ]]; then
        auto_yes="true"
    elif [[ "$arg" == "--allow-staged" ]]; then
        allow_staged="true"
    elif [[ "$arg" == "--allow-dirty" ]]; then
        allow_dirty="true"
    elif [[ "$arg" == "--skip-refs-check" ]]; then
        skip_refs_check="true"
    elif [[ "$arg" == "--skip-release-checks" ]]; then
        skip_release_checks="true"
    else
        args+=("$arg")
    fi
done
set -- "${args[@]}"

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/bump_check_lib.sh"

# --- Config ---
about_file="About/About.xml"
props_file="Directory.Build.props"
changelog_file="CHANGELOG.md"

# --- Get old version from props ---
old_version=$(grep -oPm1 '(?<=<VersionPrefix>)[^<]+' "$props_file") || {
    echo "Failed to detect old version in $props_file"
    exit 1
}

# --- Detect whether any release has been tagged yet ---
first_release="false"
if [[ -z "$(git tag -l 'v*')" ]]; then
    first_release="true"
fi

# --- Require new version ---
if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <new-version> [--yes] [--allow-staged] [--allow-dirty] [--skip-refs-check] [--skip-release-checks]"
    if [[ "$first_release" == "true" ]]; then
        echo "No release has been tagged yet (in-project version is: $old_version)"
    else
        echo "Current version is: $old_version"
    fi
    exit 1
fi
new_version="$1"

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
        bump_check_untracked_files | { grep -v '^\.savedatafolder/' || true; }
    )"
    if [[ -n "$dirty_files" ]]; then
        echo "Aborting: the working tree has unstaged changes or untracked files (pass --allow-dirty to release without them):"
        sed 's/^/  /' <<<"$dirty_files"
        exit 1
    fi
fi

# --- Require commits since the last release ---
last_tag="$(bump_check_last_tag)"
if [[ -n "$last_tag" && "$(git rev-list --count "$last_tag..HEAD")" == 0 ]]; then
    echo "Aborting: there are no commits since $last_tag."
    exit 1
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

if [[ "$first_release" == "true" ]]; then
    echo "Preparing first release: $new_version ($today)"
else
    echo "Bumping version: $old_version → $new_version ($today)"
fi

# --- Detect repo URL from changelog ---
unreleased_line=$(grep -E "^\[Unreleased\]:" "$changelog_file") || {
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
        if [[ "$marker" == .full_suite && -z "$(bump_check_test_framework)" ]]; then
            echo "No test project; not requiring $marker."
            continue
        fi
        required_markers+=("$marker")
    done
fi
missing_markers=()
stale_markers=()
fingerprint="$(bump_check_fingerprint)"
for marker in "${required_markers[@]}"; do
    if [[ ! -f "$marker" ]]; then
        missing_markers+=("$marker")
        continue
    fi
    marker_fingerprint="$(bump_check_marker_fingerprint "$marker")"
    if [[ -n "$marker_fingerprint" && "$marker_fingerprint" != "$fingerprint" ]]; then
        stale_markers+=("$marker")
    fi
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

# --- Update About.xml ---
if grep -q "<modVersion" "$about_file"; then
    sed -i -E "s|(<modVersion[^>]*>)[^<]+(</modVersion>)|\1${new_version}\2|" "$about_file"
else
    echo "No <modVersion> element found in $about_file"
    exit 1
fi

# --- Update Directory.Build.props ---
if grep -q "<VersionPrefix>$old_version</VersionPrefix>" "$props_file"; then
    sed -i "s|<VersionPrefix>$old_version</VersionPrefix>|<VersionPrefix>$new_version</VersionPrefix>|" "$props_file"
else
    echo "Expected <VersionPrefix>$old_version</VersionPrefix> not found in $props_file"
    exit 1
fi

# --- Insert new changelog header ---
if grep -q "^## \[Unreleased\]" "$changelog_file"; then
    sed -i "/^## \[Unreleased\]/a\\
\\
## [${new_version}] - ${today}" "$changelog_file"
else
    echo "Expected '## [Unreleased]' section not found in $changelog_file"
    exit 1
fi

# --- Update [Unreleased] link ---
if [[ "$first_release" == "true" ]]; then
    # There is no prior release to diff against, so the new version links to
    # its tag directly instead of a compare range.
    unreleased_pattern="^\[Unreleased\]: $repo_url/compare/v[^.]+\.[^.]+\.[^.]+\.\.\.HEAD"
    if grep -Eq "$unreleased_pattern" "$changelog_file"; then
        sed -i -E "s|(\[Unreleased\]: ${repo_url}/compare/v)[^.]+\.[^.]+\.[^.]+(\.\.\.HEAD)|\1${new_version}\2|" "$changelog_file"
        sed -i "/^\[Unreleased\]:/a[${new_version}]: ${repo_url}/releases/tag/v${new_version}" "$changelog_file"
    else
        echo "Expected [Unreleased] compare link not found in $changelog_file"
        exit 1
    fi
else
    unreleased_pattern="^\[Unreleased\]: $repo_url/compare/v${old_version}\.\.\.HEAD"
    if grep -Eq "$unreleased_pattern" "$changelog_file"; then
        sed -i "s|v${old_version}...HEAD|v${new_version}...HEAD|" "$changelog_file"
        sed -i "/^\[Unreleased\]:/a[${new_version}]: ${repo_url}/compare/v${old_version}..v${new_version}" "$changelog_file"
    else
        echo "Expected [Unreleased] link with v${old_version} not found in $changelog_file"
        exit 1
    fi
fi

# --- Commit only intended files ---
git add "$about_file" "$props_file" "$changelog_file"
git commit -m "chore: prepare for v${new_version} release"

# --- Signed tag ---
# --- delete existing tag if user approved overwrite, then re-tag signed ---
if [[ "$overwrite_tag" == "true" ]]; then
    git tag -d "v${new_version}" >/dev/null
fi
git tag -s "v${new_version}" -m "Release v${new_version}"

# --- Clear the release checks for the next release ---
rm -f "${!BUMP_CHECK_MARKERS[@]}" .savedatafolder/bump-check-full-suite.state

echo "Version bump complete, committed, and tagged."
echo "Review the commit and tag; push when ready:"
echo "  git push --follow-tags"

# --- Remind to push the wiki, which documents the released features ---
wiki_dir="../$(basename "$PWD").wiki"
if git -C "$wiki_dir" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    if [[ -n "$(git -C "$wiki_dir" status --porcelain)" ]]; then
        echo "The wiki ($wiki_dir) has uncommitted changes, which this release doesn't publish:"
        git -C "$wiki_dir" status --short | sed 's/^/  /'
    fi
    if unpushed=$(git -C "$wiki_dir" rev-list --count '@{u}..HEAD' 2>/dev/null); then
        if [[ "$unpushed" -gt 0 ]]; then
            echo "The wiki has $unpushed unpushed commit(s); push them with the release:"
            echo "  git -C $wiki_dir push"
        fi
    else
        echo "The wiki's branch has no upstream to compare against; push it with the release if needed:"
        echo "  git -C $wiki_dir push"
    fi
fi
