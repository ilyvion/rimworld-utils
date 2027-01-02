#!/usr/bin/env bash
# Tracks the full test suite runs a release needs (the unit tests that run without the game, a smoke
# run on every supported version before 1.6, and the in-game tests on every test-capable supported
# version, on DevTools with every test plan) and writes the .full_suite release marker once all of them
# passed on the current code.
#
# Usage: full_suite.sh [--mod <folder>] <command> [args]
#
#   --mod <folder>                The mod. Only needed if the script isn't called through the mod's
#                                 .claude/skills link, which otherwise decides it. The current folder
#                                 never does.
#
#   plan                          List the commands for the runs still to do, and all recorded results.
#                                 One command does all of a version's in-game runs, except test plans
#                                 whose child logs would have the same name as another's (`two mods` and
#                                 `two_mods`): these are in further commands. Every command but `reset`
#                                 stops with exit code 4 if two plans' names differ only in case or not at
#                                 all, since DevTools can't tell them apart.
#   run all unit                  Run the unit tests on every supported version with
#                                 scripts/run_unit_tests.sh and record their result.
#   run <version> smoke [--timeout SECONDS]
#                                 Do a smoke run with scripts/smoke.sh and record its result.
#   run <version> <run>... [--timeout SECONDS]
#                                 Run them with scripts/run_tests.sh, all in one launch of the game, and
#                                 record the result of each. <run> is `suite` or `plan:<Name>`. Other
#                                 options of the two scripts, such as --wait, are passed on too. With
#                                 --fail-fast, the runs that it leaves out aren't recorded.
#   wait <version> <run>... [--timeout SECONDS]
#                                 Wait again for a launch that timed out, with
#                                 scripts/wait_for_test_runner.sh, and record its results. Takes the same
#                                 runs as the `run` command that started it.
#   skip <version> <run> <reason> Record a run as skipped (only with the user's agreement).
#   status                        Show recorded results; exits 0 only when every run passed or
#                                 was skipped on the current code.
#   finish                        Write .full_suite if `status` succeeds.
#   reset                         Forget all recorded results.
#
# Results are kept in .savedatafolder/bump-check-full-suite.state, each with a fingerprint of the files
# that can affect the run; a result counts until one of those changes. These files don't count for a run:
#   - every run: .github/, .git-blame-ignore-revs, and the companion tools (Source/*.BridgeTools/), also
#     those that a test project compiles, and their own test projects (Source/*.BridgeTools.Tests/ and
#     Source/*.BridgeTools.UnitTests/), since players never get them. The unit tests and the suite still
#     run these tests
#   - unit: the in-game test projects (Source/*.Tests/) and TestPlans/
#   - smoke: all test projects and TestPlans/
#   - suite: the unit test projects (Source/*.UnitTests/) and TestPlans/
#   - plan:<Name>: the unit test projects, the other test plans, and, if every job of the plan selects
#     its tests only by class, the self-contained fixture files (see isolated_fixtures) of other classes
# A test project that a project outside of the ones listed here refers to does count.
#
# Every launch replaces the logs in .savedatafolder/<version>/ (.savedatafolder/smoke/<version>/ for a
# smoke run), so when a run that starts the game ends, its logs are copied to .savedatafolder/bump-check-full-suite-logs/<version>-<run>/<date and time>/ (with
# `plan_` for `plan:`). For a launch with several runs, <run> is `several`. The newest 5 copies of each are
# kept.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

UTILS_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../../.." && pwd)"
# shellcheck source=../../../scripts/bump_check_lib.sh
source "$UTILS_DIR/scripts/bump_check_lib.sh"

mod="$(dirname "${BASH_SOURCE[0]}")/../../.."
# How to run this script again from any folder, for the commands it prints.
SELF="$(realpath --no-symlinks "$0")"
if [[ "${1:-}" == --mod && $# -ge 2 ]]; then
    mod="$2"
    SELF+=" --mod $(realpath --no-symlinks "$2")"
    shift 2
fi
case "${1:-}" in
    plan|run|wait|skip|status|finish|reset) ;;
    *)
        sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"
        [[ "${1:-}" == -h || "${1:-}" == --help ]] && exit 0
        exit 4
        ;;
