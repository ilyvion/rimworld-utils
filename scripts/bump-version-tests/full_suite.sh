#!/usr/bin/env bash
# Tests how the full-suite release check and bump_version.sh handle a mod's unit tests that run
# without the game, its in-game tests and its smoke runs. Stand-ins for dotnet and the scripts that
# start the game decide whether they pass. The mods are never built, so releases skip the Harmony check.
#
# Usage: scripts/bump-version-tests/full_suite.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

full_suite=.claude/skills/bump-check-full-suite/full_suite.sh

mkdir "$base/bin"
cat >"$base/bin/dotnet" <<'STUB'
#!/usr/bin/env bash
echo "dotnet $*"
[[ "$1" != test ]] || exit "${UNIT_TEST_RESULT:-0}"
STUB
chmod +x "$base/bin/dotnet"
export PATH=$base/bin:$PATH
# Without the installed game, whose runtime would run the unit tests instead of dotnet.
export STEAM_COMMON=$base/no-steam

# Commits a mod for RimWorld 1.7, and the versions in $OLD_VERSIONS, with the given test projects: unit,
# game or both.
setup_mod() {
    setup "$1"
    echo "<ModMetaData><modVersion>1.0.0</modVersion><supportedVersions>
        $(printf '<li>%s</li>\n' ${OLD_VERSIONS:-} 1.7)
    </supportedVersions></ModMetaData>" >About/About.xml
    local kind
    for kind in "${@:2}"; do
        if [ "$kind" = unit ]; then
            mkdir Source/Mod.UnitTests
            echo '<PackageReference Include="xunit" />' >Source/Mod.UnitTests/Mod.UnitTests.csproj
        else
            mkdir Source/Mod.Tests
            echo '<ProjectReference Include="DevTools.csproj" />' >Source/Mod.Tests/Mod.Tests.csproj
        fi
    done
    git add . && git commit -qm "test: add projects"
}

setup_mod unit_only unit
run "$full_suite" plan
exited 0 && logged "run all unit" && ! logged "run 1.7 suite"
check "a mod with only unit tests has only that run"
touch .rimbridge_run
run scripts/bump_version.sh 1.1.0 --skip-harmony-check --skip-patch-check
exited 1 && logged "/bump-check-full-suite" && ! tagged 1.1.0
check "a release needs the marker when the mod only has unit tests"
UNIT_TEST_RESULT=1 run "$full_suite" run all unit
exited 1
check "failing unit tests fail the run"
run "$full_suite" finish
exited 1 && logged "failed (build or tests failed)" && [ ! -e .full_suite ]
check "failing unit tests keep the marker from being written"
run "$full_suite" run all unit
exited 0 && logged "dotnet test"
check "passing unit tests pass the run"
run "$full_suite" finish
exited 0 && [ -e .full_suite ]
check "the marker is written once the unit tests passed"
echo 'class New;' >Source/New.cs
run "$full_suite" status
exited 1 && logged "passed on other code (rerun)"
check "a result on other code doesn't count"
rm Source/New.cs
run scripts/bump_version.sh 1.1.0 --skip-harmony-check --skip-patch-check
exited 0 && tagged 1.1.0 && [ ! -e .full_suite ]
check "a release with the marker goes through"

setup_mod both unit game
run "$full_suite" plan
exited 0 && logged "run all unit" && logged "run 1.7 suite"
check "a mod with both projects has both runs"
run "$full_suite" run all unit
run "$full_suite" finish
exited 1 && logged "not run" && [ ! -e .full_suite ]
check "unit tests alone don't stand in for the in-game suite"
run "$full_suite" skip 1.7 suite "test"
run "$full_suite" finish
exited 0 && [ -e .full_suite ]
check "the marker is written once both are done"
run "$full_suite" run 1.7 unit
exited 4
check "unit tests aren't run for one version"
run "$full_suite" wait all unit
exited 4
check "there is no waiting for unit tests"

setup_mod game_only game
run "$full_suite" plan
exited 0 && logged "run 1.7 suite" && ! logged "unit"
check "a mod without unit tests has no run for them"

