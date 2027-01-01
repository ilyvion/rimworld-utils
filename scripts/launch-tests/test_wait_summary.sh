#!/usr/bin/env bash
# Tests the result wait_for_test_runner.sh prints for a finished DevTools run, in throwaway folders.
#
# Usage: scripts/launch-tests/test_wait_summary.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder launch-tests.test_wait_summary) || exit 1
mod=$base/Mod
save_dir=$mod/.savedatafolder/1.7
mkdir -p "$save_dir" "$mod/Source/Mod.Tests"
ln -s "$src" "$mod/scripts"
echo '<ProjectReference Include="DevTools.csproj" />' >"$mod/Source/Mod.Tests/Mod.Tests.csproj"
# Logs only count when newer than the launch's build log.
touch -d "-1 minute" "$save_dir/launch-build.log"
touch "$save_dir/Player.log"

# Runs the script on a Test.log with the lines given on stdin, "~" standing for a tab.
run() {
    rm -f "$save_dir"/{launch-pending,launch-failed}
    echo 0 >"$save_dir/game-exited"
    tr '~' '\t' >"$save_dir/Test.log"
    output=$("$mod/scripts/wait_for_test_runner.sh" "$@" --timeout 1 1.7 2>&1 </dev/null)
    code=$?
}

failed=0
# Checks the exit code and that a line of the output is exactly the given one.
expect() {
    if [ "$code" = "$2" ] && rg -qxF -- "$3" <<<"$output"; then
        echo "ok    $1"
    else
        echo "FAIL  $1 (exit code $code)"
        printf '%s\n' "$output" | sed 's/^/      /'
        failed=1
    fi
}

run <<'LOG'
Tests finished in 20 ms with 0 Failed, 12 Passed
Test runner finished. Result: Passed
LOG
expect "passed tests are counted without verbose logging" 0 "Passed: 12, Failed: 0"

run <<'LOG'
[Passed]    FooTests (1 ms)
--~[Passed]    A (1 ms)
--~[Skipped]   B (0 ms)
--~[Skipped]   C (0 ms)

Tests finished in 20 ms with 0 Failed, 1 Passed, 2 Skipped.
Test runner finished. Result: Passed
LOG
expect "skipped tests are shown" 0 "Passed: 1, Failed: 0, Skipped: 2"

run <<'LOG'
[Failed]    FooTests (1 ms)  Exception thrown!
--~[Failed]    A (0 ms)  Exception thrown!
--~[Canceled]  B (0 ms)
--~[NotRun]    C (0 ms)

Tests finished in 20 ms with 0 Failed, 0 Passed
Test runner finished. Result: Failed
LOG
expect "tests missing from DevTools' totals are counted from their lines" 1 \
    "Passed: 0, Failed: 1, Canceled: 1, NotRun: 1"

run <<'LOG'
[Failed]    FooTests (0 ms)  Test.Fail  Failed to set up FooTests!
--~[Skipped]   A (0 ms)

Tests finished in 20 ms with 0 Failed, 0 Passed
Test runner finished. Result: Failed
LOG
expect "the failure of a fixture without failed tests is printed" 1 \
    "[Failed]    FooTests (0 ms)  Test.Fail  Failed to set up FooTests!"

run <<'LOG'
--~[Passed]    A (1 ms)
--~[Passed]    B (1 ms)

Test runner finished. Result: Passed
LOG
expect "a log without totals is counted from its lines" 0 "Passed: 2, Failed: 0"

run --plan <<'LOG'
Tests finished in 20 ms with 0 Failed, 10 Passed, 3 Skipped.
Test runner finished. Result: Passed
Tests finished in 50 ms with 0 Failed, 1 Passed
Test plan finished. Result: Passed
LOG
expect "a plan's jobs and their tests are added up" 0 "Passed: 11, Failed: 0, Skipped: 3"