esac
enter_mod "$mod" "pass --mod <folder> before the command" .claude/skills/bump-check-full-suite

STATE=".savedatafolder/bump-check-full-suite.state"
LOGS=".savedatafolder/bump-check-full-suite-logs"
LOG_COPIES=5
MARKER=".full_suite"
FRAMEWORK="$(detect_test_framework .)"
UNIT_TESTS="$(bump_check_unit_test_projects)"
mapfile -t VERSIONS < <(bump_check_test_versions)
mapfile -t SMOKE_VERSIONS < <(bump_check_smoke_versions)
LISTING="$(bump_check_listing)"
# Of the whole mod, for the marker.
FINGERPRINT="$(bump_check_hash <<<"$LISTING")"

# Each test plan's name (the first <name> in its file, which run_tests.sh --plan matches), and its file.
PLANS=()
declare -A PLAN_FILES=()
# The files of two plans whose names are the same, ignoring case.
SAME_NAME=""
declare -A files_by_name=()
if [[ "$FRAMEWORK" == DevTools && -d TestPlans ]]; then
    while IFS= read -r file; do
        name="$(rg -oP '(?<=<name>)[^<]+' "$file" | head -n 1 || true)"
        [[ -n "$name" ]] || continue
        [[ ! -v "files_by_name[${name,,}]" ]] || SAME_NAME="${files_by_name[${name,,}]} and $file"
        files_by_name[${name,,}]="$file"
        PLANS+=("$name")
        PLAN_FILES[$name]="$file"
    done < <(find TestPlans -name '*.xml' | sort)
fi

# The paths in the listing that match a regular expression.
listed() {
    cut -f2- <<<"$LISTING" | rg -P -- "$1" || true
}

# The listing without the given files and folders (which end with a slash).
listing_without() {
    printf '%s\n' "$@" | awk -F'\t' '
        NR == FNR { if ($0 ~ /\/$/) folders[$0]; else files[$0]; next }
        $2 in files { next }
        { for (folder in folders) if (index($2, folder) == 1) next; print }
    ' - <(printf '%s\n' "$LISTING")
}

