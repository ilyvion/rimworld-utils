#!/usr/bin/env bash
# Tests how bump_version.sh makes pre-releases, and regular releases after them.
#
# Usage: scripts/bump-version-tests/prerelease.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

versions_are() {
    rg -q -F "<modVersion>$1</modVersion>" About/About.xml &&
        rg -q -F "<VersionPrefix>$1</VersionPrefix>" Directory.Build.props
}
changelog_unchanged_since() { git diff --quiet "$1" -- CHANGELOG.md; }
last_tag() { (source scripts/bump_check_lib.sh && bump_check_last_tag "$@"); }
# The changelog in the pre-release $1's tag has this version's section with the entry, and links that
# compare with $2. Nothing is left in Unreleased there.
tag_lists_changes() {
    local tagged_changelog=$base/tagged.md
    git show "v$1:CHANGELOG.md" >"$tagged_changelog" &&
        [ -z "$(scripts/unreleased_changelog.sh "$tagged_changelog")" ] &&
        rg -q -U "^## \\[${1//./\\.}\\] - [0-9-]+\n\n### Added\n\n- An entry\.\n" "$tagged_changelog" &&
        rg -q -x -F "[Unreleased]: https://github.com/test/mod/compare/v$1...HEAD" "$tagged_changelog" &&
        rg -q -x -F "[$1]: https://github.com/test/mod/$2" "$tagged_changelog"
}
change() { git commit -q --allow-empty -m "test: change"; }

setup sequence
bump_to 1.1.0-beta.1
exited 0 && tagged 1.1.0-beta.1 && versions_are 1.1.0-beta.1 && clean
check "a version with a suffix is released, with the suffix in the mod's version"
changelog_unchanged_since v1.0.0
check "the changes are still unreleased on the branch after a pre-release"
tag_lists_changes 1.1.0-beta.1 compare/v1.0.0..v1.1.0-beta.1
check "the pre-release's tag has the changes in a section for its version"
[ "$(git rev-parse HEAD~1)" = "$(git rev-parse 'v1.1.0-beta.1^{commit}')" ] &&
    [ "$(git diff --name-only HEAD~1)" = CHANGELOG.md ]
check "only the commit after the tag moves the changes back"
bump_to 1.1.0-beta.2
exited 1 && logged "no commits since v1.1.0-beta.1" && ! tagged 1.1.0-beta.2
check "a pre-release needs commits since the previous pre-release"
change
bump_to 1.1.0-beta.2
exited 0 && tagged 1.1.0-beta.2 && versions_are 1.1.0-beta.2 && changelog_unchanged_since v1.0.0
check "a pre-release can follow another"
tag_lists_changes 1.1.0-beta.2 compare/v1.0.0..v1.1.0-beta.2
check "its changelog has all changes since the last regular release"
[ "$(last_tag)" = v1.0.0 ] && [ "$(last_tag --with-prereleases)" = v1.1.0-beta.2 ]
check "the last release is the last regular one, unless pre-releases are asked for"
bump_to 1.1.0
exited 0 && tagged 1.1.0 && versions_are 1.1.0 && clean
check "the last pre-release can be released as the regular version without new commits"
rg -q '^## \[1\.1\.0\] - ' CHANGELOG.md && ! rg -q beta CHANGELOG.md &&
    rg -q -x -F '[Unreleased]: https://github.com/test/mod/compare/v1.1.0...HEAD' CHANGELOG.md &&
    rg -q -x -F '[1.1.0]: https://github.com/test/mod/compare/v1.0.0..v1.1.0' CHANGELOG.md
check "the regular release's changelog links compare with the last regular release"
bump_to 1.1.1
exited 1 && logged "no commits since v1.1.0" && ! tagged 1.1.1
check "a regular release needs commits since the last regular release"

setup first
git tag -d v1.0.0 >/dev/null
bump_to 1.0.0-rc.1
exited 0 && tagged 1.0.0-rc.1 && changelog_unchanged_since v1.0.0-rc.1~1 &&
    tag_lists_changes 1.0.0-rc.1 releases/tag/v1.0.0-rc.1
check "a mod's first release can be preceded by a pre-release"
bump_to 1.0.0
exited 0 && tagged 1.0.0 &&
    rg -q -x -F '[1.0.0]: https://github.com/test/mod/releases/tag/v1.0.0' CHANGELOG.md
check "the regular release after it still counts as the first"

setup checks
run scripts/bump_version.sh 1.1.0-beta.1
exited 1 && logged ".rimbridge_run" && ! tagged 1.1.0-beta.1
check "a pre-release needs the release checks"

setup wiki
git init -q ../wiki.wiki
touch ../wiki.wiki/Home.md
bump_to 1.1.0-beta.1
exited 0 && ! logged "wiki"
check "a pre-release doesn't remind to push the wiki"
bump_to 1.1.0
exited 0 && logged "The wiki (../wiki.wiki) has uncommitted changes"
check "a regular release reminds to push the wiki"

setup malformed
rejected=true
for version in 1.1 v1.1.0 1.1.0beta.1 1.1.0- 1.1.0-beta. 1.1.0-beta_1 1.1.0.1 "1.1.0 beta" --pre; do
    bump_to "$version"
    if ! exited 4 || ! logged "$version"; then
        rejected=false
        echo "      not rejected: $version"
    fi
done
bump_to 1.1.0 beta
exited 4 || rejected=false
[ "$rejected" = true ] && clean && [ "$(git tag -l)" = v1.0.0 ]
check "malformed versions, unknown options and extra arguments are rejected"

finish
