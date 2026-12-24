#!/usr/bin/env bash
# Tests how the full-suite release check and bump_version.sh handle a mod's unit tests that run
# without the game. A stand-in for dotnet decides whether they pass.
#
# Usage: scripts/bump-version-tests/full_suite.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

full_suite=$src/../.claude/skills/bump-check-full-suite/full_suite.sh

mkdir "$base/bin"
cat >"$base/bin/dotnet" <<'STUB'
#!/usr/bin/env bash
echo "dotnet $*"
[[ "$1" != test ]] || exit "${UNIT_TEST_RESULT:-0}"
STUB
chmod +x "$base/bin/dotnet"
export PATH=$base/bin:$PATH

# Commits a mod for RimWorld 1.7 with the given test projects: unit, game or both.
setup_mod() {
    setup "$1"
    echo '<ModMetaData><modVersion>1.0.0</modVersion><supportedVersions>
        <li>1.7</li>
    </supportedVersions></ModMetaData>' >About/About.xml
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
run scripts/bump_version.sh 1.1.0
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
run scripts/bump_version.sh 1.1.0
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

setup_mod none
run "$full_suite" plan
exited 0 && logged "no test project"
check "a mod without tests needs no check"
touch .rimbridge_run
run scripts/bump_version.sh 1.1.0
exited 0 && tagged 1.1.0
check "a mod without tests is released without the marker"

finish
