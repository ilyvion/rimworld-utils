#!/usr/bin/env bash
# Checks that AssetPackBaker bakes the same asset packs as the installed RimWorld 1.7. AssetPackBaker's
# encoders are copied from the game, so an update of the game can make the two differ. Run it after an
# update, and after changing AssetPackBaker. It always checks rimworld-utils' own AssetPackBaker, also when
# called through a mod's scripts symlink.
#
# Usage: scripts/check_asset_pack_baker.sh [<mod folder>...]
#
# It bakes a set of generated textures and sounds, and copies of the load folders of the mods that are named,
# with AssetPackBaker and with the game's own code, which it loads without starting the game. Then it
# compares every entry of the packs, read with the game's code. Compression and the order of entries aren't
# compared. It writes nothing to the mods.
#
# The game encodes textures on the GPU if it has one, and the packs are compared with what it bakes without
# one. .psd and .obj files are left out, since their bake is known to differ.
#
# Compiling waits until no other script is compiling a mod (build_lock_lib.sh).
#
# STEAM_COMMON in the environment is the Steam install's steamapps/common folder (default: the Flatpak
# Steam's).
#
# Exit codes: 0 the packs are the same, 1 they differ, or a bake failed, 2 they couldn't be compared, such as
# when the game isn't installed or its code has changed too much, 4 usage error.
#
# Tests: scripts/asset-pack-baker-tests/test_check_asset_pack_baker.py, AssetPackBaker.Tests

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -uo pipefail

case "${1:-}" in
    -h | --help)
        sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"
        exit 0
        ;;
    -*)
        echo "Unknown argument: $1" >&2
        exit 4
        ;;
esac

utils="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)" || exit 2
# shellcheck source=scripts/build_lock_lib.sh
source "$utils/scripts/build_lock_lib.sh" || exit 2
game="${STEAM_COMMON:-$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common}/RimWorld"
if [[ ! -f "$game/Waylith.dll" || ! -f "$game/Version.txt" ]]; then
    echo "Can't compare: RimWorld 1.7 isn't installed in $game." >&2
    exit 2
fi
version="$(tr -d '\357\273\277\r\n' <"$game/Version.txt")"

if ! build_tool "$utils/AssetPackBaker.GameCheck/AssetPackBaker.GameCheck.csproj"; then
    echo "Can't compare: AssetPackBaker.GameCheck doesn't build." >&2
    exit 2
fi

echo "Comparing AssetPackBaker with RimWorld $version"
status=0
dotnet "$utils/AssetPackBaker.GameCheck/bin/Release/net10.0/AssetPackBaker.GameCheck.dll" "$game" "$@" || status=$?

# release_preflight.sh compares the builds in the same way.
notice="$(tr -s '[:space:]' ' ' <"$utils/AssetPackBaker/Waylith/NOTICE.md")"
case "$status" in
    0)
        if [[ "$notice" != *"$version"[!0-9]* ]]; then
            echo "AssetPackBaker/Waylith/NOTICE.md names an older build: change it to $version."
        fi
        ;;
    1) echo "AssetPackBaker/Waylith/NOTICE.md says how to bring AssetPackBaker up to date with the game." >&2 ;;
    *)
        echo "If the game's code has changed, AssetPackBaker/Waylith/NOTICE.md says where it was." >&2
        status=2
        ;;
esac
exit "$status"
}
