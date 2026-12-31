#!/usr/bin/env bash
# Waits for a test run started with GABS `games_start` (through gabs-launch.sh) to end, then prints
# its result. Run it from anywhere once games_start has returned; it finds the project from its own
# path, so it must be called through the project's scripts symlink (scripts/wait_for_test_runner.sh).
#
# Usage: scripts/wait_for_test_runner.sh [--plan] [--timeout SECONDS] [--hang-timeout SECONDS] [VERSION]
#
#   VERSION    The RimWorld version launched; default RIMWORLD_VERSION from .vscode/build_config.sh,
#              else 1.7 (the same default gabs-launch.sh uses).
#   --plan     Wait for a DevTools test plan (the `testPlan` launch input) instead of a test run. Not
#              needed for a launch with several runs, which it waits for in any case until all have ended.
#   --timeout  Give up after SECONDS (default 590, under the Bash tool's 600-second foreground limit).
#   --hang-timeout
#              DevTools only: once the game has started, take it to hang when none of its logs has grown
#              for SECONDS, and exit with 8 (default 300; 0: never). In a test plan, whose hung jobs DevTools
#              ends itself, the longest time limit of its jobs is added to it (plan_time_limit.py).
#
# If a run_tests.sh that started a DevTools run has timed out or was killed, this goes on with the run as
# run_tests.sh would have: it looks for a hang with the same limit unless --hang-timeout gives another one,
# stops a hung game, launches the game again for the runs that hadn't started, and has the exit codes of
# run_tests.sh. If that run_tests.sh is still going, this waits for it to end and prints the result again.
#
# The framework (DevTools or RimTest Redux) is detected from the test project's references. The results
# of a DevTools run are added to .savedatafolder/test-history.jsonl (test_history.py). If run_tests.sh
# launched the game again after a crash or hang, the results of the runs in the earlier launches are
# printed too, and the exit code is 2 instead of 0 or 1.
#
# After a launch through GABS, it also waits up to 60 s for the game to exit and the instance's own
# ModsConfig.xml to be back, and puts that back itself if the launcher was killed.
#
# Exit codes (for a launch with several runs, 1 if tests of any failed, else 2 if one matched no test):
#   0    the tests ran and passed
#   1    the tests ran and at least one failed; the failures, the run seed and how often the failed
#        tests failed in earlier runs are printed
#   2    the game exited without finishing the run (crash, abort, a filter that doesn't parse, or killed
#        together with its launcher, such as by a restart of the computer), or the filter matched no
#        test; see Player.log. The failures of the tests that ended are printed
#   3    the launch failed before the game started, usually in the build; launch-build.log's errors
#        are printed, or, if the build succeeded (e.g. Steam isn't running), the launcher's output
#   4    usage error
#   5    DevTools failed to start (its types didn't load), so no run will happen; the game is still
#        running, so stop it with games_stop
#   8    never for a run that run_tests.sh started: the game hangs, and is still running, so stop it with
#        games_stop
#   124  timed out; the run may still be going
#
# run_tests.sh sets RUN_TESTS_STOP to its stop command, which the messages for 5 and 124 then name
# instead of games_stop/games_status, and RUN_TESTS_PLAN to the test plan of a launch with a single run. It
# sets CALLED_BY_RUN_TESTS to true, so that this waits for the launch itself.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=launch_lib.sh
source "$PROJECT_DIR/scripts/launch_lib.sh"
require_rg

PLAN=false
TIMEOUT=590
HANG_TIMEOUT=""
VERSION=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --plan) PLAN=true; shift ;;
        --timeout) TIMEOUT="${2:?--timeout needs a value}"; shift 2 ;;
        --hang-timeout) HANG_TIMEOUT="${2:?--hang-timeout needs a value}"; shift 2 ;;
        -h|--help) sed -n '2,/^$/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) echo "Unknown option: $1" >&2; exit 4 ;;
        *) VERSION="$1"; shift ;;
    esac
done

