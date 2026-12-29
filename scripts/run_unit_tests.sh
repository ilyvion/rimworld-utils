#!/usr/bin/env bash

# Builds and runs a mod's unit tests that don't need a running game, for each RimWorld version: on
# .NET for 1.7, and on Mono, in a container, for earlier versions, whose Unity runs mods on a fork
# of Mono. The container image is only downloaded when there are tests to run on Mono.
#
# 1.7 has a modified .NET runtime, on which Harmony patches, string hashes and assembly loading
# behave differently. Where the game and the Harmony mod are installed, the tests for 1.7 run on
# that runtime, with that Harmony, and then on standard .NET with 'dotnet test'. Elsewhere, as in
# CI, they run only on standard .NET. The output says which ones ran them, and which failed.
#
# Compiling waits until no other script is compiling a mod (build_lock_lib.sh).
#
# Run it as scripts/run_unit_tests.sh, through the project's scripts symlink to
# rimworld-utils/scripts. The add-unit-tests skill sets up a mod for it.
#
# A unit test project is a Source/*/*.UnitTests.csproj that references xunit and builds to
# bin/<version>. In-game test projects (<Mod>.Tests) are run by run_tests.sh instead.
#
# Usage: run_unit_tests.sh [--list] [--filter <text>] [--configuration <name>] [--no-dependencies]
#                          [--standard-dotnet] [--property <name>=<value>]... [<version>...]
# - --list: Only print the unit test projects, one per line. Prints nothing if there are none.
# - --filter: Run only the tests whose full name contains <text>.
# - --configuration: The build configuration. Defaults to Debug.
# - --no-dependencies: Test the mod as it was last built, without building it.
# - --standard-dotnet: Run the tests for 1.7 only on standard .NET, as CI does, also where the game
#   is installed.
# - --property: Passed to dotnet. Can be repeated.
# - <version>: Defaults to every version in About/About.xml's <supportedVersions>.
#
# Environment:
# - OBJ_DIR: Folder, relative to each project, that holds intermediate output as <OBJ_DIR>/<version>.
# - CONTAINER_ENGINE: podman or docker. Defaults to podman if it is installed.
#
# Exits with 0 if every test passed or there is no unit test project, with 1 if a build or test
# failed for any version, and with 2 on a usage error or without ripgrep.
#
# Tests: scripts/unit-tests-tests/test_run_unit_tests.py

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

MONO_IMAGE=docker.io/library/mono:6.12

# Logical, not physical (cd -P), so the project is the folder holding the scripts symlink.
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck source=build_lock_lib.sh
source scripts/build_lock_lib.sh
# shellcheck source=lib.sh
source scripts/lib.sh
require_rg 2

usage_error() {
    echo "$1" >&2
    exit 2
}

list=false
filter=
configuration=Debug
standard_dotnet=false
properties=()
versions=()
while [[ $# -gt 0 ]]; do
    case $1 in
        --list) list=true ;;
        --filter | --configuration | --property)
            [[ $# -ge 2 ]] || usage_error "$1 needs a value"
            case $1 in
                --filter) filter=$2 ;;
                --configuration) configuration=$2 ;;
                --property) properties+=(--property "$2") ;;
            esac
            shift
            ;;
        --no-dependencies) properties+=(--property "BuildProjectReferences=false") ;;
        --standard-dotnet) standard_dotnet=true ;;
        -*) usage_error "Unknown option: $1" ;;
        *) versions+=("$1") ;;
    esac
    shift
done

shopt -s nullglob
projects=()
for project in Source/*/*.UnitTests.csproj; do
    if rg -q 'Include="xunit"' "$project"; then
        projects+=("$project")
    fi
done

if $list; then
    [[ ${#projects[@]} -eq 0 ]] || printf '%s\n' "${projects[@]}"
    exit 0
fi
if [[ ${#projects[@]} -eq 0 ]]; then
    echo "No unit test project (Source/*/*.UnitTests.csproj with xunit); nothing to run."
    exit 0
fi

if [[ ${#versions[@]} -eq 0 ]]; then
    mapfile -t versions < <(
        sed -n '/<supportedVersions>/,/<\/supportedVersions>/s:.*<li>\s*\([0-9.]*\)\s*</li>.*:\1:p' About/About.xml |
            sort -V
    )
fi
if [[ ${#versions[@]} -eq 0 ]]; then
    echo "No versions found in About/About.xml <supportedVersions>." >&2
    exit 1
fi

container_engine=${CONTAINER_ENGINE:-$(command -v podman || command -v docker || true)}

# Whether the version runs mods on .NET (1.7 and later) rather than on Mono.
runs_on_dotnet() {
    [[ $(printf '%s\n' 1.7 "$1" | sort -V | head -n 1) == 1.7 ]]
}

# run_tests <project> <version> <dotnet argument>...
run_tests() {
    local project=$1 version=$2
    shift 2
    local assembly missing result=0
    assembly=$(basename "$project" .csproj)
    if [[ $version == 1.7 ]] && ! $standard_dotnet; then
        if missing=$(scripts/run_on_game_runtime.sh --check 2>&1); then
            echo "Running on the game's own .NET runtime."
            if ! scripts/run_on_game_runtime.sh --files "$(dirname "$project")/bin/$version" \
                "$(dirname "$(readlink -f scripts)")/UnitTestRunner/UnitTestRunner.csproj" \
                "$assembly.dll" ${filter:+"$filter"}; then
                echo "Failed on the game's own .NET runtime." >&2
                result=1
            fi
        else
            echo "Can't run on the game's own .NET runtime: $missing"
        fi
    fi
    if runs_on_dotnet "$version"; then
        echo "Running on standard .NET."
        if ! dotnet test --no-build --nologo "$@" \
            ${filter:+--filter "FullyQualifiedName~$filter"} "$project"; then
            echo "Failed on standard .NET, which CI uses." >&2
            result=1
        fi
        return "$result"
    fi

    if [[ -z $container_engine ]]; then
        echo "Running the tests for RimWorld $version needs podman or docker." >&2
        return 1
    fi
    # Mono writes a byte order mark to stdout and stderr when xunit sets the output encoding; sed
    # removes them.
    "$container_engine" run --rm --security-opt label=disable \
        --volume "$PWD/$(dirname "$project")/bin/$version:/tests:ro" "$MONO_IMAGE" \
        mono --debug /tests/xunit.console.exe "/tests/$assembly.dll" -noshadow -nologo \
        ${filter:+-method "*$filter*"} 2>&1 | LC_ALL=C sed -u 's/\xEF\xBB\xBF//g'
}

failed=()
for version in "${versions[@]}"; do
    dotnet_args=(--configuration "$configuration" --property "RimWorldVersion=$version")
    dotnet_args+=("${properties[@]}")
    if [[ -n ${OBJ_DIR:-} ]]; then
        dotnet_args+=(--property "BaseIntermediateOutputPath=$OBJ_DIR/$version/")
    fi
    for project in "${projects[@]}"; do
        echo "=== $(basename "$project" .csproj), RimWorld $version ==="
        if ! with_build_lock dotnet build --nologo --verbosity quiet "${dotnet_args[@]}" "$project" ||
            ! run_tests "$project" "$version" "${dotnet_args[@]}"; then
            failed+=("$version")
        fi
    done
done

if [[ ${#failed[@]} -gt 0 ]]; then
    echo "Failed for RimWorld: ${failed[*]}" >&2
    exit 1
fi
echo "Passed for RimWorld: ${versions[*]}"
exit
}
