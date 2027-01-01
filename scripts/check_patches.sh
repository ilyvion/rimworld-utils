#!/usr/bin/env bash
# Checks that the methods, fields and properties which this mod patches with Harmony or looks up with
# AccessTools exist, and that the patches fit their originals. A wrong one compiles, and then fails in the
# game. It finds the project from its own path, so call it through the project's scripts symlink
# (scripts/check_patches.sh).
#
# Usage: scripts/check_patches.sh [version...]
#
# For each given RimWorld version, or else each supported one, it reads the assemblies in
# <version>/Assemblies and Integrations/*/<version>/Assemblies as last built, without the test assemblies,
# and looks in the references that they were built with. It prints for each assembly:
# - 'error': a method, field or property that doesn't exist, a patch of an abstract method, or a patch
#   parameter that the original method lacks.
# - 'not checked': a target that is only known at runtime, that is in an assembly that isn't a reference of
#   the project, or that wasn't found in a reference assembly such as the framework's on 1.7, which can lack
#   private members. It doesn't fail the check.
# - 'expected': a lookup that finds nothing, as a comment says. It doesn't fail the check.
#
# For a lookup that is meant to find nothing on some versions, name them in a comment on the line above the
# statement: // PatchCheck: missing on 1.4, 1.5
#
# Exit codes:
#   0  no errors, or the mod has no code
#   1  there are errors
#   2  it couldn't be checked: a version isn't built, or was built without the list of references that
#      Common.targets writes, or PatchCheck failed
#   4  usage error, or no ripgrep
#
# Tests: scripts/bump-version-tests/patches.sh, PatchCheck.Tests, scripts/build-tests/test_reference_list.py

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
UTILS_DIR="$(cd "$(dirname "$(readlink -f "$SCRIPT")")/.." && pwd)"
# shellcheck source=scripts/lib.sh
source "$UTILS_DIR/scripts/lib.sh"
# shellcheck source=scripts/build_lock_lib.sh
source "$UTILS_DIR/scripts/build_lock_lib.sh"
require_rg

versions=()
for arg in "$@"; do
    case "$arg" in
        -h|--help) sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "$SCRIPT"; exit 0 ;;
        [0-9]*.[0-9]*) versions+=("$arg") ;;
        *) echo "Unknown argument: $arg" >&2; exit 4 ;;
    esac
done

enter_mod "$(dirname "$SCRIPT")/.."
# The lists of references have paths without links.
mod_dir="$(pwd -P)"

mapfile -t projects < <(find Source -maxdepth 2 -name '*.csproj' 2>/dev/null)
if [[ ${#projects[@]} -eq 0 ]]; then
    echo "The mod has no code, so it patches nothing."
    exit 0
fi
if [[ ${#versions[@]} -eq 0 ]]; then
    mapfile -t versions < <(supported_versions About/About.xml)
fi
if [[ ${#versions[@]} -eq 0 ]]; then
    echo "Can't check: no versions found in About/About.xml's <supportedVersions>." >&2
    exit 2
fi

project="$UTILS_DIR/PatchCheck/PatchCheck.csproj"
if ! build_output="$(with_build_lock dotnet build "$project" --configuration Release -nologo 2>&1)"; then
    echo "$build_output" >&2
    echo "Can't check: PatchCheck doesn't build." >&2
    exit 2
fi
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT

# Checks an assembly with the list of references $2, for version $1. Returns PatchCheck's exit code, or 2 if
# it crashed.
check_assembly() {
    local status=0
    tail -n +2 "$2" >"$work_dir/references"
    dotnet "$UTILS_DIR/PatchCheck/bin/Release/net10.0/PatchCheck.dll" \
        "$(head -n 1 "$2")" "$work_dir/references" "$1" "$mod_dir" || status=$?
    [[ "$status" == [01] ]] || status=2
    return "$status"
}

has_errors=false
is_incomplete=false
for version in "${versions[@]}"; do
    # The lists of this version's assemblies, by the assembly's path.
    declare -A lists=()
    for list in Source/obj/references/"$version"/*.txt Source/*/obj/references/"$version"/*.txt; do
        [[ -f "$list" ]] || continue
        lists["$(head -n 1 "$list")"]="$list"
    done
    checked=0
    for assembly in "$mod_dir/$version/Assemblies"/*.dll "$mod_dir/Integrations"/*/"$version"/Assemblies/*.dll; do
        name="$(basename "$assembly" .dll)"
        [[ -f "$assembly" && "$name" != *.Tests && "$name" != *.UnitTests ]] || continue
        if [[ -z "${lists["$assembly"]:-}" ]]; then
            # Other files are libraries that the mod ships.
            if printf '%s\n' "${projects[@]}" | rg -qF "/$name.csproj"; then
                echo "$version: can't check $name: its last build left no list of its references. Build the mod again." >&2
                is_incomplete=true
            fi
            continue
        fi
        checked=$((checked + 1))
        echo "$version: $name"
        status=0
        check_assembly "$version" "${lists["$assembly"]}" || status=$?
        case "$status" in
            0) ;;
            1) has_errors=true ;;
            *) is_incomplete=true ;;
        esac
    done
    if [[ "$checked" == 0 ]]; then
        echo "$version: can't check: no assembly of the mod was found with a list of its references. Build it with scripts/build_all.sh." >&2
        is_incomplete=true
    fi
    unset lists
done

if $has_errors; then
    echo "A patch or lookup has an error. Correct it, or if a lookup is meant to find nothing on some versions, say so in a comment (scripts/check_patches.sh --help)." >&2
    exit 1
fi
if $is_incomplete; then
    echo "Not everything could be checked." >&2
    exit 2
fi
exit 0
}