# A launch with the unit tests and two plans, whose jobs' games write to the same log. Its arguments are
# the results of the three runs and the last line.
several_runs() {
    echo "Test run 1 of 3: unit tests"
    echo "Tests finished in 20 ms with 0 Failed, 10 Passed"
    [ "$1" = Incomplete ] || echo "Test runner finished. Result: $1"
    echo "Test run 2 of 3: test plan One"
    echo "Test runner finished. Result: Passed"
    echo "Tests finished in 50 ms with 0 Failed, 1 Passed"
    [ "$2" = Incomplete ] || echo "Test plan finished. Result: $2"
    echo "Test run 3 of 3: test plan Two"
    echo "Test runner finished. Result: Passed"
    [ "$3" = Incomplete ] || echo "Test plan finished. Result: $3"
    [ -z "${4:-}" ] || echo "All test runs finished. Result: $4"
}

run < <(several_runs Passed Passed Passed Passed)
expect "several runs pass if all of them passed" 0 "Passed: 11, Failed: 0"
run < <(several_runs Passed Failed Passed Failed)
expect "several runs fail if one of them failed" 1 "  test plan One: Failed"
expect "the other runs keep their own result" 1 "  test plan Two: Passed"
run < <(several_runs Incomplete Passed Passed Incomplete)
expect "a run without matching tests makes several runs incomplete" 2 "  unit tests: Incomplete"
run < <(several_runs Passed Passed Incomplete)
expect "the results of a game that exited early are those of its runs" 2 "  test plan Two: Incomplete"
run <<'LOG'
Test run 1 of 2: unit tests
[Failed]    FooTests (1 ms)
--~[Failed]    A (1 ms)  Expected 1
  at Foo.A() [0x1]
--~[Passed]    B (1 ms)
Test runner finished. Result: Failed
Test run 2 of 2: test plan One
LOG
expect "the failures of a game that exited early are printed" 2 "$(printf -- '--\t[Failed]    A (1 ms)  Expected 1')"
[[ "$output" != *"at Foo.A()"* && "$output" == *"[Failed]"*"without finishing the run"* ]] || code="$code, wrong order or stack frames"
expect "they come before the end of Player.log, without stack frames" 2 "  test plan One: Incomplete"
rm "$save_dir/game-exited"
output=$("$mod/scripts/wait_for_test_runner.sh" --timeout 1 1.7 2>&1 </dev/null)
code=$?
expect "several runs haven't ended when the first of them has" 124 \
    "Waiting for the DevTools test run on RimWorld 1.7 ($save_dir)"
echo 0 >"$save_dir/game-exited"

run <<'LOG'
Test run 1 of 3: unit tests
[Failed]    FooTests (1 ms)
--~[Failed]    A (1 ms)  Expected 1
Tests finished in 20 ms with 1 Failed, 0 Passed
Test runner finished. Result: Failed
Left out after a failure: test plan One, test plan Two
All test runs finished. Result: Failed
LOG
expect "the runs that --fail-fast left out are named" 1 "Left out after a failure: test plan One, test plan Two"
[ "$(rg -c '^Left out' <<<"$output")" = 1 ] || code="$code, named twice"
expect "the last failure ends before the lines at the end of the run" 1 "  unit tests: Failed"

run <<'LOG'
Exception thrown while running tests, the run was aborted.
System.Reflection.TargetInvocationException: Exception has been thrown by the target of an invocation.
 ---> System.InvalidOperationException: Broken constructor
  at Foo..ctor() [0x1]
   --- End of inner exception stack trace ---
  at Bar() [0x1]
Test runner finished. Result: Failed
LOG
expect "the exception that aborted a run is printed" 1 " ---> System.InvalidOperationException: Broken constructor"

rm "$save_dir"/{Test.log,game-exited}
touch "$save_dir/launch-pending"
echo "Waiting for ModB on RimWorld 1.7 (/mods/ModB), which is being installed or started" \
    >"$save_dir/launch-build.log"
output=$("$mod/scripts/wait_for_test_runner.sh" --timeout 1 1.7 2>&1 </dev/null)
code=$?
expect "a timeout while the launch waits for another mod says so" 124 \
    "Waiting for ModB on RimWorld 1.7 (/mods/ModB), which is being installed or started"

if [ "$failed" = 0 ]; then
    rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
