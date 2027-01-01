#!/usr/bin/env bash
# Runs a mod's in-game tests and prints the result, in one call: launches gabs-launch.sh in the
# background (without GABS) and waits with wait_for_test_runner.sh. It finds the project from its own
# path, so it must be called through the project's scripts symlink (scripts/run_tests.sh).
#
# Usage: scripts/run_tests.sh [--filter EXPR] [[--suite] --plan NAME...] [--seed N] [--fail-fast]
#                             [--timeout SECONDS] [--hang-timeout SECONDS] [--wait SECONDS]
#                             [--keep-running] [VERSION]
#        scripts/run_tests.sh --changed [--since COMMIT] [--dry-run] [--filter EXPR] [OPTION]... [VERSION]
#        scripts/run_tests.sh --stop [VERSION]
#        scripts/run_tests.sh --slowest [VERSION]
#        scripts/run_tests.sh --flaky [VERSION]
#
#   VERSION         The RimWorld version to build and launch; default RIMWORLD_VERSION from
#                   .vscode/build_config.sh, else 1.7.
#   --filter EXPR   DevTools filter expression (--where), e.g. 'class == FooTests || method == Bar'.
#   --changed       DevTools only: run the unit tests whose fixtures cover what has changed in the working tree since
#                   the last commit, together with those that --filter selects. First prints which were chosen and
#                   why, and the changes that it found no test for. changed_tests.py says how it chooses.
#   --since COMMIT  With --changed: what has changed since this commit.
#   --dry-run       With --changed: only print the choice and the filter expression. Starts no game.
#   --seed N        DevTools only: use run seed N (printed with a failed run's failures) instead of a
#                   random one, to repeat a failure that depends on random rolls.
#   --plan NAME     Run the DevTools test plan TestPlans/NAME.xml instead of the unit tests. Can be given
#                   several times, each time with another plan: the same game then runs the plans one after
#                   the other. Doesn't use --filter: each job's tests are chosen by the --where in its
#                   commandLineArgs.
#   --suite         With --plan, run the unit tests too, in the same game before the plans.
#   --fail-fast     DevTools only: end the launch at the first failed test or fixture. The rest of its run and the runs
#                   after it are left out, and so are the rest of a test plan's job and the jobs after it. A
#                   crash or hang during a run counts as a failure too; a run without tests doesn't.
#   --timeout       How long to wait for the result, all launches included. Default 590, less the time
#                   spent waiting for another mod's game (at least 300), to stay under 10 minutes.
#   --hang-timeout SECONDS
#                   DevTools only: how long the game's logs may stay the same before the game counts as
#                   hung and is stopped (default 300; 0: forever). wait_for_test_runner.sh says how that is
#                   measured.
#   --wait SECONDS  How long to wait while another mod's game is running (default 240; 0: not at all).
#                   Doesn't count towards --timeout.
#   --continue      DevTools only: go on with the run for VERSION whose run_tests.sh timed out or was killed,
#                   instead of starting one. wait_for_test_runner.sh calls this, so use that script. Of the
#                   other options, only --timeout and --hang-timeout count.
#   --keep-running  RimTest Redux only: leave the game running at the main menu after the run. The game then
#                   plays sound, which it doesn't in any other test run.
#   --stop          Stop this project's game for VERSION, as games_stop would, and exit.
#   --slowest       DevTools only: list the slowest tests of the runs recorded for VERSION, and exit (with
#                   1 if there are none). Starts no game.
#   --flaky         The same for the tests that both passed and failed with the same code.
#
# Exit codes are wait_for_test_runner.sh's, plus:
#   2  also if --changed found no test to run; nothing started
#   4  also if the version's ModsConfig.xml doesn't exist or doesn't list the mod; nothing started
#   6  a game or launch for this project is already running (GABS-launched or not); nothing started
#   7  another mod's game was still running after --wait; nothing started
#
# If the game crashes, hangs or is killed in one of several runs, the runs that hadn't started are done in another
# launch, except with --fail-fast. If it does so before the first run has started, all of them are, but only once,
# not counting launches that were killed together with their launcher. The logs of the launch before it are copied to
# .savedatafolder/<version>/earlier-launches/<number>/, each launch's failures are printed when it ends and
# each run's result at the end, and the exit code is 2.
# Until the runs have ended, .savedatafolder/<version>/unfinished-run holds what --continue needs to go on. It
# stays on exit code 124, and when this script is killed. run-tests.lock next to it is locked while a
# run_tests.sh for VERSION is going.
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
CHANGED=false
SINCE=""
DRY_RUN=false
PLANS=()
SUITE=false
SEED=""
FAIL_FAST=false
TIMEOUT=""
HANG_TIMEOUT=""
WAIT="$GAME_LOCK_WAIT"
KEEP_RUNNING=false
CONTINUE=false
STOP=false
REPORT=""
VERSION=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --filter) require_value "$@"; FILTER="$2"; shift 2 ;;
        --changed) CHANGED=true; shift ;;
        --since) require_value "$@"; SINCE="$2"; shift 2 ;;
        --dry-run) DRY_RUN=true; shift ;;
        --plan) require_value "$@"; PLANS+=("$2"); shift 2 ;;
        --suite) SUITE=true; shift ;;
        --fail-fast) FAIL_FAST=true; shift ;;
        --timeout) require_value "$@"; TIMEOUT="$2"; shift 2 ;;
        --hang-timeout) require_value "$@"; HANG_TIMEOUT="$2"; shift 2 ;;
        --wait) require_value "$@"; WAIT="$2"; shift 2 ;;
        --continue) CONTINUE=true; shift ;;
        --keep-running) KEEP_RUNNING=true; shift ;;
        --stop) STOP=true; shift ;;
        --slowest|--flaky) REPORT="${1#--}"; shift ;;
        --seed) require_value "$@"; SEED="$2"; shift 2 ;;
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
# Tells a run_tests.sh that waits for the game that it was stopped on purpose and didn't crash.
STOPPED="$SAVE_DIR/stopped-on-purpose"
# Has the variables that --continue needs. gabs-launch.sh deletes it at a launch that isn't run_tests.sh's.
UNFINISHED="$SAVE_DIR/unfinished-run"
# Whether the game was already launched again because it crashed or hung before its first run.
RETRIED=false