setup_mod logs game
mkdir TestPlans
echo '<TestPlan><name>Other</name></TestPlan>' >TestPlans/Other.xml
rm scripts && cp -Rs "$src" scripts && rm scripts/run_tests.sh scripts/wait_for_test_runner.sh
# Leaves the logs of a launch behind, as the game and its launcher do, with the marker $RUN_NAME.
cat >scripts/run_tests.sh <<'STUB'
#!/usr/bin/env bash
dir=.savedatafolder/1.7
mkdir -p "$dir"
[[ "${TEST_RESULT:-0}" != 6 ]] || exit 6
echo "$RUN_NAME" >"$dir/launch-build.log"
touch -d '1 second ago' "$dir/launch-build.log"
echo "$RUN_NAME" | tee "$dir/run_tests.log" "$dir/Player.log" >"$dir/Test.log"
[[ -z "${TEST_LOG:-}" ]] || printf '%s\n' "$TEST_LOG" >>"$dir/Test.log"
rm -rf "$dir/earlier-launches"
# The log of a launch that crashed, after which the game was launched again for the plan $LAST_RUN.
if [[ -n "${EARLIER_LOG:-}" ]]; then
    mkdir -p "$dir/earlier-launches/1"
    printf '%s\n' "$EARLIER_LOG" >"$dir/earlier-launches/1/Test.log"
    echo "test plan $LAST_RUN" >"$dir/earlier-launches/last-run"
fi
echo "arguments: $*"
[[ -z "${TEST_OUTPUT:-}" ]] || printf '%s\n' "$TEST_OUTPUT"
[[ "$*" != *--plan* ]] || echo "$RUN_NAME" >"$dir/Player-child0.log"
exit "${TEST_RESULT:-0}"
STUB
cp scripts/run_tests.sh scripts/wait_for_test_runner.sh
chmod +x scripts/run_tests.sh scripts/wait_for_test_runner.sh
logs=.savedatafolder/bump-check-full-suite-logs
# Whether a saved copy of log $2 of run $1 holds the marker $3.
saved() { rg -q -x -F -- "$3" "$logs/$1/"*"/$2" 2>/dev/null; }
copies() { find "$logs/$1" -mindepth 1 -maxdepth 1 -type d | wc -l; }

RUN_NAME=first TEST_RESULT=1 run "$full_suite" run 1.7 suite
exited 1 && logged "Logs of this run: $logs/1.7-suite/" && saved 1.7-suite Test.log first \
    && saved 1.7-suite Player.log first && saved 1.7-suite launch-build.log first
check "a failed run's logs are saved"
RUN_NAME=plan run "$full_suite" run 1.7 plan:Other
exited 0 && saved 1.7-plan_Other Player-child0.log plan && saved 1.7-suite Test.log first
check "a later run leaves the saved logs alone"
touch -d '1 hour ago' .savedatafolder/1.7/Player-child0.log
RUN_NAME=second run "$full_suite" run 1.7 suite
exited 0 && saved 1.7-suite Test.log first && saved 1.7-suite Test.log second
check "running the same run again keeps the earlier logs"
! saved 1.7-suite Player-child0.log plan
check "logs from before the launch aren't saved"
before=$(copies 1.7-suite)
TEST_RESULT=6 run "$full_suite" run 1.7 suite
exited 6 && [ "$(copies 1.7-suite)" = "$before" ]
check "a run that wasn't started saves no logs"
RUN_NAME=timeout TEST_RESULT=124 run "$full_suite" run 1.7 suite
exited 124 && [ "$(copies 1.7-suite)" = "$before" ]
check "a run that is still going saves no logs"
RUN_NAME=waited run "$full_suite" wait 1.7 suite
exited 0 && saved 1.7-suite Test.log waited
check "waiting for a run saves its logs"
for name in a b c d e; do
    RUN_NAME=$name run "$full_suite" run 1.7 suite
done
[ "$(copies 1.7-suite)" = 5 ] && saved 1.7-suite Test.log a && ! saved 1.7-suite Test.log waited \
    && [ "$(copies 1.7-plan_Other)" = 1 ]
