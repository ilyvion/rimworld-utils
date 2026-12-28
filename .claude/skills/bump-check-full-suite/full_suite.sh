#!/usr/bin/env bash
# Tracks the full test suite runs a release needs (the unit tests that run without the game, a smoke
# run on every supported version before 1.6, and the in-game tests on every test-capable supported
# version, on DevTools with every test plan) and writes the .full_suite release marker once all of them
# passed on the current code. Run it from the mod's repository root.
#
# Usage: full_suite.sh <command> [args]
#
#   plan                          List the runs, the command for each, and their recorded results.
#   run all unit                  Run the unit tests on every supported version with
#                                 scripts/run_unit_tests.sh and record their result.
#   run <version> smoke [--timeout SECONDS]
#                                 Do a smoke run with scripts/smoke.sh and record its result.
#   run <version> <run> [--timeout SECONDS]
#                                 Run it with scripts/run_tests.sh and record its result. <run> is
#                                 `suite` or `plan:<Name>`. Other options of the two scripts, such as
#                                 --wait, are passed on too.
#   wait <version> <run> [--timeout SECONDS]
#                                 Wait again for a run that timed out, with
#                                 scripts/wait_for_test_runner.sh, and record its result.
#   skip <version> <run> <reason> Record a run as skipped (only with the user's agreement).
#   status                        Show recorded results; exits 0 only when every run passed or
#                                 was skipped on the current code.
#   finish                        Write .full_suite if `status` succeeds.
#   reset                         Forget all recorded results.
#
# Results are kept in .savedatafolder/bump-check-full-suite.state, each with the code fingerprint
# it ran on; a result recorded on other code doesn't count.
#
# Every launch replaces the logs in .savedatafolder/<version>/ (.savedatafolder/smoke/<version>/ for a
# smoke run), so when a run that starts the game ends, its logs are copied to .savedatafolder/bump-check-full-suite-logs/<version>-<run>/<date and time>/ (with
# `plan_` for `plan:`). The newest 5 copies of each run are kept.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

UTILS_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../../.." && pwd)"
# shellcheck source=../../../scripts/bump_check_lib.sh
source "$UTILS_DIR/scripts/bump_check_lib.sh"

if [[ ! -f About/About.xml ]]; then
    echo "Run this from the mod's repository root (no About/About.xml here)." >&2
    exit 4
fi

STATE=".savedatafolder/bump-check-full-suite.state"
LOGS=".savedatafolder/bump-check-full-suite-logs"
LOG_COPIES=5
MARKER=".full_suite"
FRAMEWORK="$(bump_check_test_framework)"
UNIT_TESTS="$(bump_check_unit_test_projects)"
mapfile -t VERSIONS < <(bump_check_test_versions)
mapfile -t SMOKE_VERSIONS < <(bump_check_smoke_versions)
FINGERPRINT="$(bump_check_fingerprint)"

# Each test plan's name (the first <name> in its file, which run_tests.sh --plan matches).
plan_names() {
    [[ "$FRAMEWORK" == DevTools && -d TestPlans ]] || return 0
    local file
    while IFS= read -r file; do
        grep -oP '(?<=<name>)[^<]+' "$file" | head -n 1 || true
    done < <(find TestPlans -name '*.xml' | sort)
}
mapfile -t PLANS < <(plan_names)

# Every run the release needs, as "<version> <run>".
runs() {
    local version plan
    [[ -z "$UNIT_TESTS" ]] || echo "all unit"
    for version in "${SMOKE_VERSIONS[@]}"; do
        echo "$version smoke"
    done
    [[ -n "$FRAMEWORK" ]] || return 0
    for version in "${VERSIONS[@]}"; do
        echo "$version suite"
        for plan in "${PLANS[@]}"; do
            echo "$version plan:$plan"
        done
    done
}

# The latest recorded "<result>\t<fingerprint>\t<detail>" for a version and run.
recorded() {
    [[ -f "$STATE" ]] || return 0
    awk -F'\t' -v v="$1" -v r="$2" '$1 == v && $2 == r { line = $3 "\t" $4 "\t" $5 } END { if (line) print line }' "$STATE"
}

