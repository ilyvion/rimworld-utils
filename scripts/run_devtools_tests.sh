#!/usr/bin/env bash
# Runs DevTools' own in-game tests, Test_DevTools/ in the DevTools checkout next to this repository. It makes
# a temporary mod with them, runs that with run_tests.sh, and deletes it again, also from the game's Mods
# folder. It works on that checkout whatever the current folder, and can be called from anywhere.
#
# Usage: scripts/run_devtools_tests.sh [--filter EXPR] [--seed N] [--wait SECONDS] [VERSION...]
#
#   VERSION         1.6 or 1.7; default: both, one after the other, which takes a few minutes.
#   --filter EXPR   DevTools filter expression, e.g. 'class == Test_Retry'. Default: all tests.
#   --seed N, --wait SECONDS   as for run_tests.sh.
#
# Only one game runs at a time, so this waits for another mod's game like any test run. If a version's tests
# don't pass, its logs are copied to a folder in the temporary directory, which the output names.
#
# Exit codes:
#   0  the tests passed on every version
#   1  on at least one version, a test failed, or the build or the run did
#   2  a version's tests couldn't be run: the DevTools checkout or that version of the game is missing,
#      another mod's game was still running, or another run_devtools_tests.sh is
#   4  usage error
#
# Tests: scripts/devtools-tests-tests/test_run_devtools_tests.py

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -uo pipefail

UTILS_DIR="$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")"
# shellcheck source=launch_lib.sh
source "$UTILS_DIR/scripts/launch_lib.sh"
require_rg

usage_error() {
    echo "$1" >&2
    exit 4
}

RUN_ARGS=()
VERSIONS=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --filter | --seed | --wait)
            [[ -n "${2:-}" ]] || usage_error "$1 needs a value"
            RUN_ARGS+=("$1" "$2")
            shift 2
            ;;
        -h | --help)
            sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        1.6 | 1.7) VERSIONS+=("$1"); shift ;;
        *) usage_error "Unknown argument: $1 (the versions are 1.6 and 1.7)" ;;
    esac
