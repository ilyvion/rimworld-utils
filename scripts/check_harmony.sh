#!/usr/bin/env bash
# Checks that the Harmony mod has all the Harmony API that this mod uses. Mods compile against the
# Lib.Harmony package that Common.props pins, but players run the Harmony mod's 0Harmony.dll. API that
# only the package has compiles, and then fails in the game. It finds the project from its own path, so
# call it through the project's scripts symlink (scripts/check_harmony.sh).
#
# Usage: scripts/check_harmony.sh
#
# For each supported RimWorld version, it prints both Harmony versions, and each Harmony type or member
# that a built assembly refers to and the Harmony mod's 0Harmony.dll doesn't have. It reads the
# assemblies in <version>/Assemblies and Integrations/*/<version>/Assemblies as last built, without the
# test assemblies. It can't see API that is looked up by name at runtime, or new enum values.
#
# For a mod that supports the newest RimWorld version in Common.props, it also says when that version's pin
# isn't NuGet's newest Harmony. Without a network connection, only that part is left out.
#
# Compiling HarmonyCheck waits until no other script is compiling a mod (build_lock_lib.sh).
#
# HARMONY_MOD_DIR in the environment replaces the Harmony mod's folder in the Flatpak Steam install's
# Workshop content.
#
# Exit codes:
#   0  nothing is missing, or the mod has no code
#   1  an assembly uses API that the Harmony mod doesn't have
#   2  it couldn't be checked: the Harmony mod isn't installed, a version isn't built, or HarmonyCheck
#      failed
#   4  usage error
#
# Tests: scripts/bump-version-tests/harmony.sh, HarmonyCheck.Tests

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
UTILS_DIR="$(cd "$(dirname "$(readlink -f "$SCRIPT")")/.." && pwd)"

case "${1:-}" in
    "") ;;
    -h|--help) sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "$SCRIPT"; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; exit 4 ;;
esac

# shellcheck source=scripts/bump_check_lib.sh
source "$UTILS_DIR/scripts/bump_check_lib.sh"
# shellcheck source=scripts/launch_lib.sh
source "$UTILS_DIR/scripts/launch_lib.sh"
# shellcheck source=scripts/build_lock_lib.sh
source "$UTILS_DIR/scripts/build_lock_lib.sh"
cd "$(dirname "$SCRIPT")/.."
PROJECT_DIR="$PWD"
if [[ ! -f About/About.xml ]]; then
    echo "No About/About.xml in $PWD; call this through a mod's scripts symlink." >&2
    exit 4
fi

if ! compgen -G 'Source/*.csproj' >/dev/null && ! compgen -G 'Source/*/*.csproj' >/dev/null; then
    echo "The mod has no code, so it uses no Harmony API."
    exit 0
fi

harmony_mod="${HARMONY_MOD_DIR:-}"
if [[ -z "$harmony_mod" ]]; then
    config="$(build_config_vars STEAM_COMMON)"
    eval "$config"
    STEAM_COMMON="${STEAM_COMMON:-$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common}"
    harmony_mod="$(dirname "$STEAM_COMMON")/workshop/content/294100/2009463077"
fi
if [[ ! -d "$harmony_mod" ]]; then
    echo "Can't check: the Harmony mod isn't installed in $harmony_mod." >&2
    exit 2
fi

mapfile -t versions < <(bump_check_supported_versions)
if [[ ${#versions[@]} -eq 0 ]]; then
    echo "Can't check: no versions found in About/About.xml's <supportedVersions>." >&2
    exit 2
fi

# Prints <version>=<pin> for a RimWorld version and the Harmony version that Common.props pins for it.
pin_of() {
    local pin
    pin="$(dotnet msbuild "$UTILS_DIR/Common.props" -nologo -getItem:PackageReference "-property:RimWorldVersion=$1" |
        jq -r '.Items.PackageReference[] | select(.Identity == "Lib.Harmony") | .Version | gsub("[][]"; "")')" || pin=""
    echo "$1=$pin"
}
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT
for version in "${versions[@]}"; do
    pin_of "$version" >"$work_dir/$version" &
done
dotnet msbuild "$UTILS_DIR/Common.props" -nologo -getProperty:RimWorldVersion >"$work_dir/newest" &
curl --silent --fail --max-time 10 https://api.nuget.org/v3-flatcontainer/lib.harmony/index.json >"$work_dir/nuget" &
wait

pins=()
for version in "${versions[@]}"; do
    pin="$(<"$work_dir/$version")"
    if [[ "$pin" == "$version=" ]]; then
        echo "Can't check: no Lib.Harmony version found for RimWorld $version in Common.props." >&2
        exit 2
    fi
    pins+=("$pin")
done

if ! build_tool "$UTILS_DIR/HarmonyCheck/HarmonyCheck.csproj"; then
    echo "Can't check: HarmonyCheck doesn't build." >&2
    exit 2
fi
status=0
dotnet "$UTILS_DIR/HarmonyCheck/bin/Release/net10.0/HarmonyCheck.dll" "$PROJECT_DIR" "$harmony_mod" "${pins[@]}" || status=$?

newest_version="$(<"$work_dir/newest")"
for pin in "${pins[@]}"; do
    [[ "$pin" == "$newest_version="* ]] || continue
    # A pre-release comes before its release; sort -V only orders them so with a ~.
    newest="$(jq -r '.versions[]' "$work_dir/nuget" 2>/dev/null | sed 's/-/~/' | sort -V | tail -n 1 | sed 's/~/-/')" || newest=""
    if [[ -z "$newest" ]]; then
        echo "NuGet's newest Harmony couldn't be read."
    elif [[ "$newest" != "${pin#*=}" ]]; then
        echo "NuGet's newest Harmony is $newest. rimworld-utils' Common.props pins ${pin#*=} for RimWorld $newest_version."
    fi
done

case "$status" in
    0) ;;
    1) echo "An assembly uses Harmony API that players don't have. Use other API, or wait for an update of the Harmony mod." >&2 ;;
    *) status=2; echo "Not every version could be checked." >&2 ;;
esac
exit "$status"
}
