#!/usr/bin/env bash
# Runs a mod's in-game tests and prints the result, in one call: launches gabs-launch.sh in the
# background (without GABS) and waits with wait_for_test_runner.sh. It finds the project from its own
# path, so it must be called through the project's scripts symlink (scripts/run_tests.sh).
#
# Usage: scripts/run_tests.sh [--filter EXPR] [[--suite] --plan NAME...] [--seed N] [--timeout SECONDS]
#                             [--wait SECONDS] [--keep-running] [VERSION]
#        scripts/run_tests.sh --stop [VERSION]
#        scripts/run_tests.sh --slowest [VERSION]
#        scripts/run_tests.sh --flaky [VERSION]
#
#   VERSION         The RimWorld version to build and launch; default RIMWORLD_VERSION from
#                   .vscode/build_config.sh, else 1.7.
#   --filter EXPR   DevTools filter expression (--where), e.g. 'class == FooTests || method == Bar'.
#   --seed N        DevTools only: use run seed N (printed with a failed run's failures) instead of a
#                   random one, to repeat a failure that depends on random rolls.
#   --plan NAME     Run the DevTools test plan TestPlans/NAME.xml instead of the unit tests. Can be given
#                   several times: the same game then runs the plans one after the other. Doesn't use
#                   --filter: each job's tests are chosen by the --where in its commandLineArgs.
#   --suite         With --plan, run the unit tests too, in the same game before the plans.
#   --timeout       Passed to wait_for_test_runner.sh. Default 590, less the time spent waiting for
#                   another mod's game (at least 300), so that the call stays under 10 minutes.
#   --wait SECONDS  How long to wait while another mod's game is running (default 240; 0: not at all).
#                   Doesn't count towards --timeout.
#   --keep-running  RimTest Redux only: leave the game running at the main menu after the run.
#   --stop          Stop this project's game for VERSION, as games_stop would, and exit.
#   --slowest       DevTools only: list the slowest tests of the runs recorded for VERSION, and exit (with
#                   1 if there are none). Starts no game.
#   --flaky         The same for the tests that both passed and failed with the same code.
#
# Exit codes are wait_for_test_runner.sh's, plus:
#   6  a game or launch for this project is already running (GABS-launched or not); nothing started
#   7  another mod's game was still running after --wait; nothing started
#
# A DevTools game quits by itself at the end of the run, and this script returns once it has. On exit
# code 5 this script stops the game; on 124 it leaves it running. RimTest Redux games are stopped after the run unless --keep-running.
# The launcher's own output is in .savedatafolder/<version>/run_tests.log.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
PROJECT_DIR="$(cd "$(dirname "$SCRIPT")/.." && pwd)"
# shellcheck source=launch_lib.sh
source "$PROJECT_DIR/scripts/launch_lib.sh"
require_rg

FILTER=""
PLANS=()
SUITE=false
SEED=""
TIMEOUT=""
WAIT="$GAME_LOCK_WAIT"
KEEP_RUNNING=false
STOP=false
REPORT=""
VERSION=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --filter) FILTER="${2:?--filter needs a value}"; shift 2 ;;
        --plan) PLANS+=("${2:?--plan needs a value}"); shift 2 ;;
        --suite) SUITE=true; shift ;;
        --timeout) TIMEOUT="${2:?--timeout needs a value}"; shift 2 ;;
        --wait) WAIT="${2:?--wait needs a value}"; shift 2 ;;
        --keep-running) KEEP_RUNNING=true; shift ;;
        --stop) STOP=true; shift ;;
        --slowest|--flaky) REPORT="${1#--}"; shift ;;
        --seed) SEED="${2:?--seed needs a value}"; shift 2 ;;
        -h|--help) sed -n '2,/^$/s/^# \{0,1\}//p' "$SCRIPT"; exit 0 ;;
        -*) echo "Unknown option: $1" >&2; exit 4 ;;
        *) VERSION="$1"; shift ;;
    esac
done

if [[ -z "$VERSION" ]]; then
    VERSION="$(default_rimworld_version "$PROJECT_DIR")" || exit 4
fi

SAVE_DIR="$PROJECT_DIR/.savedatafolder/$VERSION"
STOP_COMMAND="scripts/run_tests.sh --stop $VERSION"

if [[ -n "$REPORT" ]]; then
    exec "$PROJECT_DIR/scripts/test_history.py" "$REPORT" "$SAVE_DIR"
fi

# The bracket keeps the pattern from matching the pkill/pgrep command line itself.
GAME_PATTERN="[-]savedatafolder=$SAVE_DIR"

game_running() {
    flatpak-spawn --host pgrep -f -- "$GAME_PATTERN" >/dev/null 2>&1
}

# Ends the game; gabs-launch.sh then restores ModsConfig.xml and writes game-exited.
stop_game() {
    flatpak-spawn --host pkill -f -- "$GAME_PATTERN" || true
    local deadline=$((SECONDS + 30))
    while game_running && ((SECONDS < deadline)); do
        sleep 1
    done
    if game_running; then
        echo "The game for RimWorld $VERSION is still running 30 s after being told to stop." >&2
        return 1
    fi
}

if [[ "$STOP" == true ]]; then
    if ! game_running; then
        echo "No game for RimWorld $VERSION is running in $PROJECT_DIR."
        exit 0
    fi
    stop_game
    echo "Stopped the game for RimWorld $VERSION."
    exit 0
