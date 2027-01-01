#!/usr/bin/env bash
# Tests release_preflight.sh, with a stand-in for uv, so nothing is read from Steam.
#
# Usage: scripts/bump-version-tests/preflight.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# The stand-in prints its arguments on one line, and fails if UV_FAILS is set.
mkdir "$base/bin"
printf '%s\n' '#!/usr/bin/env bash' 'echo "uv $*"' '[ -z "${UV_FAILS:-}" ]' >"$base/bin/uv"
chmod +x "$base/bin/uv"
PATH=$base/bin:$PATH

preflight() { run scripts/release_preflight.sh "$@"; }
unchanged() { clean && [ "$(git tag -l)" = v1.0.0 ]; }

# Starts a scenario with a mod that is on the Workshop, and whose last release has this description.
setup_published() {
    setup "$1"
    echo '<ModMetaData><name>Test Mod</name><modVersion>1.0.0</modVersion></ModMetaData>' >About/About.xml
    printf '123\r\n' >About/PublishedFileId.txt
    echo 'Description.' >SteamDescription.txt
    git add .
    git commit -qm "test: publish"
    git tag -f v1.0.0 >/dev/null
}

setup_published published
preflight 1.1.0
exited 0 && unchanged
check "a mod without problems passes, and nothing is changed"
logged "**Test Mod Updated $(date +%Y-%m-%d)** (v1.1.0)" && logged "- An entry."
check "the announcement has the mod's name, the version and the changelog"
rg -q '^<@&[0-9]+>$' "$log"
check "the announcement pings the release workflow's role"
rg -q '^uv run --script \S+/steam_workshop_update\.py 123 .*--dry-run' "$log" &&
    logged "--versions-from About/About.xml" && logged "--description-from SteamDescription.txt"
check "the item's tags and description are compared in a dry run"
logged "hasn't changed since v1.0.0"
check "it says that the release leaves an unchanged description alone"

echo 'New description.' >SteamDescription.txt
preflight
exited 0 && ! logged "hasn't changed since"
check "it doesn't say so about a changed description"
logged "(v<new-version>)"
check "the version is optional"

git rm -qf SteamDescription.txt
preflight
exited 0 && ! logged "--description-from" && logged "no SteamDescription.txt"
check "a mod without a description only has its tags compared"

UV_FAILS=1 preflight
exited 1 && logged "PROBLEM: The item couldn't be compared."
check "a failed comparison is a problem"

setup unpublished
preflight 1.1.0
exited 0 && logged "Skipped" && ! logged "uv run"
check "a mod that isn't on the Workshop skips the comparison"

setup empty
printf '%s\n' '## [Unreleased]' '' \
    '[Unreleased]: https://github.com/test/mod/compare/v1.0.0...HEAD' >CHANGELOG.md
preflight 1.1.0
exited 1 && logged "PROBLEM: CHANGELOG.md's Unreleased section has no entries."
check "an Unreleased section without entries is a problem"

setup mismatch
preflight 1.0.1
exited 1 && logged "PROBLEM: The changelog's Unreleased section (Added) calls for 1.1.0, not 1.0.1."
check "another version than the changelog calls for is a problem"

# Starts a scenario with a mod that supports these versions.
setup_supporting() {
    setup "$1"
    local version items=""
    for version in "${@:2}"; do items+="<li>$version</li>"; done
    echo "<ModMetaData><name>Test Mod</name><supportedVersions>$items</supportedVersions></ModMetaData>" >About/About.xml
}
# Installs a game with this build.
install_game() { printf '%s\r\n' "$1" >"$STEAM_COMMON/RimWorld/Version.txt"; }
reminded() { logged "PROBLEM: AssetPackBaker was last compared with another build"; }

notice=$src/../AssetPackBaker/Waylith/NOTICE.md
compared_build=$(rg -o -m 1 '1\.7\.[0-9]+ rev[0-9]+' "$notice")
export STEAM_COMMON=$base/common
mkdir -p "$STEAM_COMMON/RimWorld"
touch "$STEAM_COMMON/RimWorld/Waylith.dll"

setup_supporting asset_packs 1.6 1.7
install_game "$compared_build"
preflight 1.1.0
exited 0 && ! logged "Asset packs"
check "nothing is said about asset packs when AssetPackBaker was compared with the installed game"
install_game "1.7.9999 rev1"
preflight 1.1.0
exited 1 && reminded && logged "1.7.9999 rev1" && logged "scripts/check_asset_pack_baker.sh"
check "another build of the game is a problem that names the script to run"
logged "rimworld-utils/docs/game-updates.md" && [ -f "$src/../docs/game-updates.md" ]
check "it also names the list of what else to check on a new build"
install_game "${compared_build%?}"
preflight 1.1.0
exited 1 && reminded
check "a build whose name is the start of the compared one's is another build"
rm "$STEAM_COMMON/RimWorld/Waylith.dll" "$STEAM_COMMON/RimWorld/Version.txt"
preflight 1.1.0
exited 0 && ! logged "Asset packs"
check "nothing is said about asset packs where the game isn't installed"

setup_supporting old_versions 1.5 1.6
touch "$STEAM_COMMON/RimWorld/Waylith.dll"
install_game "1.7.9999 rev1"
preflight 1.1.0
exited 0 && ! logged "Asset packs"
check "nothing is said about asset packs for a mod without 1.7"

setup usage
preflight 1.1.0-beta.1
exited 4 && logged "Not a regular release's version"
check "a pre-release's version is a usage error"
preflight 1.1.0 1.2.0
exited 4
check "two versions are a usage error"
preflight --post
exited 4 && logged "Unknown option"
check "an unknown option is a usage error"

finish