check "only the newest five copies of each run are kept"
run "$full_suite" status
exited 0 && ! logged "other code"
check "saving logs doesn't make the results outdated"
echo '<TestPlan><name>My Plan</name></TestPlan>' >TestPlans/MyPlan.xml
# Whether the latest result of run $1 is $2.
result() { run "$full_suite" status; rg -q "^ +1\.7 +$1 +$2\$" "$log"; }
run "$full_suite" plan
logged 'run 1.7 plan:My\ Plan'
check "a plan's name is quoted in the command that runs it"
RUN_NAME=several TEST_RESULT=1 TEST_LOG='Test run 1 of 3: unit tests
Test runner finished. Result: Passed
Test run 2 of 3: test plan My Plan
Test runner finished. Result: Failed
Test plan finished. Result: Failed
Test run 3 of 3: test plan Other
Test runner finished. Result: Failed
Test plan finished. Result: Passed
All test runs finished. Result: Failed' run "$full_suite" run 1.7 suite 'plan:My Plan' plan:Other --timeout 9
exited 1 && logged "arguments: --suite --plan My Plan --plan Other --timeout 9 1.7" \
    && saved 1.7-several Test.log several && saved 1.7-several Player-child0.log several
check "several runs share a launch, whose logs are saved once"
result suite passed && result 'plan:My Plan' 'failed \(tests failed\)' && result plan:Other passed
check "each of several runs gets its own result"
RUN_NAME=crash TEST_RESULT=2 TEST_LOG='Test run 1 of 3: unit tests
Test runner finished. Result: Failed
Test run 2 of 3: test plan My Plan
Test plan finished. Result: Passed
Test run 3 of 3: test plan Other
Test runner finished. Result: Passed' run "$full_suite" run 1.7 suite 'plan:My Plan' plan:Other
exited 2 && result suite 'failed \(tests failed\)' && result 'plan:My Plan' passed \
    && result plan:Other "failed \\(run didn't finish\\)"
check "the runs that ended before the game exited keep their results"
export LAST_RUN=Other EARLIER_LOG='Test run 1 of 3: unit tests
Test runner finished. Result: Passed
Test run 2 of 3: test plan My Plan
Test runner finished. Result: Passed'
RUN_NAME=relaunched TEST_RESULT=2 TEST_LOG='Test runner finished. Result: Failed
Test plan finished. Result: Passed' run "$full_suite" run 1.7 suite 'plan:My Plan' plan:Other
exited 2 && result suite passed && result 'plan:My Plan' "failed \\(run didn't finish\\)" && result plan:Other passed
check "only the run in which the game crashed fails if the others were launched again"
[ "$(rg -l 'Test run 2 of 3' "$logs/1.7-several/"*/earlier-launches/1/Test.log | wc -l)" = 1 ]
check "the logs of a launch that crashed are saved with those of the next one"
"$full_suite" reset >/dev/null
TEST_RESULT=124 run "$full_suite" run 1.7 suite 'plan:My Plan' plan:Other
exited 124 && result suite passed && result plan:Other "not run"
check "a relaunch that is still going leaves the results of the runs before it"
unset LAST_RUN EARLIER_LOG
RUN_NAME=waited run "$full_suite" wait 1.7 suite 'plan:My Plan' plan:Other
exited 0&& result suite passed && result plan:Other passed
check "waiting for several runs records them all"
TEST_RESULT=124 run "$full_suite" run 1.7 suite plan:Other
exited 124 && logged "Not recorded: suite" && result suite passed
check "several runs that are still going aren't recorded"
"$full_suite" reset >/dev/null
TEST_RESULT=1 TEST_OUTPUT='Left out after a failure: test plan My Plan, test plan Other' TEST_LOG='Test run 1 of 3: unit tests
Test runner finished. Result: Failed
Left out after a failure: test plan My Plan, test plan Other
All test runs finished. Result: Failed' run "$full_suite" run 1.7 suite 'plan:My Plan' plan:Other --fail-fast
exited 1 && logged "Not recorded: plan:Other" && result suite 'failed \(tests failed\)' \
    && result 'plan:My Plan' "not run" && result plan:Other "not run"