done
[[ ${#VERSIONS[@]} -gt 0 ]] || VERSIONS=(1.7 1.6)

CHECKOUTS="$(dirname "$UTILS_DIR")"
DEVTOOLS="$CHECKOUTS/Third-Party/DevTools"
if [[ ! -f "$DEVTOOLS/DevTools/DevTools.csproj" || ! -d "$DEVTOOLS/Test_DevTools" ]]; then
    echo "Missing checkout: $DEVTOOLS" >&2
    exit 2
fi
declare -A GAME_DIRS=()
for version in "${VERSIONS[@]}"; do
    # In a subshell, since find_game sets variables that its next call would use.
    GAME_DIRS[$version]="$(find_game "$version" && echo "$GAME_DIR")" || exit 2
done

MOD_NAME=DevToolsOwnTests
# The functions in launch_lib.sh work on this folder. It has no .git, so that other mods' builds ignore it.
PROJECT_DIR="$CHECKOUTS/.devtools-own-tests"
set_steam_common
MODS_DIR="$STEAM_COMMON/RimWorld/Mods"

LOCK_FILE="$HOME/.cache/rimworld-utils/devtools-tests-lock"
mkdir -p "$(dirname "$LOCK_FILE")"
exec {LOCK}>>"$LOCK_FILE"
if ! flock --nonblock "$LOCK"; then
    echo "Nothing was started, because another run_devtools_tests.sh is running." >&2
    exit 2
fi

# The run_tests.sh that is going.
RUN_PID=""

# Stops what still runs in the temporary mod, such as after this script was killed, and deletes the mod.
# shellcheck disable=SC2317,SC2329 # also called by the trap
remove_mod() {
    local version pid group deadline
    # The current folder is the mod's, and a program can't start in a folder that is gone.
    cd "$CHECKOUTS" || return
    # It would launch a game that was stopped again.
    [[ -z "$RUN_PID" ]] || kill -- "-$RUN_PID" 2>/dev/null
    if [[ -d "$PROJECT_DIR" ]]; then
        for version in 1.6 1.7; do
            [[ ! -d "$PROJECT_DIR/.savedatafolder/$version" ]] \
                || "$PROJECT_DIR/scripts/run_tests.sh" --stop "$version" >/dev/null 2>&1 {LOCK}>&-
        done
        # A launcher that is still building has no game to stop. run_tests.sh gives it a process group of its own.
        deadline=$((SECONDS + 20))
        while launcher_running && ((SECONDS < deadline)); do
            for pid in $(pgrep -f 'gabs-launch[.]sh'); do
                [[ "$(readlink "/proc/$pid/cwd" 2>/dev/null)" == "$PROJECT_DIR" ]] || continue
                group="$(ps -o pgid= -p "$pid" | tr -d ' ')"
                [[ -z "$group" ]] || kill -- "-$group" 2>/dev/null
            done
            sleep 0.5
        done
        rm -rf -- "$PROJECT_DIR"
    fi
    if [[ -d "$MODS_DIR/$MOD_NAME" ]]; then
        # Another mod's build or starting game may be reading the folder.
        flock --timeout 60 "$MODS_DIR/.install-lock" true
        rm -rf -- "${MODS_DIR:?}/$MOD_NAME"
    fi
}

make_mod() {
    local version
    mkdir -p "$PROJECT_DIR/About" "$PROJECT_DIR/.vscode" "$PROJECT_DIR/Source/DevTools.Tests"
    cd "$PROJECT_DIR" || return 1
    ln -s "$UTILS_DIR/scripts" scripts

    cat >.vscode/build_config.sh <<EOF
MOD_NAME="$MOD_NAME"
TARGET="$MODS_DIR/$MOD_NAME"
EOF

    cat >About/About.xml <<'EOF'
<?xml version="1.0" encoding="utf-8"?>
<ModMetaData>
    <packageId>ilyvion.devtoolsowntests</packageId>
    <name>DevTools' own tests (temporary)</name>
    <author>ilyvion</author>
    <description>Made by run_devtools_tests.sh, which deletes it after the run.</description>
    <supportedVersions>
        <li>1.6</li>
        <li>1.7</li>
    </supportedVersions>
</ModMetaData>
EOF

    cat >Directory.Build.props <<EOF
<Project>
    <Import Project="$UTILS_DIR/Common.props" />
</Project>
EOF
    cat >Directory.Build.targets <<EOF
<Project>
    <Import Project="$UTILS_DIR/Common.targets" />
</Project>
EOF

    # The tests use DevTools' internals, which only an assembly with this name can, and Assert calls are
    # compiled out without UNITY_ASSERTIONS. The code follows the rules of its own repository, not a mod's.
    cat >Source/DevTools.Tests/DevTools.Tests.csproj <<EOF
<Project Sdk="Microsoft.NET.Sdk">
    <PropertyGroup>
        <RootNamespace>DevTools</RootNamespace>
        <AssemblyName>Test_DevTools</AssemblyName>
        <DefineConstants>\$(DefineConstants);UNITY_ASSERTIONS</DefineConstants>
        <LangVersion>preview</LangVersion>
        <Nullable>disable</Nullable>
        <GenerateDocumentationFile>false</GenerateDocumentationFile>
        <EnforceCodeStyleInBuild>false</EnforceCodeStyleInBuild>
        <EnableNETAnalyzers>false</EnableNETAnalyzers>
    </PropertyGroup>
    <ItemGroup>
        <Compile Include="$DEVTOOLS/Test_DevTools/*.cs" LinkBase="Test_DevTools" />
        <!-- DevTools has no result stream on 1.6 -->
        <Compile
            Remove="$DEVTOOLS/Test_DevTools/Test_TcpBridge.cs"
            Condition="'\$(RimWorldVersion)' == '1.6'"
        />
        <!-- The shared global usings have a second Priority -->
        <Using Include="DevTools.Testing.Priority" Alias="Priority" />
        <ProjectReference
            Include="$DEVTOOLS/DevTools/DevTools.csproj"
            AdditionalProperties="RimWorldVersion=\$(RimWorldVersion);OutDir=$PROJECT_DIR/\$(RimWorldVersion)/Assemblies/"
        >
            <CopyLocal>False</CopyLocal>
            <Private>false</Private>
        </ProjectReference>
    </ItemGroup>
</Project>
EOF

    cat >"$MOD_NAME.sln" <<'EOF'

Microsoft Visual Studio Solution File, Format Version 12.00
Project("{9A19103F-16F7-4668-BE54-9A1E7A4F7556}") = "DevTools.Tests", "Source\DevTools.Tests\DevTools.Tests.csproj", "{6C1F4B0E-52B4-4C0B-9C55-0B7E1D5B7A11}"
EndProject
Global
	GlobalSection(SolutionConfigurationPlatforms) = preSolution
		Debug|Any CPU = Debug|Any CPU
	EndGlobalSection
	GlobalSection(ProjectConfigurationPlatforms) = postSolution
		{6C1F4B0E-52B4-4C0B-9C55-0B7E1D5B7A11}.Debug|Any CPU.ActiveCfg = Debug|Any CPU
		{6C1F4B0E-52B4-4C0B-9C55-0B7E1D5B7A11}.Debug|Any CPU.Build.0 = Debug|Any CPU
	EndGlobalSection
EndGlobal
EOF

    scripts/setup_savedata.sh "${VERSIONS[@]}" >/dev/null || return 1
    for version in "${VERSIONS[@]}"; do
        # DevTools needs Harmony, which takes the place of the helper mod of a smoke run.
        scripts/smoke_mods.py config . brrainz.harmony "$version" "${GAME_DIRS[$version]}" "$MODS_DIR" \
            >".savedatafolder/$version/Config/ModsConfig.xml" || return 1
    done
}

trap remove_mod EXIT
# What a killed run left behind.
remove_mod
if ! make_mod; then
    echo "Could not make the temporary mod in $PROJECT_DIR" >&2
    exit 1
fi

result=0
summary=()
for version in "${VERSIONS[@]}"; do
    echo "== DevTools' own tests on RimWorld $version"
    # In the background, so that a signal to this script doesn't wait for it, and with a process group of its
    # own, so that remove_mod can stop all of it. The build servers that dotnet leaves running must not inherit
    # the lock.
    setsid scripts/run_tests.sh "${RUN_ARGS[@]}" "$version" {LOCK}>&- &
    RUN_PID=$!
    wait "$RUN_PID"
    status=$?
    RUN_PID=""
    case "$status" in
        0)
            summary+=("RimWorld $version: passed")
            continue
            ;;
        4) exit 4 ;;
        7)
            summary+=("RimWorld $version: not run, because another game is running")
            [[ "$result" != 0 ]] || result=2
            continue
            ;;
    esac
    result=1
    # After a timeout the game still runs, and would go on writing to them.
    [[ "$status" != 124 ]] || scripts/run_tests.sh --stop "$version" {LOCK}>&-
    logs="$(mktemp -d -t "devtools-tests-$version.XXXXXX")"
    for log in ".savedatafolder/$version"/*.log ".savedatafolder/$version/earlier-launches"; do
        [[ ! -e "$log" ]] || cp -R -- "$log" "$logs/"
    done
    summary+=("RimWorld $version: failed (exit code $status of run_tests.sh); its logs are now in $logs")
done
printf '%s\n' "" "${summary[@]}"
exit "$result"
}
