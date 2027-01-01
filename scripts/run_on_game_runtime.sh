#!/usr/bin/env bash
# Runs a small program on the .NET runtime of the installed RimWorld 1.7, with the Harmony mod's Harmony,
# without starting the game. The game's runtime is a modified .NET 10, so Harmony patches, string hashes,
# assembly loading and more behave differently on it than with 'dotnet run'. Use it to check a claim about
# the runtime or Harmony on 1.7.
#
# Usage: scripts/run_on_game_runtime.sh [--files <folder>] <file.cs> [<argument>...]
#        scripts/run_on_game_runtime.sh [--files <folder>] <project.csproj> [<argument>...]
#        scripts/run_on_game_runtime.sh --check
#
# - --files: Also put this folder's files next to the program, which can then load the assemblies in it. The
#   game's, the Harmony mod's and the program's own files of the same name are used instead of them.
# - --check: Run nothing, and exit with 0 if a program could run: the game, the Harmony mod and jq are installed.
#
# The arguments are passed to the program, which runs in the current folder.
#
# A .cs file is a whole program, with a Main or top-level statements. It can use Assembly-CSharp, UnityStubs,
# the Waylith assemblies and 0Harmony. For more than one file or assembly, make a project for net10.0 with
# <OutputType>Exe</OutputType>. It gets the properties GameDir, the game's folder, and HarmonyDir, the folder
# of 0Harmony.dll, for <Reference Include="$(HarmonyDir)/0Harmony.dll" Private="false" />. Don't use it for a
# mod's own projects: it builds into their obj/ and compiles with other properties than build.sh. A mod's unit
# tests run on this runtime with run_unit_tests.sh.
#
# As in the game, Harmony patches through the runtime, which the Harmony mod sets up; GameRuntime/ does that
# before the program starts. What needs a running game or engine isn't there: no mods, defs, textures or GUI.
# Everything is built with optimizations, like a release. Compiling waits until no other script is compiling
# a mod (build_lock_lib.sh).
#
# Environment:
#   STEAM_COMMON     the Steam install's steamapps/common folder (default: the Flatpak Steam's)
#   HARMONY_MOD_DIR  the Harmony mod's folder (default: the one in that Steam install's Workshop content)
#
# Exit codes: the program's own, or 125 if it couldn't be run: a usage error, a build error, or the game for
# Linux, the Harmony mod or jq isn't installed.
#
# Tests: scripts/game-runtime-tests/test_run_on_game_runtime.py

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

fail() {
    echo "$1" >&2
    exit 125
}

files=
if [[ "${1:-}" == --files ]]; then
    [[ -d "${2:-}" ]] || fail "--files needs a folder."
    files="$(realpath "$2")"
    shift 2
fi
case "${1:-}" in
    -h | --help)
        sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"
        exit 0
        ;;
    --check) ;;
    *.cs | *.csproj) [[ -f "$1" ]] || fail "No such file: $1" ;;
    *) fail "Usage: run_on_game_runtime.sh [--files <folder>] <file.cs or project.csproj> [<argument>...]" ;;
esac
utils="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
# shellcheck source=build_lock_lib.sh
source "$utils/scripts/build_lock_lib.sh"
common="${STEAM_COMMON:-$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common}"
game="$common/RimWorld"
harmony="${HARMONY_MOD_DIR:-$(dirname "$common")/workshop/content/294100/2009463077}/1.7/Assemblies"
[[ -f "$game/libcoreclr.so" && -f "$game/RimWorld.runtimeconfig.json" ]] ||
    fail "RimWorld 1.7 for Linux isn't installed in $game."
[[ -f "$harmony/0Harmony.dll" && -f "$harmony/HarmonyMod.RuntimeIL.dll" ]] ||
    fail "The Harmony mod for 1.7 isn't installed in $harmony."
command -v jq >/dev/null || fail "jq isn't installed."
[[ "$1" != --check ]] || exit 0

program="$(realpath "$1")"
shift

work="$(mktemp -d -t game-runtime.XXXXXX)"
trap 'rm -rf "$work"' EXIT
mkdir "$work/app"

# build <project> <dotnet argument>...
build() {
    local output
    output="$(dotnet build "$@" --configuration Release -nologo 2>&1)" ||
        fail "$output"$'\n'"$(basename "$1") doesn't build."
}

if [[ "$program" == *.cs ]]; then
    mkdir "$work/source"
    ln -s "$program" "$work/source/Program.cs"
    program="$work/source/Program.csproj"
    cat >"$program" <<'EOF'
<Project Sdk="Microsoft.NET.Sdk">
    <PropertyGroup>
        <OutputType>Exe</OutputType>
        <TargetFramework>net10.0</TargetFramework>
        <LangVersion>latest</LangVersion>
        <Nullable>enable</Nullable>
        <ImplicitUsings>enable</ImplicitUsings>
        <AllowUnsafeBlocks>true</AllowUnsafeBlocks>
    </PropertyGroup>
    <ItemGroup>
        <Reference Include="$(GameDir)/Assembly-CSharp.dll" Private="false" />
        <Reference Include="$(GameDir)/UnityStubs.dll" Private="false" />
        <Reference Include="$(GameDir)/Waylith*.dll" Private="false" />
        <Reference Include="$(HarmonyDir)/0Harmony.dll" Private="false" />
    </ItemGroup>
</Project>
EOF
fi
build_all() {
    build "$utils/GameRuntime/GameRuntime.csproj"
    # A copy, since another script can build the original while the program loads it.
    cp "$utils/GameRuntime/bin/Release/net10.0/GameRuntime.dll" "$work/"
    build "$program" --output "$work/build" "-property:GameDir=$game" "-property:HarmonyDir=$harmony"
}
# Not in build, which captures the output and with it the message about waiting.
with_build_lock build_all

configs=("$work"/build/*.runtimeconfig.json)
[[ -f "${configs[0]}" && ${#configs[@]} -eq 1 ]] || fail "$(basename "$program") doesn't build one program."
name="$(basename "${configs[0]}" .runtimeconfig.json)"

# The host takes a folder without a .deps.json as self-contained: every assembly in it can be loaded. The
# game's and the Harmony mod's files go in first, since the build's copies of them may be other versions.
for file in "$game"/*.dll "$game"/*.so*; do
    [[ "$file" == */RimWorld.dll ]] || ln -s "$file" "$work/app/"
done
ln -s "$harmony/0Harmony.dll" "$harmony/HarmonyMod.RuntimeIL.dll" "$work/app/"
for file in "$work"/build/*; do
    [[ "$file" == *.deps.json || -e "$work/app/$(basename "$file")" ]] || cp -R "$file" "$work/app/"
done
if [[ -n "$files" ]]; then
    for file in "$files"/*; do
        [[ "$file" == *.deps.json || -e "$work/app/$(basename "$file")" ]] || ln -s "$file" "$work/app/"
    done
fi
# Without the settings for crash dumps, which go to the game's own crash reports.
jq '.runtimeOptions.configProperties |= with_entries(
    select(.key | test("^System\\.Runtime\\.(Dbg|EnableCrashReport)") | not))' \
    "$game/RimWorld.runtimeconfig.json" >"$work/app/$name.runtimeconfig.json"

ulimit -c 0
status=0
DOTNET_STARTUP_HOOKS="$work/GameRuntime.dll" "$work/app/$name" "$@" || status=$?
exit "$status"
}