# The folders of the test projects whose name ends with one of the given suffixes, except those that
# the build files of other projects refer to.
unused_projects() {
    local suffix folder name file found=true
    local -A unused=()
    for suffix in "$@"; do
        for folder in Source/*"$suffix"/; do
            [[ ! -d "$folder" ]] || unused[$folder]=1
        done
    done
    local build_files
    mapfile -t build_files < <(listed '\.(csproj|props|targets)$')
    while [[ "$found" == true ]]; do
        found=false
        for folder in "${!unused[@]}"; do
            name="$(basename "$folder")"
            for file in "${build_files[@]}"; do
                [[ -f "$file" && ! -v "unused[$(cut -d/ -f1-2 <<<"$file")/]" ]] || continue
                if rg -qF -e "$name/" -e "$name\\" "$file"; then
                    unset "unused[$folder]"
                    found=true
                    break
                fi
            done
        done
    done
    [[ ${#unused[@]} -eq 0 ]] || printf '%s\n' "${!unused[@]}" | sort
}

# The files of in-game tests that affect only the tests in them: they hold a single top-level type, a
# test fixture named like the file, which no other source file mentions and which does nothing when the
# game starts.
isolated_fixtures() {
    local file name line files sources
    local -A candidates=() mentions=()
    mapfile -t files < <(listed '^Source/[^/]+\.Tests/.*\.cs$')
    mapfile -t sources < <(listed '^Source/.*\.(cs|csproj)$')
    for file in "${files[@]}"; do
        name="$(basename "$file" .cs)"
        [[ -f "$file" && "$name" =~ ^[A-Za-z0-9_]+$ ]] || continue
        # Every top-level type, whose modifiers can be on the lines before it.
        line="$(rg -P '^(?:\w+ )*(?:class|struct|interface|enum|record|delegate)\b' "$file" || true)"
        if [[ "$line" =~ ^([a-z]+\ )*class\ $name([^A-Za-z0-9_]|$) && "$line" != *$'\n'* \
            && ! "$line" =~ (^|\ )static\  ]] \
            && rg -qP '^namespace [\w.]+;' "$file" && rg -qP '^\[(.*\W)?TestFixture\b' "$file" \
            && ! rg -qP '^global using|^\[(assembly|module):|HarmonyPatch|StaticConstructorOnStartup|ModuleInitializer' "$file"; then
            candidates[$file]="$name"
        fi
    done
    [[ ${#candidates[@]} -gt 0 ]] || return 0
    while IFS= read -r name; do
        mentions[$name]=$((${mentions[$name]:-0} + 1))
    done < <(rg -owHF -f <(printf '%s\n' "${candidates[@]}") -- "${sources[@]}" 2>/dev/null \
        | sort -u | sed 's/.*://')
    for file in "${!candidates[@]}"; do
        [[ "${mentions[${candidates[$file]}]:-0}" != 1 ]] || echo "$file"
    done | sort
}

# The classes that the jobs of the plan in file $1 select, one per line. Fails if a job can run others.
plan_classes() {
    local args job filter
    mapfile -t args < <(rg -oP '(?<=<commandLineArgs>).*?(?=</commandLineArgs>)' "$1")
    [[ ${#args[@]} -gt 0 && "$(rg -o '<commandLineArgs' "$1" | wc -l)" == "${#args[@]}" ]] || return 1
    for job in "${args[@]}"; do
        filter="${job//&quot;/\"}"
        [[ "$filter" =~ ^--test\ --where\ \"(class\ (==|=~)\ [A-Za-z0-9_]+(\ \|\|\ class\ (==|=~)\ [A-Za-z0-9_]+)*)\"$ ]] || return 1
        rg -oP '(?<=[=~] )\w+' <<<"${BASH_REMATCH[1]}"
    done
}

# Sets RUN_FINGERPRINTS to the fingerprint of the files that can affect each run. Runs that differ
# only in their version have the same one.
declare -A RUN_FINGERPRINTS=()
fingerprint_runs() {
    local run plan paths listing unit all fixtures classes other
    local common=(.github/ .git-blame-ignore-revs)
    mapfile -t unit < <(unused_projects .UnitTests)
    mapfile -t all < <(unused_projects .UnitTests .Tests)
    mapfile -t fixtures < <([[ ${#PLANS[@]} -eq 0 ]] || isolated_fixtures)
    local -A without=()
    without[unit]="$(unused_projects .Tests)"$'\n'TestPlans/
    without[smoke]="$(printf '%s\n' "${all[@]}")"$'\n'TestPlans/
    without[suite]="$(printf '%s\n' "${unit[@]}")"$'\n'TestPlans/
    for plan in "${PLANS[@]}"; do
        other="$(listed '^TestPlans/' | rg -vxF -- "${PLAN_FILES[$plan]}" || true)"
        if [[ ${#fixtures[@]} -gt 0 ]] && classes="$(plan_classes "${PLAN_FILES[$plan]}")"; then
            # A class filter with =~ also matches part of a name, a namespace or an assembly, so a file
            # counts if its text or path has the filter's value anywhere.
            other+=$'\n'"$(rg --files-without-match -iF -f <(echo "$classes") -- "${fixtures[@]}" \
                | rg -viF -f <(echo "$classes") || true)"
        fi
        without[plan:$plan]="$(printf '%s\n' "${unit[@]}")"$'\n'"$other"
    done
    for run in "${!without[@]}"; do
        mapfile -t paths < <(rg . <<<"${without[$run]}")
        listing="$(listing_without "${common[@]}" "${paths[@]}")"
        RUN_FINGERPRINTS[$run]="$(bump_check_hash <<<"$listing")"
    done
}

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
    printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "${RUN_FINGERPRINTS[$2]}" "${4:-}" >>"$STATE"
}

valid_run() {
    local version="$1" run="$2"
    # Not a pipe: rg -q's early exit could fail it with 141 and reject a valid run.
    if ! rg -qxF -- "$version $run" <<<"$(runs)"; then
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
    if [[ "$run" != smoke && -d "$source/earlier-launches" ]]; then
        cp -Rp -- "$source/earlier-launches" "$target/"
    fi
    echo "Logs of this run: $target"
    # The folder names sort by time.
    local copies=("$parent"/*/)
    while ((${#copies[@]} > LOG_COPIES)); do
        rm -rf -- "${copies[0]}"
        copies=("${copies[@]:1}")
    done
}

# Records the results of a launch with several runs, whose script ended with the exit code $2 and the output
# in the file $3, then exits with that code.
record_several() {
    local version="$1" status="$2" output="$3" run name result results="" left_out save_dir=".savedatafolder/$1"
    shift 3
    # The runs that --fail-fast left out, such as ", unit tests, test plan Some, ".
    left_out="$(sed -nE 's/^Left out (after a failure|because of --fail-fast): (.*)$/, \2, /p' "$output")"
    # With the other codes, nothing was started, so any earlier launches are those of another command.
    [[ ! "$status" =~ ^([01235]|124)$ ]] || results="$(earlier_test_run_results "$save_dir")"
    # Otherwise the latest launch has no log of its own, or its runs may still be going.
    [[ ! "$status" =~ ^[012]$ ]] || results+=$'\n'"$(latest_test_run_results "$save_dir")"
    for run in "$@"; do
        result="$(awk -F'\t' -v run="$run" '
            $1 == "unit tests" && run == "suite" || "plan:" substr($1, 11) == run && $1 ~ /^test plan / { print $2 }
        ' <<<"$results")"
        if [[ -z "$result" ]]; then
            name="unit tests"
            [[ "$run" != plan:* ]] || name="test plan ${run#plan:}"
            if [[ "$left_out" == *", $name, "* ]]; then
                echo "Not recorded: $run was left out because of --fail-fast."
                continue
            fi
            case "$status" in
                0) result=Passed ;;
                1 | 2) ;;
                3) record "$version" "$run" failed "launch or build failed"; continue ;;
                *) echo "Not recorded: $run has no result yet (exit code $status)."; continue ;;
            esac
        fi
        case "$result" in
            Passed) record "$version" "$run" passed ;;
            Failed) record "$version" "$run" failed "tests failed" ;;
            *) record "$version" "$run" failed "run didn't finish" ;;
        esac
    done
    exit "$status"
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