if [[ -z "$VERSION" ]]; then
    VERSION="$(default_rimworld_version "$PROJECT_DIR")" || exit 4
fi

FRAMEWORK="$(detect_test_framework "$PROJECT_DIR")"
if [[ -z "$FRAMEWORK" ]]; then
    echo "No test project referencing DevTools.csproj or RimTestRedux.csproj in $PROJECT_DIR/Source/*.Tests" >&2
    exit 4
fi
if [[ "$PLAN" == true && "$FRAMEWORK" != DevTools ]]; then
    echo "--plan needs a DevTools test project" >&2
    exit 4
fi

DIR="$PROJECT_DIR/.savedatafolder/$VERSION"
PENDING="$DIR/launch-pending"
FAILED="$DIR/launch-failed"
EXITED="$DIR/game-exited"
BUILD_LOG="$DIR/launch-build.log"

# run_tests.sh has this file until its runs have ended, and leaves it when it times out or is killed.
if [[ "${CALLED_BY_RUN_TESTS:-}" != true && -e "$DIR/unfinished-run" ]]; then
    exec "$PROJECT_DIR/scripts/run_tests.sh" --continue --timeout "$TIMEOUT" \
        ${HANG_TIMEOUT:+--hang-timeout "$HANG_TIMEOUT"} "$VERSION"
fi
if [[ "$FRAMEWORK" == DevTools ]]; then
    HANG_TIMEOUT="${HANG_TIMEOUT:-$DEFAULT_HANG_TIMEOUT}"
    LOG="$DIR/Test.log"
    if [[ "$PLAN" == true ]]; then
        END_PATTERN='Test plan finished\. Result:'
    else
        END_PATTERN='Test runner finished\. Result:|No tests matched the selection'
    fi
else
    HANG_TIMEOUT="${HANG_TIMEOUT:-0}"
    LOG="$DIR/Player.log"
    END_PATTERN='\[RimTest Redux\] TESTING END'
fi

# The previous run's log is still in place while the launcher builds, and Player.log is only
# replaced once the game starts, so a log counts only once it is newer than this launch's build log.
is_current() {
    [[ -f "$1" ]] && { [[ ! -e "$BUILD_LOG" ]] || [[ "$1" -nt "$BUILD_LOG" ]]; }
}
log_is_current() { is_current "$LOG"; }

# Errors after which DevTools never starts the run and the game stays open at the main menu.
DEVTOOLS_FAILED_PATTERN="The type initializer for 'DevTools\.|Could not load type '?DevTools\."
devtools_failed() {
    [[ "$FRAMEWORK" == DevTools && ! -e "$PENDING" ]] && is_current "$DIR/Player.log" \
        && rg -q "$DEVTOOLS_FAILED_PATTERN" "$DIR/Player.log" 2>/dev/null
}

# Whether the launch has several test runs. DevTools starts the log of such a launch with this line.
SEVERAL_RUNS=false
detect_several_runs() {
    if [[ "$FRAMEWORK" == DevTools && "$SEVERAL_RUNS" == false ]] \
        && rg -q '^Test run [0-9]+ of [0-9]+: ' "$LOG" 2>/dev/null; then
        SEVERAL_RUNS=true
        END_PATTERN='^All test runs finished\. Result:'
    fi
}

finished() {
    [[ -e "$FAILED" ]] && return 0
    [[ -e "$EXITED" ]] && return 0
    devtools_failed && return 0
    [[ ! -e "$PENDING" ]] && log_is_current || return 1
    detect_several_runs
    rg -q "$END_PATTERN" "$LOG" 2>/dev/null
}

