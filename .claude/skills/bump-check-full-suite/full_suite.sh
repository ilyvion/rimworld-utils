#!/usr/bin/env bash
# Tracks the full test suite runs a release needs (every test-capable supported version, and on
# DevTools every test plan) and writes the .full_suite release marker once all of them passed on
# the current code. Run it from the mod's repository root.
#
# Usage: full_suite.sh <command> [args]
#
#   plan                          List the runs, how to start each, and their recorded results.
#   wait <version> <run> [--timeout SECONDS]
#                                 Wait for a started run with .vscode/wait_for_test_runner.sh and
#                                 record its result. <run> is `suite` or `plan:<Name>`.
#   skip <version> <run> <reason> Record a run as skipped (only with the user's agreement).
#   status                        Show recorded results; exits 0 only when every run passed or
#                                 was skipped on the current code.
#   finish                        Write .full_suite if `status` succeeds.
#   reset                         Forget all recorded results.
#
# Results are kept in .savedatafolder/bump-check-full-suite.state, each with the code fingerprint
# it ran on; a result recorded on other code doesn't count.

set -euo pipefail

UTILS_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../../.." && pwd)"
# shellcheck source=../../../bump_check_lib.sh
source "$UTILS_DIR/bump_check_lib.sh"

if [[ ! -f About/About.xml ]]; then
    echo "Run this from the mod's repository root (no About/About.xml here)." >&2
    exit 4
fi

STATE=".savedatafolder/bump-check-full-suite.state"
MARKER=".full_suite"
FRAMEWORK="$(bump_check_test_framework)"
mapfile -t VERSIONS < <(bump_check_test_versions)
FINGERPRINT="$(bump_check_fingerprint)"

# Each test plan's name (the first <name> in its file, which the testPlan launch input matches).
plan_names() {
    [[ "$FRAMEWORK" == DevTools && -d TestPlans ]] || return 0
    local file
    while IFS= read -r file; do
        grep -oP '(?<=<name>)[^<]+' "$file" | head -n 1 || true
    done < <(find TestPlans -name '*.xml' | sort)
}
mapfile -t PLANS < <(plan_names)

runs() {
    echo suite
    local plan
    for plan in "${PLANS[@]}"; do
        echo "plan:$plan"
    done
}

# The latest recorded "<result>\t<fingerprint>\t<detail>" for a version and run.
recorded() {
    [[ -f "$STATE" ]] || return 0
    awk -F'\t' -v v="$1" -v r="$2" '$1 == v && $2 == r { line = $3 "\t" $4 "\t" $5 } END { if (line) print line }' "$STATE"
}

record() {
    printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$FINGERPRINT" "${4:-}" >>"$STATE"
}

valid_run() {
    local version="$1" run="$2"
    if ! printf '%s\n' "${VERSIONS[@]}" | grep -qxF "$version"; then
        echo "Version $version isn't one the suite runs on here (${VERSIONS[*]})." >&2
        exit 4
    fi
    if ! runs | grep -qxF "$run"; then
        echo "Unknown run '$run'; expected one of: $(runs | tr '\n' ' ')" >&2
        exit 4
    fi
}

start_args() {
    local version="$1" run="$2"
    if [[ "$FRAMEWORK" == RimTest ]]; then
        echo "{\"rimworldVersion\": \"$version\"}"
    elif [[ "$run" == suite ]]; then
        echo "{\"rimworldVersion\": \"$version\", \"runTests\": true}"
    else
        echo "{\"rimworldVersion\": \"$version\", \"testPlan\": \"${run#plan:}\"}"
    fi
}

# Prints the table of runs; returns 0 only if every run passed or was skipped on the current code.
show_status() {
    local version run entry result run_fingerprint detail complete=0
    for version in "${VERSIONS[@]}"; do
        while IFS= read -r run; do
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
    done
    return "$complete"
}

require_tests() {
    if [[ -z "$FRAMEWORK" ]]; then
        echo "This mod has no test project; bump_version.sh doesn't require $MARKER for it."
        exit 0
    fi
    if [[ ${#VERSIONS[@]} -eq 0 ]]; then
        echo "About/About.xml supports none of ${BUMP_CHECK_TEST_VERSIONS[*]}, so there is no version to run the suite on." >&2
        exit 4
    fi
}

command="${1:-}"
shift || true
case "$command" in
    plan)
        require_tests
        echo "Framework: $FRAMEWORK"
        echo "Versions: ${VERSIONS[*]}"
        echo "Code fingerprint: $FINGERPRINT"
        echo
        echo "Runs, one at a time (games_start, then the wait command; <game-id> is this project's GABS game):"
        for version in "${VERSIONS[@]}"; do
            while IFS= read -r run; do
                echo "  games_start {\"gameId\": \"<game-id>\", \"launchInputs\": $(start_args "$version" "$run")}"
                echo "  $0 wait $version $run"
                echo
            done < <(runs)
        done
        echo "Recorded results:"
        show_status || true
        ;;
    wait)
        require_tests
        version="${1:?usage: wait <version> <run> [--timeout SECONDS]}"
        run="${2:?usage: wait <version> <run> [--timeout SECONDS]}"
        shift 2
        valid_run "$version" "$run"
        wait_args=()
        [[ "$run" == plan:* ]] && wait_args+=(--plan)
        set +e
        .vscode/wait_for_test_runner.sh "${wait_args[@]}" "$@" "$version"
        status=$?
        set -e
        case "$status" in
            0) record "$version" "$run" passed ;;
            1) record "$version" "$run" failed "tests failed" ;;
            2) record "$version" "$run" failed "run didn't finish" ;;
            3) record "$version" "$run" failed "launch or build failed" ;;
            *) echo "Not recorded: the run has no result yet (wait_for_test_runner.sh exit code $status)." ;;
        esac
        if [[ "$FRAMEWORK" == RimTest && ( "$status" == 0 || "$status" == 1 ) ]]; then
            echo "RimTest Redux leaves the game running: stop it with games_stop before the next run."
        fi
        exit "$status"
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
            echo "framework: $FRAMEWORK"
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
        sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'
        [[ "$command" == -h || "$command" == --help ]] && exit 0
        exit 4
        ;;
esac