if [[ -n "$REPORT" ]]; then
    exec "$PROJECT_DIR/scripts/test_history.py" "$REPORT" "$SAVE_DIR"
fi

# The bracket keeps the pattern from matching the pkill/pgrep command line itself.
GAME_PATTERN="[-]savedatafolder=$SAVE_DIR"

game_running() {
    flatpak-spawn --host pgrep -f -- "$GAME_PATTERN" >/dev/null 2>&1
}

# Ends the game; gabs-launch.sh then restores ModsConfig.xml and writes game-exited. $1 is the signal it is
# sent (default TERM).
stop_game() {
    flatpak-spawn --host pkill "-${1:-TERM}" -f -- "$GAME_PATTERN" || true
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
    touch "$STOPPED"
    stop_game
    echo "Stopped the game for RimWorld $VERSION."
    exit 0
fi

FRAMEWORK="$(detect_test_framework "$PROJECT_DIR")"
if [[ -z "$FRAMEWORK" ]]; then
    echo "No test project referencing DevTools.csproj or RimTestRedux.csproj in $PROJECT_DIR/Source/*.Tests" >&2
    exit 4
fi
GIVEN_HANG_TIMEOUT="$HANG_TIMEOUT"

save_unfinished() {
    [[ "$FRAMEWORK" == DevTools ]] || return 0
    # Moved into place, so that it is never there in part.
    declare -p SUITE PLANS FILTER SEED FAIL_FAST HANG_TIMEOUT RETRIED >"$UNFINISHED.new"
    mv -- "$UNFINISHED.new" "$UNFINISHED"
}

# Fails if there is no unfinished run.
load_unfinished() {
    local variables
    # Without -g they would be local.
    variables="$(sed 's/^declare /declare -g /' "$UNFINISHED" 2>/dev/null)" || return 1
    eval "$variables"
    HANG_TIMEOUT="${GIVEN_HANG_TIMEOUT:-$HANG_TIMEOUT}"
}

if [[ "$CONTINUE" == true ]] && ! load_unfinished; then
    echo "There is no unfinished test run for RimWorld $VERSION" >&2
    exit 4
fi
HANG_TIMEOUT="${HANG_TIMEOUT:-$DEFAULT_HANG_TIMEOUT}"
[[ ${#PLANS[@]} -gt 0 ]] || SUITE=true
if [[ "$CHANGED" == false && ( -n "$SINCE" || "$DRY_RUN" == true ) ]]; then
    echo "--since and --dry-run need --changed" >&2
    exit 4
fi
if [[ "$FRAMEWORK" == RimTest && ( -n "$FILTER" || "$CHANGED" == true || ${#PLANS[@]} -gt 0 || -n "$SEED" || "$FAIL_FAST" == true ) ]]; then
    echo "--filter, --changed, --plan, --seed and --fail-fast need a DevTools test project" >&2
    exit 4
fi
if [[ -n "$SEED" && ! "$SEED" =~ ^[0-9]+$ ]]; then
    echo "--seed needs a non-negative whole number" >&2
    exit 4
fi
for option in "--wait $WAIT" "--timeout ${TIMEOUT:-0}" "--hang-timeout $HANG_TIMEOUT"; do
    if ! [[ "${option#* }" =~ ^(0|[1-9][0-9]*)$ ]]; then
        echo "${option%% *} needs a number of seconds" >&2
        exit 4
    fi
done
# DevTools applies a plan run's --where to the plan's jobs, never to the tests the jobs' child games run.
if [[ ( -n "$FILTER" || "$CHANGED" == true ) && "$SUITE" == false ]]; then
    echo "--filter and --changed can't be combined with --plan, except for the unit tests with --suite: a plan job's tests are chosen by the --where in its commandLineArgs in TestPlans/${PLANS[0]}.xml" >&2
    exit 4
fi
# DevTools refuses these too, but only once the game has started.
declare -A plans_by_log=()
for plan in "${PLANS[@]}"; do
    log="$(test_plan_log_name "$plan")"
    earlier="${plans_by_log[$log]:-}"
    if [[ -n "$earlier" ]]; then
        if [[ "${earlier,,}" == "${plan,,}" ]]; then
            echo "Test plan $plan is given more than once" >&2
        else
            echo "Test plans $earlier and $plan can't run in the same launch, since their child logs have the same name" >&2
        fi
        exit 4
    fi
    plans_by_log[$log]="$plan"
done

if [[ "$CHANGED" == true ]]; then
    args=(--since "${SINCE:-HEAD}" --mods-config "$SAVE_DIR/Config/ModsConfig.xml")
    [[ -z "$FILTER" ]] || args+=(--filter "$FILTER")
    status=0
    choice="$("$PROJECT_DIR/scripts/changed_tests.py" "$PROJECT_DIR" "${args[@]}")" || status=$?
    [[ -z "$choice" ]] || printf '%s\n\n' "$choice"
    case "$status" in
        0) FILTER="${choice##*$'\n'Filter: }" ;;
        3)
            echo "There is no in-game test to run for the changes; nothing was started."
            exit 2
            ;;
        *) exit 4 ;;
    esac
    [[ "$DRY_RUN" == false ]] || exit 0
fi

if [[ "$CONTINUE" == false ]] && { game_running || launcher_running; }; then
    echo "A game or launch for this project is already running (started by GABS or run_tests.sh). Stop it with games_stop or $STOP_COMMAND first."
    exit 6
fi

if [[ "$CONTINUE" == false ]]; then
    # A test plan that was killed can have left its job's mod list.
    restore_killed_launch_config_if_unused "$SAVE_DIR"
    check_mod_is_active "$SAVE_DIR" "$(mod_package_id)" || exit 4
fi

VARS="$(build_config_vars STEAM_COMMON)"
eval "$VARS"
LOCK_USE="RimWorld $VERSION, a test run"
RUN_LOCK="$SAVE_DIR/run-tests.lock"
if [[ "$CONTINUE" == true ]]; then
    TIMEOUT="${TIMEOUT:-590}"
    exec {RUN_LOCK_FD}>>"$RUN_LOCK"
    announced=false
    until flock --timeout 1 "$RUN_LOCK_FD"; do
        if [[ "$announced" == false ]]; then
            echo "Another run_tests.sh is going on with this test run; waiting for it to end."
            announced=true
        fi
        if ((SECONDS >= TIMEOUT)); then
            echo "Timed out after $TIMEOUT s; the run may still be going. Wait again with scripts/wait_for_test_runner.sh $VERSION, or stop it with $STOP_COMMAND."
            exit 124
        fi
        # What is left of the run changes with each launch.
        load_unfinished || true
    done
    if ! load_unfinished; then
        # The other one saw the run end, so there is only its result to print.
        exec {RUN_LOCK_FD}>&-
        args=(--timeout "$((TIMEOUT > SECONDS ? TIMEOUT - SECONDS : 0))")
        [[ "$SUITE" == true ]] || args+=(--plan)
        exec "$PROJECT_DIR/scripts/wait_for_test_runner.sh" "${args[@]}" "$VERSION"
    fi
    END=$TIMEOUT
    # The launcher of the game that is still running has the lock.
    HAS_LOCK=false
    exec {GAME_LOCK_FD}>/dev/null
else
    wait_start=$SECONDS
    take_game_lock "$WAIT" "$LOCK_USE" || exit
    HAS_LOCK=true
    waited=$((SECONDS - wait_start))
    if [[ -z "$TIMEOUT" ]]; then
        TIMEOUT=$((waited < 290 ? 590 - waited : 300))
    fi
    mkdir -p "$SAVE_DIR"
    exec {RUN_LOCK_FD}>>"$RUN_LOCK"
    # One that has seen its game exit needs a moment to print the result.
    if ! flock --timeout 10 "$RUN_LOCK_FD"; then
        echo "Another run_tests.sh for this project is still going on with a test run for RimWorld $VERSION."
        exit 6
    fi
    END=$((SECONDS + TIMEOUT))
fi

# Starts the game in the background for the unit tests, if SUITE is true, and the test plans in PLANS.
launch() {
    local plan args=(--rimworld-version "$VERSION")
    if [[ "$FRAMEWORK" == DevTools ]]; then
        args+=(--exit)
        [[ "$FAIL_FAST" == false ]] || args+=(--fail-fast)
        # A --where belongs to the run before it.
        [[ "$SUITE" == false ]] || args+=(--test)
        [[ "$SUITE" == false || -z "$FILTER" ]] || args+=(--where "$FILTER")
        for plan in "${PLANS[@]}"; do
            args+=(--test-plan "$plan")
        done
    elif [[ "$KEEP_RUNNING" == false ]]; then
        args+=(--no-sound)
    fi
    # Mark the launch as pending before the launcher starts, so the wait can't read the previous run's
    # game-exited/launch-failed. If the launcher dies before its own exit trap is set up, the wrapper
    # turns the leftover launch-pending into launch-failed.
    rm -f "$SAVE_DIR/launch-failed" "$SAVE_DIR/game-exited"
    touch "$SAVE_DIR/launch-pending"
    # gabs-launch.sh would do it too, but its message only goes to run_tests.log.
    restore_killed_launch_config_if_unused "$SAVE_DIR"
    save_unfinished
    (
        exec {RUN_LOCK_FD}>&-
        cd "$PROJECT_DIR"
        [[ -n "$SEED" ]] && export TEST_RAND_SEED="$SEED"
        export GAME_LOCK_FD KEEP_EARLIER_LAUNCHES KEEP_UNFINISHED_RUN=true
        exec setsid bash -c '
            save_dir=$1
            shift
            "$@"
            status=$?
            if [[ -e "$save_dir/launch-pending" ]]; then
                echo "$status" > "$save_dir/launch-failed"
                rm -f "$save_dir/launch-pending"
            fi
        ' bash "$SAVE_DIR" "$PROJECT_DIR/scripts/gabs-launch.sh" "${args[@]}"
    ) </dev/null >"$SAVE_DIR/run_tests.log" 2>&1 &
}

# Waits until SECONDS is $1 for the result of the launch, and sets STATUS to the exit code of
# wait_for_test_runner.sh, which gets the other arguments too.
wait_for_result() {
    local remaining=$(($1 - SECONDS))
    local args=(--timeout "$((remaining > 0 ? remaining : 0))" "${@:2}")
    local plan=""
    [[ "$SUITE" == true ]] || args+=(--plan)
    [[ "$SUITE" == true || "$RUNS" -gt 1 ]] || plan="${PLANS[0]}"
    STATUS=0
    (
        # It would hold on to the lock if only this script were killed.
        exec {RUN_LOCK_FD}>&-
        CALLED_BY_RUN_TESTS=true RUN_TESTS_STOP="$STOP_COMMAND" RUN_TESTS_PLAN="$plan" without_game_lock \
            "$PROJECT_DIR/scripts/wait_for_test_runner.sh" "${args[@]}" "$VERSION"
    ) || STATUS=$?
}

# Waits up to 60 s for the game and its launcher, which restores the instance's config, to exit, so that
# the next run can start right away. Returns 1 if they haven't.
wait_for_exit() {
    local deadline=$((SECONDS + 60))
    while { launcher_running || game_running; } && ((SECONDS < deadline)); do
        sleep 1
    done
    ! launcher_running && ! game_running
}

# Sets STARTED to the number of runs that the launch started, if it was one of several.
count_started_runs() {
    STARTED="$(rg -c '^Test run [0-9]+ of [0-9]+: ' "$SAVE_DIR/Test.log" 2>/dev/null || echo 0)"
}

# Whether the game ended before its first run started, other than because there was nothing to run, such as
# with a filter that doesn't parse. DevTools then exits with 2.
never_started() {
    ! rg -q '^(Test run [0-9]+ of [0-9]+|Starting tests with seed): ' "$SAVE_DIR/Test.log" 2>/dev/null \
        && [[ "$(cat "$SAVE_DIR/game-exited" 2>/dev/null)" != 2 ]]
}

# Whether the launch ended because its launcher was killed, such as by a restart of the computer.
launcher_was_killed() {
    [[ "$(cat "$SAVE_DIR/game-exited" 2>/dev/null)" == "$LAUNCHER_KILLED" ]]
}

# Copies the logs of the launch that ended to a new folder in earlier-launches and sets EARLIER to it.
keep_logs() {
    local file number=1
    while [[ -e "$SAVE_DIR/earlier-launches/$number" ]]; do
        number=$((number + 1))
    done
    EARLIER="$SAVE_DIR/earlier-launches/$number"
    mkdir -p "$EARLIER"
    for file in "$SAVE_DIR"/*.log; do
        # An older one, such as of a test plan's job, is from a launch before it.
        [[ "$SAVE_DIR/launch-build.log" -nt "$file" ]] || cp -p -- "$file" "$EARLIER/"
    done
}

# Prints what SUITE and PLANS say to run, such as "unit tests, test plan Some".
run_list() {
    local plan runs=()
    [[ "$SUITE" == false ]] || runs+=("unit tests")
    for plan in "${PLANS[@]}"; do
        runs+=("test plan $plan")
    done
    printf '%s, ' "${runs[@]}" | sed 's/, $//'
}

# Going on with a run whose game was stopped on purpose launches nothing.
[[ "$CONTINUE" == true ]] || rm -f "$STOPPED"
RUNS=${#PLANS[@]}
[[ "$SUITE" == false ]] || RUNS=$((RUNS + 1))
HANG_ARGS=()
[[ "$FRAMEWORK" != DevTools ]] || HANG_ARGS=(--hang-timeout "$HANG_TIMEOUT")
KEEP_EARLIER_LAUNCHES=false
# The game lock stays open here, so that no other mod's game starts between two launches.
while true; do
    if [[ "$CONTINUE" == true ]]; then
        CONTINUE=false
        # Another --hang-timeout counts for the waits after this one too.
        save_unfinished
    else
        launch
    fi
    wait_for_result "$END" "${HANG_ARGS[@]}"

    # An outdated mod can be why tests failed.
    rg --no-line-number '^Warning: Could not install' "$SAVE_DIR/launch-build.log" 2>/dev/null || true

    if [[ "$STATUS" == 8 ]]; then
        # What the game leaves behind then is that of a crash. With TERM, a game that stops hanging could
        # start the next run before it exits.
        if stop_game KILL && wait_for_exit; then
            echo "Stopped the game."
            wait_for_result "$((SECONDS + 10))" --hang-timeout 0
        else
            STATUS=124
        fi
    fi

    [[ "$STATUS" == 2 && "$FRAMEWORK" == DevTools && ! -e "$STOPPED" ]] || break
    # The launch ended by itself, so runs that hadn't started were left out on purpose.
    ! rg -q '^All test runs finished\. Result:' "$SAVE_DIR/Test.log" 2>/dev/null || break
    count_started_runs
    if ((STARTED == 0)); then
        never_started || break
        # A launch that was killed says nothing about whether the game can load.
        if ! launcher_was_killed; then
            [[ "$RETRIED" == false ]] || break
            RETRIED=true
        fi
    fi
    ((STARTED < RUNS)) || break
    # A test plan's job is a game of its own, which can outlive the one that crashed.
    if game_running; then
        stop_game KILL || break
    fi
    wait_for_exit || break
    if ((STARTED > 0)); then
        # The unit tests are always the first run.
        [[ "$SUITE" == false ]] || STARTED=$((STARTED - 1))
        SUITE=false
        # It is for the unit tests only.
        FILTER=""
        PLANS=("${PLANS[@]:STARTED}")
        if [[ "$FAIL_FAST" == true ]]; then
            echo "Left out because of --fail-fast: $(run_list)"
            break
        fi
    fi
    if [[ "$HAS_LOCK" == false ]]; then
        exec {GAME_LOCK_FD}>&-
        # Unlike the wait before a first launch, this one is part of the timeout.
        remaining=$((END > SECONDS ? END - SECONDS : 0))
        if ! take_game_lock "$((remaining < WAIT ? remaining : WAIT))" "$LOCK_USE"; then
            echo "Not started: $(run_list)"
            break
        fi
        HAS_LOCK=true
    fi

    keep_logs
    RUNS=${#PLANS[@]}
    [[ "$SUITE" == false ]] || RUNS=$((RUNS + 1))
    [[ "$RUNS" -gt 1 ]] || run_list >"$SAVE_DIR/earlier-launches/last-run"
    KEEP_EARLIER_LAUNCHES=true
    echo
    echo "Launching the game again for the runs that hadn't started: $(run_list)"
    echo "The logs of the launch that ended are in $EARLIER"
done

if [[ "$STATUS" == 5 ]] || [[ "$FRAMEWORK" == RimTest && "$KEEP_RUNNING" == false && "$STATUS" != 124 ]]; then
    if game_running; then
        stop_game && echo "Stopped the game."
    fi
fi

# The result is in the log before the game has quit.
if [[ "$STATUS" != 124 && ! ( "$FRAMEWORK" == RimTest && "$KEEP_RUNNING" == true ) ]]; then
    if ! wait_for_exit; then
        echo "The game hasn't exited 60 s after the run; stop it with $STOP_COMMAND before the next run."
    else
        # Only its launcher may have been killed, and not the game.
        restore_killed_launch_config_if_unused "$SAVE_DIR"
    fi
fi
[[ "$STATUS" == 124 ]] || rm -f "$UNFINISHED"
exit "$STATUS"
}