check "the runs that --fail-fast left out after a failed run aren't recorded"
for command in run wait; do
    "$full_suite" reset >/dev/null
    TEST_RESULT=2 TEST_OUTPUT='Left out because of --fail-fast: test plan Other' TEST_LOG='Test run 1 of 3: unit tests
Test runner finished. Result: Passed
Test run 2 of 3: test plan My Plan' run "$full_suite" "$command" 1.7 suite 'plan:My Plan' plan:Other
    exited 2 && result suite passed && result 'plan:My Plan' "failed \\(run didn't finish\\)" \
        && result plan:Other "not run"
    check "the runs that --fail-fast left out after a crash aren't recorded ($command)"
done
TEST_RESULT=2 TEST_OUTPUT='Not started: test plan Other' TEST_LOG='Test run 1 of 2: unit tests' \
    run "$full_suite" run 1.7 suite plan:Other
exited 2 && result plan:Other "failed \\(run didn't finish\\)"
check "a run without a result that --fail-fast didn't leave out is recorded as failed"
TEST_RESULT=3 run "$full_suite" run 1.7 suite plan:Other
exited 3&& result suite 'failed \(launch or build failed\)' && result plan:Other 'failed \(launch or build failed\)'
check "a failed launch fails all of its runs"
run "$full_suite" run 1.7 suite plan:Missing
exited 4 && logged "Unknown run '1.7 plan:Missing'"
check "an unknown run among several is refused"
for arguments in run "run 1.7" "wait 1.7" skip "skip 1.7" "skip 1.7 suite"; do
    # shellcheck disable=SC2086 # several arguments
    run "$full_suite" $arguments
    exited 4 && logged "usage: ${arguments%% *} <version>"
    check "missing arguments are a usage error ($arguments)"
done

OLD_VERSIONS=1.6 setup_mod similar_plans game
mkdir TestPlans
number=0
for name in 'My Plan' My_Plan Other my.plan my_Plan2 my/plan; do
    number=$((number + 1))
    echo "<TestPlan><name>$name</name></TestPlan>" >"TestPlans/$number.xml"
done
# The commands that the script listed, without its path.
commands() { rg -o '(?<=full_suite.sh )run .*' --pcre2 "$log"; }
run "$full_suite" plan
exited 0 && diff <(commands) - >>"$log" <<'EXPECTED'
run 1.6 suite plan:My\ Plan plan:Other plan:my.plan plan:my_Plan2
run 1.6 plan:My_Plan
run 1.6 plan:my/plan
run 1.7 suite plan:My\ Plan plan:Other plan:my.plan plan:my_Plan2
run 1.7 plan:My_Plan
run 1.7 plan:my/plan
EXPECTED
check "plans whose child logs would have the same name get commands of their own"
echo '<TestPlan><name>other</name></TestPlan>' >TestPlans/Z.xml
clash="TestPlans/3.xml and TestPlans/Z.xml"
run "$full_suite" plan
exited 4 && logged "$clash" && ! logged "full_suite.sh run"
check "plans whose names differ only in case have to be renamed"
run "$full_suite" run 1.7 plan:other
exited 4 && logged "$clash"
check "a plan that can't be told from another one isn't run"
echo '<TestPlan><name>Other</name></TestPlan>' >TestPlans/Z.xml
run "$full_suite" plan
exited 4 && logged "$clash"
check "plans with the same name have to be renamed"

