#!/usr/bin/env bash
# Checks that a mod works in the RimWorld versions its in-game tests don't run on. For each version it
# builds and installs the mod and the user's own mods it depends on, starts the game with only the mod, the mods it depends on, Core and the
# expansions, waits for the main menu, opens the mod's settings windows, makes a small map, runs it for
# 2000 ticks, opens the mod's main tabs and quits. The run fails if the game logs an error on the way.
# It finds the project from its own path, so it must be called through the project's scripts symlink
# (scripts/smoke.sh).
#
# Each window is only drawn for some frames, with no clicks. A main tab that a player can't open, since
# its button is hidden and has no hotkey, or is disabled, is skipped, which the output says.
#
# Usage: scripts/smoke.sh [--timeout SECONDS] [--wait SECONDS] [VERSION...]
#
#   VERSION     1.3 to 1.6; default: the versions before 1.6 in About/About.xml's <supportedVersions>.
#               For 1.7 and later, use DevTools (run_tests.sh).
#   --timeout   How long each version's game may run (default 240). The build, which waits while
#               another mod is being compiled, installed or started, doesn't count.
#   --wait      How long to wait, before the first version, while another mod's game is running
#               (default 240; 0: not at all). Other mods' games then wait until the last version is done.
#
# An error counts whatever caused it, since a def error doesn't say which mod it is from. The exception
# is what the game logs about the About.xml of installed mods, active or not: 1.3 logs an error for
# every field that a newer version added. Only errors about the mod's own About.xml count. An
# IgnoreIfNoMatchingField="True" attribute on the field prevents them.
#
# Before 1.6, the game leaves out a def whose class doesn't exist without logging anything. The run
# reports those in the mod's files as errors itself, without looking at what XML patches change.
#
# The game runs on a hidden display, with a save data folder that is made anew for each run:
# .savedatafolder/smoke/<version>. After the run it holds SmokeTest.log (what the run reached, and each
# different error with its stack trace), Player.log, and launch-build.log (the build's output). A helper
# mod, built from rimworld-utils/SmokeTest, drives the game; it is in the Mods folder during the run.
#
# Exit codes, the first of these that any version had:
#   4    usage error
#   6    a game or launch for this project is already running; nothing started
#   7    another mod's game was still running after --wait; nothing started
#   3   a build failed, the game or a mod the tested mod depends on isn't installed, or the game never
#        started (e.g. Steam isn't running)
#   2    the game exited before the end of the run
#   124  timed out; the game was stopped
#   1    the game logged errors
#   0    every version passed

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
PROJECT_DIR="$(cd "$(dirname "$SCRIPT")/.." && pwd)"
UTILS_DIR="$(dirname "$(dirname "$(readlink -f "$SCRIPT")")")"
# shellcheck source=launch_lib.sh
source "$UTILS_DIR/scripts/launch_lib.sh"
# shellcheck source=build_lock_lib.sh
source "$UTILS_DIR/scripts/build_lock_lib.sh"
require_rg

TIMEOUT=240
WAIT="$GAME_LOCK_WAIT"
VERSIONS=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --timeout)
            TIMEOUT="${2:-}"
            if ! [[ "$TIMEOUT" =~ ^[1-9][0-9]*$ ]]; then
                echo "--timeout needs a number of seconds" >&2
                exit 4
            fi
            shift 2
            ;;
        --wait)
            WAIT="${2:-}"
            if ! [[ "$WAIT" =~ ^(0|[1-9][0-9]*)$ ]]; then
                echo "--wait needs a number of seconds" >&2
                exit 4
            fi
            shift 2
            ;;
        -h | --help)
            sed -n '2,/^$/s/^# \{0,1\}//p' "$SCRIPT"
            exit 0
            ;;
        1.[3-6]) VERSIONS+=("$1"); shift ;;
        1.[0-9]*)
            echo "RimWorld $1 can't be smoke-tested, only 1.3 to 1.6; run_tests.sh runs tests on 1.6 and later" >&2
            exit 4
            ;;
        *)
            echo "Unknown argument: $1" >&2
            exit 4
            ;;
    esac
done

cd "$PROJECT_DIR"
if [[ ! -f About/About.xml || ! -f .vscode/build_config.sh ]]; then
    echo "No About/About.xml and .vscode/build_config.sh in $PROJECT_DIR: run this through a mod's scripts symlink." >&2
    exit 4