fi

FRAMEWORK="$(detect_test_framework "$PROJECT_DIR")"
if [[ -z "$FRAMEWORK" ]]; then
    echo "No test project referencing DevTools.csproj or RimTestRedux.csproj in $PROJECT_DIR/Source/*.Tests" >&2
    exit 4
fi
[[ ${#PLANS[@]} -gt 0 ]] || SUITE=true
if [[ "$FRAMEWORK" == RimTest && ( -n "$FILTER" || ${#PLANS[@]} -gt 0 || -n "$SEED" ) ]]; then
    echo "--filter, --plan and --seed need a DevTools test project" >&2
    exit 4
fi
if [[ -n "$SEED" && ! "$SEED" =~ ^[0-9]+$ ]]; then
    echo "--seed needs a non-negative whole number" >&2
    exit 4
fi
if ! [[ "$WAIT" =~ ^(0|[1-9][0-9]*)$ ]]; then
    echo "--wait needs a number of seconds" >&2
    exit 4
fi
# DevTools applies a plan run's --where to the plan's jobs, never to the tests the jobs' child games run.
if [[ -n "$FILTER" && "$SUITE" == false ]]; then
    echo "--filter can't be combined with --plan, except for the unit tests with --suite: a plan job's tests are chosen by the --where in its commandLineArgs in TestPlans/${PLANS[0]}.xml" >&2
    exit 4
fi

if game_running || launcher_running; then
    echo "A game or launch for this project is already running (started by GABS or run_tests.sh). Stop it with games_stop or $STOP_COMMAND first."
    exit 6
fi

VARS="$(build_config_vars STEAM_COMMON)"
eval "$VARS"
wait_start=$SECONDS
take_game_lock "$WAIT" "RimWorld $VERSION, a test run" || exit
waited=$((SECONDS - wait_start))
if [[ -z "$TIMEOUT" ]] && ((waited > 0)); then
    TIMEOUT=$((waited < 290 ? 590 - waited : 300))
fi

LAUNCH_ARGS=(--rimworld-version "$VERSION")
if [[ "$FRAMEWORK" == DevTools ]]; then
    LAUNCH_ARGS+=(--exit)
    # A --where belongs to the run before it.
    [[ "$SUITE" == false ]] || LAUNCH_ARGS+=(--test)
    [[ -z "$FILTER" ]] || LAUNCH_ARGS+=(--where "$FILTER")
    for plan in "${PLANS[@]}"; do
        LAUNCH_ARGS+=(--test-plan "$plan")
    done
fi

WAIT_ARGS=()
[[ "$SUITE" == true ]] || WAIT_ARGS+=(--plan)
[[ -n "$TIMEOUT" ]] && WAIT_ARGS+=(--timeout "$TIMEOUT")
WAIT_ARGS+=("$VERSION")

# Mark the launch as pending before the launcher starts, so the wait can't read the previous run's
# game-exited/launch-failed. If the launcher dies before its own exit trap is set up, the wrapper
# turns the leftover launch-pending into launch-failed.
mkdir -p "$SAVE_DIR"
rm -f "$SAVE_DIR/launch-failed" "$SAVE_DIR/game-exited"
touch "$SAVE_DIR/launch-pending"
(
    cd "$PROJECT_DIR"
    [[ -n "$SEED" ]] && export TEST_RAND_SEED="$SEED"
    export GAME_LOCK_FD
    exec setsid bash -c '
        save_dir=$1
        shift
        "$@"
        status=$?
        if [[ -e "$save_dir/launch-pending" ]]; then
            echo "$status" > "$save_dir/launch-failed"
            rm -f "$save_dir/launch-pending"
        fi
    ' bash "$SAVE_DIR" "$PROJECT_DIR/scripts/gabs-launch.sh" "${LAUNCH_ARGS[@]}"
) </dev/null >"$SAVE_DIR/run_tests.log" 2>&1 &
# The launcher has its own copy.
exec {GAME_LOCK_FD}>&-

set +e
RUN_TESTS_STOP="$STOP_COMMAND" "$PROJECT_DIR/scripts/wait_for_test_runner.sh" "${WAIT_ARGS[@]}"
STATUS=$?
set -e

# An outdated mod can be why tests failed.
rg --no-line-number '^Warning: Could not install' "$SAVE_DIR/launch-build.log" 2>/dev/null || true

if [[ "$STATUS" == 5 ]] || [[ "$FRAMEWORK" == RimTest && "$KEEP_RUNNING" == false && "$STATUS" != 124 ]]; then
    if game_running; then
        stop_game && echo "Stopped the game."
    fi
fi

# The result is in the log before the game has quit; wait for the launcher to exit, which restores
# the instance's config, so the next run can start right away.
if [[ "$STATUS" != 124 && ! ( "$FRAMEWORK" == RimTest && "$KEEP_RUNNING" == true ) ]]; then
    deadline=$((SECONDS + 60))
    while { launcher_running || game_running; } && ((SECONDS < deadline)); do
        sleep 1
    done
    if launcher_running || game_running; then
        echo "The game hasn't exited 60 s after the run; stop it with $STOP_COMMAND before the next run."
    fi
fi
exit "$STATUS"
}