OLD_VERSIONS="1.5 1.6" setup_mod reruns unit game
mkdir TestPlans Source/Mod
# Writes a self-contained test fixture named $1 in the in-game test project.
fixture() {
    printf '%s\n' 'using DevTools.Testing;' '' 'namespace Mod.Tests;' '' '[TestFixture(TestType.MainMenu)]' \
        "internal sealed class $1" '{' "    // ${2:-}" '}' >"Source/Mod.Tests/$1.cs"
}
plan() {
    echo "<TestPlan><name>$1</name><jobs><li><name>Job</name><commandLineArgs>--test$2</commandLineArgs></li></jobs></TestPlan>" \
        >"TestPlans/$1.xml"
}
fixture MenuTests
fixture OtherTests
fixture BulkLoadTests
echo 'internal static class Helper;' >Source/Mod.Tests/Helper.cs
echo 'class Code;' >Source/Mod/Code.cs
plan Exact ' --where "class == OtherTests"'
plan Part ' --where "class =~ Bulk || class == OtherTests"'
plan Whole ''
git add . && git commit -qm "test: add tests"
# The runs in the commands that the script listed, as "<version> <run>".
listed_runs() {
    rg -o '(?<=full_suite.sh run ).*' --pcre2 "$log" | awk '{ for (i = 2; i <= NF; i++) print $1, $i }' | sort
}
all_runs=$(run "$full_suite" plan && listed_runs)
run "$full_suite" plan
[ "$(rg -c 'full_suite.sh run 1\.[67] ' "$log")" = 2 ] \
    && logged "full_suite.sh run 1.7 suite plan:Exact plan:Part plan:Whole"
check "a version's in-game runs share one command"
# Counts every run as passed on the current code.
pass_all() {
    local version run_name
    while read -r version run_name; do
        "$full_suite" skip "$version" "$run_name" test >/dev/null
    done <<<"$all_runs"
}
# Whether the change made only the runs that the arguments match (a regular expression) outdated, then
# takes it back.
outdated() {
    run "$full_suite" plan
    git add -A -- ':!.savedatafolder' && git reset -q --hard
    diff <(listed_runs) <(rg -- "$1" <<<"$all_runs") >>"$log"
}
pass_all
run "$full_suite" plan
exited 0 && [ "$(wc -l <<<"$all_runs")" = 10 ] && logged "(none; write the marker" && ! logged "run 1.7"
check "a plan lists only the runs still to do"
fixture MenuTests changed
outdated 'suite|Whole'
check "a changed test repeats the suites, and only the plans that can run it"
fixture OtherTests changed
outdated 'suite|plan'
check "a changed test repeats the plans that select it"
fixture BulkLoadTests changed
outdated 'suite|Part|Whole'
check "a changed test repeats the plans that select part of its name"
echo '// changed' >>Source/Mod.Tests/Helper.cs
outdated 'suite|plan'
check "a changed helper of the tests repeats every in-game test run"
fixture OtherTests MenuTests && git commit -qam "test: mention" && pass_all
fixture MenuTests changed
outdated 'suite|plan'
check "a changed test that another file mentions repeats every plan"
echo '[HarmonyPatch]' >>Source/Mod.Tests/BulkLoadTests.cs
outdated 'suite|plan'
check "a changed test with a patch repeats every plan"
echo 'class New;' >Source/Mod.UnitTests/New.cs
outdated 'unit'
check "a changed unit test repeats only the unit tests"
echo '<!-- changed -->' >>TestPlans/Exact.xml
outdated 'Exact'
check "a changed test plan repeats only that plan"
mkdir -p .github && echo 'changed' >.github/workflow.yml
outdated '^$'
check "a changed workflow repeats nothing"
mkdir Source/Mod.BridgeTools && echo 'class Tool;' >Source/Mod.BridgeTools/Tool.cs
outdated '^$'
check "a new companion tool repeats nothing"
mkdir Source/Mod.BridgeTools.{Tests,UnitTests}
echo 'class ToolTests;' | tee Source/Mod.BridgeTools.{Tests,UnitTests}/ToolTests.cs >/dev/null
outdated '^$'
check "new tests of a companion tool repeat nothing"
echo '// changed' >>Source/Mod/Code.cs
outdated .
check "a change to the mod repeats everything"
echo '<Compile Include="..\Mod.Tests\Helper.cs" />' >>Source/Mod.UnitTests/Mod.UnitTests.csproj
git commit -qam "test: share" && pass_all
echo '// changed' >>Source/Mod.Tests/Helper.cs
outdated 'unit|suite|plan'
check "unit tests that use a file of the in-game tests are repeated with it"
fixture MenuTests changed
run "$full_suite" finish
exited 1 && [ ! -e .full_suite ]
check "a changed test keeps the marker from being written until its runs are repeated"