record() {
    # The folder is missing in a mod whose game was never launched.
    mkdir -p "$(dirname "$STATE")"
    printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$FINGERPRINT" "${4:-}" >>"$STATE"
}

valid_run() {
    local version="$1" run="$2"
    # Not a pipe: grep -q's early exit could fail it with 141 and reject a valid run.
    if ! grep -qxF -- "$version $run" <<<"$(runs)"; then
        echo "Unknown run '$version $run'; expected one of:" >&2
        runs | sed 's/^/  /' >&2
        exit 4
    fi
}

# Copies the logs of the launch that just ended to a new folder in $LOGS and prints its path. Like
# wait_for_test_runner.sh, it takes a log to be from an earlier launch if launch-build.log is newer.
# A smoke run writes logs before launch-build.log too, so for that, $3 is a file made when it started.
save_logs() {
    local version="$1" run="$2"
    local source=".savedatafolder/$version" parent="$LOGS/$version-${run//[:\/]/_}"
    local first_file="$source/launch-build.log" target file
    if [[ "$run" == smoke ]]; then
        source=".savedatafolder/smoke/$version"
        first_file="$3"
    fi
    target="$parent/$(date +%Y%m%d-%H%M%S-%N)"
    mkdir -p "$target"
    for file in "$source"/*.log; do
        if [[ -f "$file" && ! "$first_file" -nt "$file" ]]; then
            cp -p -- "$file" "$target/"
        fi
    done
    echo "Logs of this run: $target"
    # The folder names sort by time.
    local copies=("$parent"/*/)
    while ((${#copies[@]} > LOG_COPIES)); do
        rm -rf -- "${copies[0]}"
        copies=("${copies[@]:1}")
    done
}

# Records the exit code of the script that ran the tests as the run's result, then exits with it.
record_status() {
    local version="$1" run="$2" status="$3"
    local failure="tests failed"
    # run_unit_tests.sh exits with 1 for a failed build too.
    [[ "$run" != unit ]] || failure="build or tests failed"
    [[ "$run" != smoke ]] || failure="the game logged errors"
    # smoke.sh stops a game that timed out, so that is its result.
    if [[ "$run" == smoke && "$status" == 124 ]]; then
        record "$version" "$run" failed "timed out"
        exit "$status"
    fi
    case "$status" in
        0) record "$version" "$run" passed ;;
        1) record "$version" "$run" failed "$failure" ;;
        2) record "$version" "$run" failed "run didn't finish" ;;
        3) record "$version" "$run" failed "launch or build failed" ;;
        *) echo "Not recorded: the run has no result yet (exit code $status)." ;;
    esac
    exit "$status"
}

# Prints the table of runs; returns 0 only if every run passed or was skipped on the current code.
show_status() {
    local version run entry result run_fingerprint detail complete=0
    while read -r version run; do
        entry="$(recorded "$version" "$run")"
        if [[ -z "$entry" ]]; then
            printf '  %-4s %-40s %s\n' "$version" "$run" "not run"
            complete=1
            continue
        fi
        IFS=$'\t' read -r result run_fingerprint detail <<<"$entry"
        if [[ "$run_fingerprint" != "$FINGERPRINT" ]]; then
            printf '  %-4s %-40s %s\n' "$version" "$run" "$result on other code (rerun)"
            complete=1
        else
            printf '  %-4s %-40s %s\n' "$version" "$run" "$result${detail:+ ($detail)}"
            [[ "$result" == passed || "$result" == skipped ]] || complete=1
        fi
    done < <(runs)
    return "$complete"
}