# Whether the game hangs, going by how long its logs haven't grown.
hangs() {
    local limit=$HANG_TIMEOUT newest silent run plan=""
    ((limit > 0)) && [[ ! -e "$PENDING" ]] || return 1
    # The build log is as old as the launch, for a game that hasn't written to any of the others.
    newest="$(stat -c %Y "$BUILD_LOG" "$LOG" "$DIR"/Player*.log 2>/dev/null | sort -n | tail -n 1)"
    [[ -n "$newest" ]] || return 1
    silent=$(($(date +%s) - newest))
    ((silent >= limit)) || return 1
    # No job runs until the tests have started.
    if log_is_current; then
        if [[ "$SEVERAL_RUNS" == true ]]; then
            run="$(rg '^Test run [0-9]+ of [0-9]+: ' "$LOG" | tail -n 1 | tr -d '\r')"
            [[ "$run" != *': test plan '* ]] || plan="${run#*: test plan }"
        elif [[ "$PLAN" == true ]]; then
            plan="${RUN_TESTS_PLAN:-}"
        else
            return 0
        fi
        if [[ -n "$plan" || "$SEVERAL_RUNS" == false ]]; then
            limit=$((limit + $("$PROJECT_DIR/scripts/plan_time_limit.py" "$PROJECT_DIR" ${plan:+"$plan"})))
        fi
    fi
    ((silent >= limit))
}

# Whether the launch was started, and neither the game nor its launcher is running.
launch_is_over() {
    [[ -e "$PENDING" || -e "$BUILD_LOG" ]] && nothing_runs "$DIR"
}

# Marks the launch as ended in place of its launcher.
end_killed_launch() {
    # Until the game is about to start, Test.log is that of an earlier launch.
    [[ ! -e "$PENDING" ]] || rm -f "$DIR/Test.log"
    echo "$LAUNCHER_KILLED" >"$EXITED"
    rm -f "$PENDING"
    restore_killed_launch_config "$DIR"
}

# Waits until the config that the launch changed is back in place, for up to 60 s within the timeout. Its launcher
# does that once the game has exited; if only the launcher was killed, this does.
wait_for_own_config() {
    local end=$((SECONDS + 60))
    ((end < deadline)) || end=$deadline
    while [[ -e "$DIR/restore-config" ]]; do
        if nothing_runs "$DIR"; then
            restore_killed_launch_config "$DIR"
        elif ((SECONDS >= end)); then
            echo "The game or its launcher is still running, so the config that the launch changed isn't back in place yet. Run scripts/restore_config.sh $VERSION before editing ModsConfig.xml."
            return
        else
            sleep 1
        fi
    done
}

# Prints how many tests ended with a status. DevTools'"Tests finished in ..." totals (one line per
# test run, and per game of a test plan) leave out tests of a fixture that failed to start; the lines per test leave out
# all but failed tests when verboseLogging is off. So the higher count is the right one.
count() {
    awk -v status="$1" '
        /^Tests finished in / && match($0, "[0-9]+ " status) { total += substr($0, RSTART) }
        index($0, "--\t[" status "]") == 1 { lines++ }
        END { print (total > lines ? total : lines) + 0 }
    ' "$LOG"
}