setup_mod none
run "$full_suite" plan
exited 0 && logged "no test project"
check "a mod without tests needs no check"
touch .rimbridge_run
run scripts/bump_version.sh 1.1.0 --skip-harmony-check --skip-patch-check
exited 0 && tagged 1.1.0
check "a mod without tests is released without the marker"

OLD_VERSIONS="1.4 1.5" setup_mod smoke
rm scripts && cp -Rs "$src" scripts && rm scripts/smoke.sh
# Leaves the logs of a smoke run behind, with the marker $RUN_NAME.
cat >scripts/smoke.sh <<'STUB'
#!/usr/bin/env bash
echo "smoke.sh $*"
dir=.savedatafolder/smoke/${!#}
[[ "${SMOKE_RESULT:-0}" != 6 ]] || exit 6
[[ -z "${NOT_PREPARED:-}" ]] || exit 3
mkdir -p "$dir"
echo "$RUN_NAME" >"$dir/dependencies-build.log"
sleep 0.05
echo "$RUN_NAME" | tee "$dir/launch-build.log" "$dir/Player.log" >"$dir/SmokeTest.log"
exit "${SMOKE_RESULT:-0}"
STUB
chmod +x scripts/smoke.sh
git add . && git commit -qm "test: stub"
run "$full_suite" plan
exited 0 && logged "run 1.4 smoke" && logged "run 1.5 smoke" && ! logged "1.7 smoke" && ! logged "1.7 suite"
check "a mod without tests has a smoke run for each version before 1.6"
touch .rimbridge_run
run scripts/bump_version.sh 1.1.0 --skip-harmony-check --skip-patch-check
exited 1 && logged "/bump-check-full-suite" && ! tagged 1.1.0
check "a release needs the marker when the mod only has smoke runs"
RUN_NAME=errors SMOKE_RESULT=1 run "$full_suite" run 1.5 smoke
exited 1 && saved 1.5-smoke SmokeTest.log errors && saved 1.5-smoke dependencies-build.log errors
check "a failed smoke run's logs are saved"
run "$full_suite" status
exited 1 && logged "failed (the game logged errors)"
check "a smoke run with errors is recorded as failed"
before=$(copies 1.5-smoke)
SMOKE_RESULT=6 run "$full_suite" run 1.5 smoke
exited 6 && logged "Not recorded" && [ "$(copies 1.5-smoke)" = "$before" ]
check "a smoke run that wasn't started isn't recorded"
sleep 0.05
NOT_PREPARED=1 run "$full_suite" run 1.5 smoke
exited 3 && [ "$(rg -l -x -F errors "$logs/1.5-smoke/"*/SmokeTest.log | wc -l)" = 1 ]
check "a smoke run that failed before its first log doesn't save an earlier run's logs"
RUN_NAME=slow SMOKE_RESULT=124 run "$full_suite" run 1.5 smoke --timeout 9
exited 124 && logged "smoke.sh --timeout 9 1.5" && saved 1.5-smoke Player.log slow
check "a smoke run that timed out has ended, so its logs are saved"
run "$full_suite" status
exited 1 && logged "failed (timed out)"
check "a smoke run that timed out is recorded as failed"
run "$full_suite" wait 1.5 smoke
exited 4
check "there is no waiting for a smoke run"
RUN_NAME=good run "$full_suite" run 1.5 smoke
run "$full_suite" finish
exited 1 && logged "not run" && [ ! -e .full_suite ]
check "every version needs its smoke run"
RUN_NAME=good run "$full_suite" run 1.4 smoke
run "$full_suite" finish
exited 0 && [ -e .full_suite ]
check "the marker is written once the smoke runs passed"
run scripts/bump_version.sh 1.1.0 --skip-harmony-check --skip-patch-check
exited 0 && tagged 1.1.0
check "a release with passed smoke runs goes through"

OLD_VERSIONS=1.5 setup_mod smoke_and_game game
run "$full_suite" plan
exited 0 && logged "run 1.5 smoke" && logged "run 1.7 suite" && ! logged "run 1.5 suite"
check "a mod with in-game tests has smoke runs on the old versions only"

finish
