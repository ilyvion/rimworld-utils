#!/usr/bin/env bash
# Tests the result wait_for_test_runner.sh prints for a finished DevTools run, in throwaway folders.
#
# Usage: scripts/launch-tests/test_wait_summary.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
base=$(mktemp -d -t launch-tests.XXXXXX)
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