require_tests() {
    if [[ -z "$FRAMEWORK" && -z "$UNIT_TESTS" && ${#SMOKE_VERSIONS[@]} -eq 0 ]]; then
        echo "This mod has no test project and supports none of ${BUMP_CHECK_SMOKE_VERSIONS[*]}; bump_version.sh doesn't require $MARKER for it."
        exit 0
    fi
    if [[ -n "$FRAMEWORK" && ${#VERSIONS[@]} -eq 0 ]]; then
        echo "About/About.xml supports none of ${BUMP_CHECK_TEST_VERSIONS[*]}, so there is no version to run the suite on." >&2
        exit 4
    fi
}

command="${1:-}"
shift || true
case "$command" in
    plan)
        require_tests
        if [[ -n "$FRAMEWORK" ]]; then
            echo "In-game test framework: $FRAMEWORK"
            echo "In-game test versions: ${VERSIONS[*]}"
        fi
        [[ ${#SMOKE_VERSIONS[@]} -eq 0 ]] || echo "Smoke run versions: ${SMOKE_VERSIONS[*]}"
        echo "Code fingerprint: $FINGERPRINT"
        echo
        echo "Runs, one at a time:"
        while read -r version run; do
            echo "  $0 run $version $run"
        done < <(runs)
        echo
        echo "Recorded results:"
        show_status || true
        ;;
    run | wait)
        require_tests
        version="${1:?usage: $command <version> <run> [--timeout SECONDS]}"
        run="${2:?usage: $command <version> <run> [--timeout SECONDS]}"
        shift 2
        valid_run "$version" "$run"
        if [[ "$run" == unit && ("$command" == wait || $# -gt 0) ]]; then
            echo "The unit tests can't be waited for and take no options; use: $0 run all unit" >&2
            exit 4
        fi
        if [[ "$run" == smoke && "$command" == wait ]]; then
            echo "A smoke run can't be waited for; use: $0 run $version smoke" >&2
            exit 4
        fi
        started="$(mktemp)"
        trap 'rm -f "$started"' EXIT
        set +e
        if [[ "$run" == unit ]]; then
            OBJ_DIR="${OBJ_DIR:-obj/agent}" scripts/run_unit_tests.sh
        elif [[ "$run" == smoke ]]; then
            scripts/smoke.sh "$@" "$version"
        elif [[ "$command" == run ]]; then
            run_args=()
            [[ "$run" == plan:* ]] && run_args+=(--plan "${run#plan:}")
            scripts/run_tests.sh "${run_args[@]}" "$@" "$version"
        else
            wait_args=()
            [[ "$run" == plan:* ]] && wait_args+=(--plan)
            RUN_TESTS_STOP="scripts/run_tests.sh --stop $version" \
                scripts/wait_for_test_runner.sh "${wait_args[@]}" "$@" "$version"
        fi
        status=$?
        set -e
        if [[ "$run" != unit && "$status" =~ ^[01235]$ || "$run" == smoke && "$status" == 124 ]]; then
            save_logs "$version" "$run" "$started" || echo "Could not save the logs of this run." >&2
        fi
        record_status "$version" "$run" "$status"
        ;;
    skip)
        require_tests
        version="${1:?usage: skip <version> <run> <reason>}"
        run="${2:?usage: skip <version> <run> <reason>}"
        reason="${3:?usage: skip <version> <run> <reason>}"
        valid_run "$version" "$run"
        record "$version" "$run" skipped "$reason"
        echo "Recorded $version $run as skipped: $reason"
        ;;
    status)
        require_tests
        show_status
        ;;
    finish)
        require_tests
        if ! show_status; then
            echo
            echo "Not every run passed on the current code; $MARKER not written."
            exit 1
        fi
        {
            echo "fingerprint: $FINGERPRINT"
            echo "date: $(date -Iseconds)"
            echo "framework: ${FRAMEWORK:-none}"
            show_status
        } >"$MARKER"
        echo
        echo "Wrote $MARKER."
        ;;
    reset)
        rm -f "$STATE"
        echo "Recorded results cleared."
        ;;
    *)
        sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'
        [[ "$command" == -h || "$command" == --help ]] && exit 0
        exit 4
        ;;
esac
exit
}
