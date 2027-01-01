#!/usr/bin/env bash
# Rehearses the parts of a regular release that need no credentials and otherwise first run after the
# tag is pushed. It changes nothing, here, on Steam or on Discord. It finds the project from its own
# path, so it must be called through the project's scripts symlink (scripts/release_preflight.sh).
#
# Usage: scripts/release_preflight.sh [<new-version>]
#
# Shows:
#   - if CHANGELOG.md's Unreleased section calls for another version than <new-version>: a problem.
#     bump_version.sh --help has the rule.
#   - if the mod requires a version of ilyvion's Laboratory that isn't released, or was less than 24
#     hours ago (check_laboratory_release.py): a problem
#   - the Discord announcement made from CHANGELOG.md's Unreleased section, with <new-version> in its
#     header; "---" separates its messages
#   - what the release would change in the Workshop item's version tags and description, read from
#     Steam's public API, which shows nothing about a hidden item. A description over Steam's limit is
#     a problem. Skipped for a mod without an
#     About/PublishedFileId.txt. Needs uv and a network connection.
#   - for a mod that supports 1.7, if the installed RimWorld 1.7 is another build than the one that
#     AssetPackBaker/Waylith/NOTICE.md in rimworld-utils names: a problem, since AssetPackBaker, which
#     bakes the release's textures, has to be compared with it first (scripts/check_asset_pack_baker.sh).
#     It also names docs/game-updates.md, which lists what else to check on a new build. Nothing is shown
#     if the builds match or the game isn't installed.
#
# STEAM_COMMON in the environment is the Steam install's steamapps/common folder (default: the Flatpak
# Steam's).
#
# docs/release.md in rimworld-utils describes all the steps of a release.
#
# Exit codes:
#   0  no problems; parts may have been skipped
#   1  a part failed or found a problem; it is printed with PROBLEM
#   4  usage error
#
# Tests: scripts/bump-version-tests/preflight.sh

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
UTILS_DIR="$(cd "$(dirname "$(readlink -f "$SCRIPT")")/.." && pwd)"

case "${1:-}" in
    -h|--help) sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "$SCRIPT"; exit 0 ;;
    -*) echo "Unknown option: $1" >&2; exit 4 ;;
esac
if [[ $# -gt 1 ]]; then
    echo "Expected one version, got: $*" >&2
    exit 4
fi
if [[ $# -eq 1 && ! "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Not a regular release's version: $1 (expected 1.2.3; a pre-release goes neither to Steam nor to Discord)" >&2
    exit 4
fi
version="v${1:-<new-version>}"

# shellcheck source=scripts/bump_check_lib.sh
source "$UTILS_DIR/scripts/bump_check_lib.sh"
cd "$(dirname "$SCRIPT")/.."
if [[ ! -f About/About.xml ]]; then
    echo "No About/About.xml in $PWD; call this through a mod's scripts symlink." >&2
    exit 4
fi

problems=0
problem() { echo "PROBLEM: $*"; problems=1; }

if [[ $# -eq 1 ]]; then
    mismatch="$(bump_check_version_mismatch "$1")"
    if [[ -n "$mismatch" ]]; then
        problem "$mismatch"
        echo
    fi
fi

echo "== ilyvion's Laboratory"
scripts/check_laboratory_release.py || problem "Players may not have the Laboratory version that the mod requires."

echo
echo "== Discord announcement"
notes="$(scripts/unreleased_changelog.sh)"
# The role that release_mod.yml pings by default.
role_id="$(sed -n '/^ *announcement_role_id:/,/^ *default:/s/^ *default: "\(.*\)"$/\1/p' "$UTILS_DIR/.github/workflows/release_mod.yml")"
if [[ -z "$notes" ]]; then
    problem "CHANGELOG.md's Unreleased section has no entries."
elif ! display_name="$(python3 -c 'import sys, xml.etree.ElementTree as ET; print(ET.parse(sys.argv[1]).findtext("name"))' About/About.xml)" ||
    ! CHANGELOG_CONTENT="$notes" VERSION="$version" bash "$UTILS_DIR/scripts/discord_release_notes.sh" \
        --title "$display_name Updated" --pre-header "<@&$role_id>"; then
    problem "The Discord announcement couldn't be made."
fi

echo
echo "== Steam Workshop item"
if [[ ! -f About/PublishedFileId.txt ]]; then
    echo "Skipped: there is no About/PublishedFileId.txt, so the release isn't uploaded to Steam."
elif ! command -v uv >/dev/null; then
    problem "uv isn't installed, so the item can't be compared."
else
    args=("$(tr -d '[:space:]' <About/PublishedFileId.txt)" --versions-from About/About.xml --dry-run)
    if [[ -f SteamDescription.txt ]]; then
        args+=(--description-from SteamDescription.txt)
    fi
    uv run --script "$UTILS_DIR/scripts/steam_workshop_update.py" "${args[@]}" || problem "The item couldn't be compared."

    last_tag="$(bump_check_last_tag)"
    if [[ ! -f SteamDescription.txt ]]; then
        echo "There is no SteamDescription.txt, so the release leaves the description alone."
    elif [[ -n "$last_tag" ]] && git diff --quiet "$last_tag" -- SteamDescription.txt; then
        echo "SteamDescription.txt hasn't changed since $last_tag, so the release leaves the description alone, even if it differs, unless $last_tag was withdrawn."
    fi
fi

game="${STEAM_COMMON:-$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common}/RimWorld"
if [[ -n "$(bump_check_supported_among 1.7)" && -f "$game/Waylith.dll" && -f "$game/Version.txt" ]]; then
    build="$(tr -d '\357\273\277\r\n' <"$game/Version.txt")"
    notice="$(tr -s '[:space:]' ' ' <"$UTILS_DIR/AssetPackBaker/Waylith/NOTICE.md")"
    if [[ "$notice" != *"$build"[!0-9]* ]]; then
        echo
        echo "== Asset packs"
        problem "AssetPackBaker was last compared with another build of the game than the installed $build, so the release's textures may differ from the game's own. Run scripts/check_asset_pack_baker.sh, and follow what it prints. $UTILS_DIR/docs/game-updates.md lists what else to check on a new build."
    fi
fi

exit "$problems"
}