# Prints the failures in Test.log, and why DevTools aborted a run, if it did.
print_failures() {
    # A fixture can fail without a failed test, such as in [OneTimeSetUp].
    if (($(count Failed) > 0)) || rg -q '^\[Failed\]' "$LOG"; then
        echo "Failures in $LOG (stack frames omitted):"
        # Each [Failed] line and its message, up to the next test or fixture line or the end of the run.
        awk '
            /^(--\t)?\[(Passed|Failed|NotRun|Canceled|Skipped|Pending)\]/ { show = ($0 ~ /\[Failed\]/) }
            /^Tests finished in / { show = 0 }
            show && !/^[[:space:]]+at / { print }
        ' "$LOG"
        # Scenes that use TestScene.UseOwnRand() draw the same numbers again with the same run seed.
        seeds="$(sed -n 's/^Starting tests with seed: \([0-9]*\).*/\1/p' "$LOG" | sort -u | paste -sd ' ')"
        if [[ -n "$seeds" ]]; then
            echo "Run seed: $seeds (repeat a failure with scripts/run_tests.sh --seed <seed> --filter '<the failed test>')"
        fi
        "$PROJECT_DIR/scripts/test_history.py" failures "$DIR" \
            || echo "Warning: the failed tests couldn't be looked up in the test history"
    fi
    # DevTools aborts a run whose code throws outside of a test, and says so only here.
    # Its cause can be an inner exception, on the lines before the stack frames.
    awk '
        /^Exception thrown while running tests/ { show = 1 }
        /^ *(at |\[Ref )/ { show = 0 }
        show
    ' "$LOG"
}

# Prints the result of each run, if there are several, those of earlier launches first.
print_run_results() {
    if [[ "$SEVERAL_RUNS" == true || -d "$DIR/earlier-launches" ]]; then
        { earlier_test_run_results "$DIR"; latest_test_run_results "$DIR"; } | sed 's/^/  /; s/\t/: /'
        # With --fail-fast, DevTools names the runs that it didn't start.
        rg '^Left out after a failure: ' "$LOG" 2>/dev/null | tr -d '\r' || true
    fi
}

# Exits with the code $1 for the result of the latest launch, or with 2 if there were earlier ones, which
# all ended in the middle of a run or before the first.
exit_with_result() {
    [[ -d "$DIR/earlier-launches" ]] || exit "$1"
    echo "The game exited early or hung in an earlier launch: during the run that is Incomplete above, or, if none is, before the first run. Logs of the earlier launches: $DIR/earlier-launches"
    exit 2
}

echo "Waiting for the $FRAMEWORK $([[ "$PLAN" == true ]] && echo "test plan" || echo "test run") on RimWorld $VERSION ($DIR)"
deadline=$((SECONDS + TIMEOUT))
# How many times in a row nothing was running. A launcher that has just been started may not show yet.
nothing_ran=0
until finished; do
    if launch_is_over; then
        nothing_ran=$((nothing_ran + 1))
        if ((nothing_ran == 3)); then
            end_killed_launch
            continue
        fi
    else
        nothing_ran=0
    fi
    if ((nothing_ran == 0)) && hangs; then
        echo "The game hangs: none of its logs has grown for at least $HANG_TIMEOUT s."
        [[ "${CALLED_BY_RUN_TESTS:-}" == true ]] \
            || echo "It is still running: stop it with ${RUN_TESTS_STOP:-games_stop}."
        exit 8
    fi
    if ((SECONDS >= deadline)); then
        if [[ -n "${RUN_TESTS_STOP:-}" ]]; then
            echo "Timed out after $TIMEOUT s; the run may still be going. Wait again with scripts/wait_for_test_runner.sh $VERSION, or stop it with $RUN_TESTS_STOP."
        else
            echo "Timed out after $TIMEOUT s; the run may still be going. Check games_status before waiting again."
        fi
        if [[ -e "$PENDING" ]] && waiting_for="$(tail -n 1 "$BUILD_LOG" 2>/dev/null | rg '^Waiting for ')"; then
            echo "The game hasn't been launched yet, because the build waits for another mod:"
            echo "$waiting_for"
        fi
        exit 124
    fi
    sleep 2
done

# run_tests.sh does this itself, and a game in which DevTools failed to start doesn't exit.
if [[ "${CALLED_BY_RUN_TESTS:-}" != true ]] && ! devtools_failed; then
    wait_for_own_config
fi

if [[ -e "$FAILED" ]]; then
    echo "The launch failed before the game started (exit code $(cat "$FAILED")). Build errors from $BUILD_LOG:"
    if [[ -f "$BUILD_LOG" ]]; then
        errors="$(rg ': (error|warning) [A-Z]+[0-9]+' "$BUILD_LOG" | sort -u || true)"
        if [[ -n "$errors" ]]; then
            echo "$errors"
        else
            tail -n 40 "$BUILD_LOG"
        fi
    fi
    exit 3
fi

if [[ ! -e "$EXITED" ]] && devtools_failed; then
    if [[ -n "${RUN_TESTS_STOP:-}" ]]; then
        echo "DevTools failed to start, so the tests won't run; the game is being stopped."
    else
        echo "DevTools failed to start, so the tests won't run; the game is still running: stop it with games_stop."
    fi
    echo "First errors in $DIR/Player.log (an assembly that doesn't load, often a dependency mod not installed for this version):"
    rg "$DEVTOOLS_FAILED_PATTERN|Could not resolve type|ReflectionTypeLoadException getting types" "$DIR/Player.log" \
        | cut -c1-300 | awk '!seen[$0]++ && ++count <= 15' # not head: its early exit fails the pipe with 141
    exit 5
fi

# Every launch replaces Player.log once the game starts.
if [[ "$(cat "$EXITED" 2>/dev/null)" == "$LAUNCHER_KILLED" ]] && ! is_current "$DIR/Player.log"; then
    echo "The game never started, since its launcher was killed."
    exit 2
fi
if [[ -e "$EXITED" ]] && ! is_current "$DIR/Player.log"; then
    echo "The game never started (exit code $(cat "$EXITED"))."
    if [[ -n "${RUN_TESTS_STOP:-}" && -f "$DIR/run_tests.log" ]]; then
        echo "The launcher's output after the build, from $DIR/run_tests.log:"
        # run_tests.log starts with the same build output as launch-build.log.
        build_lines="$(wc -l 2>/dev/null <"$BUILD_LOG" || echo 0)"
        tail -n "+$((build_lines + 1))" "$DIR/run_tests.log" | tail -n 40
    else
        echo "Check the launcher's output, and that Steam is running."
    fi
    exit 3
fi

# Also when the game crashed: Test.log then has the fixtures that finished.
if [[ "$FRAMEWORK" == DevTools ]] && log_is_current; then
    # The game can have exited before this was looked for.
    detect_several_runs
    "$PROJECT_DIR/scripts/test_history.py" record "$DIR" \
        || echo "Warning: this run's results weren't added to the test history"
fi

if ! log_is_current || ! rg -q "$END_PATTERN" "$LOG" 2>/dev/null; then
    if [[ "$FRAMEWORK" == DevTools ]] && log_is_current; then
        print_failures
    fi
    echo "The game exited (exit code $(cat "$EXITED" 2>/dev/null || echo unknown)) without finishing the run. Last lines of $DIR/Player.log:"
    tail -n 40 "$DIR/Player.log" 2>/dev/null || true
    if [[ "$SEVERAL_RUNS" == true || -d "$DIR/earlier-launches" ]]; then
        echo "Test runs that had started:"
        print_run_results
    fi
    exit 2
fi

if [[ "$FRAMEWORK" == RimTest ]]; then
    block="$(sed -n '/\[RimTest Redux\] TESTING START/,/\[RimTest Redux\] TESTING END/p' "$LOG")"
    echo "$block"
    if rg -q '\[RimTest Redux\] ERRORS' <<<"$block"; then
        exit 1
    fi
    exit 0
fi

# With several runs, their results say so.
if [[ "$SEVERAL_RUNS" == false ]] && rg -q 'No tests matched the selection' "$LOG" \
    && ! rg -q 'Test (runner|plan) finished\. Result:' "$LOG"; then
    echo "No tests matched the selection. Check the filter's spelling, and whether the fixture is gated on a mod or DLC that isn't in ModsConfig.xml."
    print_run_results
    exit_with_result 2
fi

passed="$(count Passed)"
failed="$(count Failed)"
print_failures
print_run_results
summary="Passed: $passed, Failed: $failed"
for status in Skipped Canceled NotRun Pending; do
    number="$(count "$status")"
    ((number == 0)) || summary+=", $status: $number"
done
echo "$summary"
result="$(rg "$END_PATTERN" "$LOG" | tail -n 1)"
echo "$result"
case "$result" in
    *'Result: Passed'*) exit_with_result 0 ;;
    *'Result: Incomplete'*) exit_with_result 2 ;;
esac
exit_with_result 1
exit
}