fi
if [[ ${#VERSIONS[@]} -eq 0 ]]; then
    mapfile -t VERSIONS < <(supported_versions About/About.xml | rg -x "1\.[3-5]")
    if [[ ${#VERSIONS[@]} -eq 0 ]]; then
        echo "The mod supports no version before 1.6, so there is nothing to smoke-test."
        exit 0
    fi
fi

MOD_NAME=""
VARS="$(build_config_vars MOD_NAME STEAM_COMMON GAMES_DIR RIMWORLD_EXECUTABLE)"
eval "$VARS"
CONFIGURED_EXECUTABLE="$RIMWORLD_EXECUTABLE"
: "${MOD_NAME:?MOD_NAME is not set in .vscode/build_config.sh}"
PACKAGE_ID="$(python3 "$UTILS_DIR/scripts/smoke_mods.py" id .)" || exit 3
HELPER_ID="ilyvion.smoketest.$PACKAGE_ID"

# Whether a game runs with a save data folder whose path starts with $1.
game_running() {
    # The bracket keeps the pattern from matching the pgrep command line itself.
    flatpak-spawn --host pgrep -f -- "[-]savedatafolder=$1" >/dev/null 2>&1
}

if game_running "$PROJECT_DIR/.savedatafolder/" || launcher_running; then
    echo "A game or launch for this project is already running. Stop it with games_stop or scripts/run_tests.sh --stop <version> first." >&2
    exit 6
fi
take_game_lock "$WAIT" "RimWorld ${VERSIONS[*]}, a smoke run" || exit

LAUNCHER_PID=""
HELPER_MOD=""
clean_up() {
    if [[ -n "$LAUNCHER_PID" ]] && kill "$LAUNCHER_PID" 2>/dev/null; then
        wait "$LAUNCHER_PID" 2>/dev/null || true
        # gabs-launch.sh only asks the game to stop, and a game that hangs may not.
        local deadline=$((SECONDS + 10))
        while game_running "$SAVE_DIR"; do
            if ((SECONDS >= deadline)); then
                flatpak-spawn --host pkill -KILL -f -- "[-]savedatafolder=$SAVE_DIR" || true
                break
            fi
            sleep 0.5
        done
    fi
    LAUNCHER_PID=""
    [[ -z "$HELPER_MOD" ]] || rm -rf -- "$HELPER_MOD"
    HELPER_MOD=""
}
trap clean_up EXIT
trap 'exit 130' INT TERM

# Builds the helper mod's assembly for the version in $1. Only the build's own output goes to the log, so
# that with_build_lock's message about waiting is shown.
build_helper() {
    dotnet build "$UTILS_DIR/SmokeTest/SmokeTest.csproj" --configuration Release --nologo \
        --verbosity quiet --property "RimWorldVersion=$1" \
        --property "BaseIntermediateOutputPath=obj/$1/" \
        --output "$HELPER_MOD/Assemblies" >"$SAVE_DIR/helper-build.log" 2>&1
}

# Makes the save data folder in SAVE_DIR and installs the helper mod, for the version in $1.
prepare() {
    local version=$1
    # find_game keeps an executable that is already set.
    RIMWORLD_EXECUTABLE="$CONFIGURED_EXECUTABLE"
    find_game "$version" || return 1
    local mods_dir="$STEAM_COMMON/RimWorld/Mods"
    local workshop="$STEAM_COMMON/../workshop/content/294100"

    rm -rf -- "$SAVE_DIR"
    mkdir -p "$SAVE_DIR/Config"
    # Not every mod's .savedatafolder has a .gitignore.
    echo '*' >"$PROJECT_DIR/.savedatafolder/smoke/.gitignore"
    if ! without_game_lock env OBJ_DIR="${OBJ_DIR:-obj/agent}" scripts/build.sh --dependencies "$version" \
        >"$SAVE_DIR/dependencies-build.log" 2>&1; then
        tail -n 40 "$SAVE_DIR/dependencies-build.log" >&2
        return 1
    fi
    python3 "$UTILS_DIR/scripts/smoke_mods.py" config . "$HELPER_ID" "$version" "$GAME_DIR" \
        "$mods_dir" "$workshop" >"$SAVE_DIR/Config/ModsConfig.xml" || return 1
    # With development mode on, the game checks all defs for errors.
    cat >"$SAVE_DIR/Config/Prefs.xml" <<'EOF'
<?xml version="1.0" encoding="utf-8"?>
<PrefsData>
  <volumeGame>0</volumeGame>
  <volumeMusic>0</volumeMusic>
  <screenWidth>1720</screenWidth>
  <screenHeight>1371</screenHeight>
  <fullscreen>False</fullscreen>
  <runInBackground>True</runInBackground>
  <devMode>True</devMode>
  <langFolderName>English</langFolderName>
</PrefsData>
EOF

    HELPER_MOD="$mods_dir/$MOD_NAME.SmokeTest"
    rm -rf -- "$HELPER_MOD"
    mkdir -p "$HELPER_MOD/About" "$HELPER_MOD/Assemblies"
    if ! without_game_lock with_build_lock build_helper "$version"; then
        cat "$SAVE_DIR/helper-build.log" >&2
        return 1
    fi
    cat >"$HELPER_MOD/About/About.xml" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<ModMetaData>
  <packageId>$HELPER_ID</packageId>
  <name>Smoke test of $MOD_NAME (temporary)</name>
  <author>rimworld-utils</author>
  <description>Drives a smoke test run. smoke.sh deletes it after the run.</description>
  <supportedVersions><li>$version</li></supportedVersions>
</ModMetaData>
EOF
}

# Prints a run's errors, without most of their stack traces, and returns the version's exit code.
report() {
    local log="$SAVE_DIR/SmokeTest.log" about_errors
    if [[ "$TIMED_OUT" == true && ! -f "$SAVE_DIR/Player.log" ]]; then
        echo "Timed out after $TIMEOUT s, before the game wrote Player.log; stopped the game. The end of launcher.log:"
        tail -n 20 "$SAVE_DIR/launcher.log"
        echo "Logs: $SAVE_DIR"
        return 124
    fi
    if [[ -f "$SAVE_DIR/launch-failed" ]]; then
        echo "The build or launch failed:"
        tail -n 40 "$SAVE_DIR/launch-build.log" "$SAVE_DIR/launcher.log"
        return 3
    fi
    if [[ ! -f "$SAVE_DIR/Player.log" ]]; then
        echo "The game never started:"
        tail -n 20 "$SAVE_DIR/launcher.log"
        return 3
    fi
    about_errors="$(python3 "$UTILS_DIR/scripts/smoke_mods.py" about-errors "$SAVE_DIR/Player.log" "$PACKAGE_ID")"
    if [[ -n "$about_errors" ]]; then
        echo "Errors about this mod's About.xml:"
        echo "$about_errors" | sed 's/^/  /'
    fi
    if [[ -f "$log" ]]; then
        # The first 6 lines of the first 20 errors, and of the one that made the game drop its mods.
        awk '
            /^    / { if (shown && ++lines < 6) print; next }
            /^Error: / {
                lines = 0
                shown = ++errors <= 20 || /^Error: Caught exception while loading play data/
                if (shown) print; else hidden++
                next
            }
            { shown = 0; print }
            END { if (hidden) print hidden " more errors are in SmokeTest.log" }
        ' "$log" | cut -c1-400
    fi
    echo "Logs: $SAVE_DIR"
    if [[ "$TIMED_OUT" == true ]]; then
        echo "Timed out after $TIMEOUT s; stopped the game."
        return 124
    fi
    if ! rg -q '^Smoke test finished\.' "$log" 2>/dev/null; then
        echo "The game exited before the end of the run. The end of Player.log:"
        tail -n 30 "$SAVE_DIR/Player.log" | cut -c1-400
        return 2
    fi
    if [[ -n "$about_errors" ]] || ! rg -q '^Smoke test finished\. Result: Passed$' "$log"; then
        return 1
    fi
}

run_version() {
    local version=$1 deadline
    SAVE_DIR="$PROJECT_DIR/.savedatafolder/smoke/$version"
    prepare "$version" || return 3

    TIMED_OUT=false
    deadline=$((SECONDS + TIMEOUT))
    SMOKE_SAVE_DIR="$SAVE_DIR" GABP_SERVER_PORT="" GAME_LOCK_FD="$GAME_LOCK_FD" "$PROJECT_DIR/scripts/gabs-launch.sh" \
        --rimworld-version "$version" "-smoketestmod=$PACKAGE_ID" \
        </dev/null >"$SAVE_DIR/launcher.log" 2>&1 &
    LAUNCHER_PID=$!
    while kill -0 "$LAUNCHER_PID" 2>/dev/null; do
        # gabs-launch.sh removes it just before it starts the game.
        [[ ! -e "$SAVE_DIR/launch-pending" ]] || deadline=$((SECONDS + TIMEOUT))
        if ((SECONDS >= deadline)); then
            TIMED_OUT=true
            break
        fi
        sleep 0.2
    done
    clean_up
    report
}

declare -A STATUS
for version in "${VERSIONS[@]}"; do
    echo "== RimWorld $version"
    # Not `run_version || status=$?`, which would turn off set -e inside it.
    set +e
    run_version "$version"
    STATUS[$version]=$?
    set -e
    clean_up
done

echo
for version in "${VERSIONS[@]}"; do
    case "${STATUS[$version]}" in
        0) result=passed ;;
        1) result="failed: the game logged errors" ;;
        2) result="failed: the game exited early" ;;
        3) result="failed: not started" ;;
        124) result="failed: timed out" ;;
        *) result="failed (exit code ${STATUS[$version]})" ;;
    esac
    echo "$version: $result"
done
for status in 3 2 124 1; do
    for version in "${VERSIONS[@]}"; do
        [[ "${STATUS[$version]}" != "$status" ]] || exit "$status"
    done
done
exit
}