# Whether a run passed or was skipped, and nothing that can affect it changed since.
is_done() {
    local result run_fingerprint detail
    IFS=$'\t' read -r result run_fingerprint detail <<<"$(recorded "$1" "$2")"
    [[ "$run_fingerprint" == "${RUN_FINGERPRINTS[$2]}" && ("$result" == passed || "$result" == skipped) ]]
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
        if [[ "$run_fingerprint" != "${RUN_FINGERPRINTS[$run]}" ]]; then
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
    if [[ -n "$SAME_NAME" ]]; then
        echo "The test plans in $SAME_NAME have the same name, ignoring case, so DevTools would only ever run one of them. Rename one." >&2
        exit 4
    fi
    # Before a run starts, so that a change during the run makes its result outdated.
    fingerprint_runs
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
        echo "Commands for the runs still to do, one at a time:"
        commands=()
        in_game=""
        while read -r version run; do
            is_done "$version" "$run" && continue
            if [[ "$run" == unit || "$run" == smoke ]]; then
                commands+=("run $version $run")
                continue
            fi
            if [[ "$in_game" != "$version" ]]; then
                in_game="$version"
                first=${#commands[@]}
                # How many of the version's plans have each child log name.
                unset same_log
                declare -A same_log=()
            fi
            # The first command of the version without a plan that this one can't share a launch with.
            index=$first
            if [[ "$run" == plan:* ]]; then
                plan_log="$(test_plan_log_name "${run#plan:}")"
                index=$((first + ${same_log[$plan_log]:-0}))
                same_log[$plan_log]=$((${same_log[$plan_log]:-0} + 1))
            fi
            if ((index < ${#commands[@]})); then
                commands[index]+=" $(printf %q "$run")"
            else
                commands+=("run $version $(printf %q "$run")")
            fi
        done < <(runs)
        [[ ${#commands[@]} -eq 0 ]] || printf "  $SELF %s\n" "${commands[@]}"
        [[ ${#commands[@]} -gt 0 ]] || echo "  (none; write the marker with: $SELF finish)"
        echo
        echo "Recorded results:"
        show_status || true
        ;;
    run | wait)
        require_tests
        if [[ -z "${1:-}" || -z "${2:-}" ]]; then
            echo "usage: $command <version> <run>... [--timeout SECONDS]" >&2
            exit 4
        fi
        version="$1"
        run="$2"
        shift
        requested=()
        while [[ $# -gt 0 && "$1" != -* ]]; do
            valid_run "$version" "$1"
            requested+=("$1")
            shift
        done
        [[ ${#requested[@]} -gt 0 ]] || valid_run "$version" "$run"
        if [[ ${#requested[@]} -gt 1 && " ${requested[*]} " =~ \ (unit|smoke)\  ]]; then
            echo "Only the suite and test plans can share a launch." >&2
            exit 4
        fi
        if [[ "$run" == unit && ("$command" == wait || $# -gt 0) ]]; then
            echo "The unit tests can't be waited for and take no options; use: $SELF run all unit" >&2
            exit 4
        fi
        if [[ "$run" == smoke && "$command" == wait ]]; then
            echo "A smoke run can't be waited for; use: $SELF run $version smoke" >&2
            exit 4
        fi
        started="$(mktemp)"
        output="$(mktemp)"
        trap 'rm -f "$started" "$output"' EXIT
        set +e
        if [[ "$run" == unit ]]; then
            OBJ_DIR="${OBJ_DIR:-obj/agent}" scripts/run_unit_tests.sh
        elif [[ "$run" == smoke ]]; then
            scripts/smoke.sh "$@" "$version"
        elif [[ "$command" == run ]]; then
            run_args=()
            for name in "${requested[@]}"; do
                if [[ "$name" == plan:* ]]; then
                    run_args+=(--plan "${name#plan:}")
                else
                    run_args+=(--suite)
                fi
            done
            scripts/run_tests.sh "${run_args[@]}" "$@" "$version" | tee "$output"
        else
            wait_args=()
            [[ "$run" == plan:* ]] && wait_args+=(--plan)
            RUN_TESTS_STOP="scripts/run_tests.sh --stop $version" \
                scripts/wait_for_test_runner.sh "${wait_args[@]}" "$@" "$version" | tee "$output"
        fi
        status=$?
        set -e
        [[ ${#requested[@]} -eq 1 ]] || run=several
        if [[ "$run" != unit && "$status" =~ ^[01235]$ || "$run" == smoke && "$status" == 124 ]]; then
            save_logs "$version" "$run" "$started" || echo "Could not save the logs of this run." >&2
        fi
        [[ "$run" != several ]] || record_several "$version" "$status" "$output" "${requested[@]}"
        record_status "$version" "$run" "$status"
        ;;
    skip)
        require_tests
        if [[ -z "${1:-}" || -z "${2:-}" || -z "${3:-}" ]]; then
            echo "usage: skip <version> <run> <reason>" >&2
            exit 4
        fi
        version="$1"
        run="$2"
        reason="$3"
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
esac
exit
}
