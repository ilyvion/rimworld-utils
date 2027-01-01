#!/usr/bin/env bash
# Checks which checks test_tools.sh runs and how it reports them, in a throwaway copy of the
# repository's layout with fake dotnet and uvx commands that record their arguments.
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
base=$(mktemp -d -t test-tools-tests.XXXXXX)
repo=$base/repo
mkdir -p "$repo/scripts/a-tests" "$repo/.claude/skills/b" "$base/bin" "$base/mod"
cp "$src/test_tools.sh" "$repo/scripts/"
ln -s "$repo/scripts" "$base/mod/scripts"
git -C "$repo" init -q

add_script() {
    printf '%s\n' '#!/usr/bin/env bash' "$2" >"$1"
    chmod +x "$1"
}
for command in dotnet uvx; do
    # shellcheck disable=SC2016 # expanded by the fake command
    add_script "$base/bin/$command" 'echo "$(basename "$0") $*" >>"$CALLS"; [[ " $* " != *" ${FAIL:-none} "* ]]'
done
export PATH="$base/bin:$PATH" CALLS="$base/calls"
# shellcheck disable=SC2016 # expanded by the fake script
add_script "$repo/scripts/check_agent_docs.py" 'echo "agent-docs" >>"$CALLS"; [ "${FAIL:-}" != agent-docs ]'
# shellcheck disable=SC2016 # expanded by the fake script
add_script "$repo/scripts/update_headers.py" 'echo "headers $*" >>"$CALLS"; [ "${FAIL:-}" != headers ]'
# shellcheck disable=SC2016 # expanded by the fake script
add_script "$repo/scripts/check_lore_samples.py" 'echo "lore-samples$*" >>"$CALLS"; [ "${FAIL:-}" != "lore-samples$*" ]'
# shellcheck disable=SC2016 # expanded by the fake script
add_script "$repo/scripts/check_testkit.sh" 'echo "testkit" >>"$CALLS"; [ "${FAIL:-}" != testkit ]'
# shellcheck disable=SC2016 # expanded by the fake script
add_script "$repo/scripts/check_devtools_docs.py" 'echo "what changed in DevTools"; [ "${FAIL:-}" != devtools-docs ]'

add_script "$repo/scripts/a-tests/passes.sh" 'echo hidden output'
add_script "$repo/scripts/a-tests/common.sh" 'echo sourced only; exit 1'
printf '%s\n' '#!/usr/bin/env python3' >"$repo/.claude/skills/b/test_b.py"
chmod +x "$repo/.claude/skills/b/test_b.py"

run() {
    : >"$CALLS"
    output=$("$@" 2>&1)
    code=$?
}
exited() { [ "$code" = "$1" ]; }
printed() { [[ "$output" == *"$1"* ]]; }
called() { [[ "$(<"$CALLS")" == *"$1"* ]]; }

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        failed=1
    fi
}

run "$repo/scripts/test_tools.sh"
exited 0 && printed "ok    scripts/a-tests/passes.sh" && printed "ok    .claude/skills/b/test_b.py" \
    && called "dotnet test" && called " shellcheck " && called "ruff" && called "actionlint" \
    && called "csharpier" && called "agent-docs" && called "lore-samples" && called "testkit"
check "every group runs without arguments"
! printed "common.sh" && ! printed "hidden output"
check "common.sh isn't run as a test, and a passing check's output isn't printed"

[[ $'\n'"$(<"$CALLS")"$'\n' == *$'\nheaders --check\n'* ]]
check "the headers of the source files are checked, and not changed"

called "scripts/test_tools.sh"
check "shellcheck gets files that git doesn't track yet"

pinned=$(rg -o 'csharpier@[0-9.]+' "$src/../.github/workflows/build_mod.yml")
[ -n "$pinned" ] && called " $pinned "
check "csharpier has the version that build_mod.yml checks the mods with"
[ -n "$pinned" ] && [ "$(sed -n 's/^CSHARPIER=//p' "$src/build_all.sh")" = "$pinned" ]
check "build_all.sh formats with that version too"

run "$repo/scripts/test_tools.sh" scripts
exited 0 && printed "passes.sh" && [ ! -s "$CALLS" ]
check "only the named group runs"

run "$repo/scripts/test_tools.sh" lore
exited 0 && [ "$(<"$CALLS")" = lore-samples ]
check "the lore group leaves out the samples that need the Laboratory"

for tool in none testkit; do
    FAIL=$tool run "$repo/scripts/test_tools.sh" testkit
    [ "$(<"$CALLS")" = $'testkit\nlore-samples--with-laboratory' ]
    check "the testkit group compiles the samples with the Laboratory after check_testkit.sh (failing: $tool)"
done

run "$base/mod/scripts/test_tools.sh" scripts
exited 0 && printed "ok    .claude/skills/b/test_b.py"
check "a mod's scripts symlink checks rimworld-utils"

# Both ruff and csharpier are called with "check", so these name what only one of them gets.
for tool in test shellcheck --no-cache "-- check" actionlint agent-docs headers lore-samples testkit \
    lore-samples--with-laboratory; do
    FAIL=$tool run "$repo/scripts/test_tools.sh"
    exited 1 && printed "FAIL  "
    check "a failure of the tool called with '$tool' fails the run"
done

run "$repo/scripts/test_tools.sh" lint
exited 0 && ! printed "note  " && ! printed "what changed in DevTools"
check "nothing is said about devtools/ when it is up to date"

FAIL=devtools-docs run "$repo/scripts/test_tools.sh" lint
exited 0 && printed "note  devtools/" && printed "what changed in DevTools"
check "a change in DevTools is printed without failing the run"

FAIL=devtools-docs run "$repo/scripts/test_tools.sh" lore
exited 0 && ! printed "note  "
check "only the lint group looks at DevTools"

add_script "$repo/scripts/a-tests/fails.sh" 'echo the reason; exit 3'
run "$repo/scripts/test_tools.sh" scripts
exited 1 && printed "FAIL  scripts/a-tests/fails.sh" && printed "the reason" && printed "ok    scripts/a-tests/passes.sh"
check "a failed test's output is printed and the other tests still run"
rm "$repo/scripts/a-tests/fails.sh"

mkdir "$repo/scripts/launch-tests"
# shellcheck disable=SC2016 # expanded by the fake scripts
{
    add_script "$repo/scripts/a-tests/slow.sh" 'sleep 1; echo "slow ended" >>"$CALLS"'
    add_script "$repo/scripts/launch-tests/test_relaunch.py" 'echo relaunch >>"$CALLS"; [ "${FAIL:-}" != relaunch ]'
}
run "$repo/scripts/test_tools.sh" scripts
exited 0 && [ "$(<"$CALLS")" = $'slow ended\nrelaunch' ] && printed "ok    scripts/launch-tests/test_relaunch.py"
check "test_relaunch.py starts once the other checks have ended"
[ -x "$src/launch-tests/test_relaunch.py" ]
check "test_relaunch.py has the name that test_tools.sh knows it by"
FAIL=relaunch run "$repo/scripts/test_tools.sh" scripts
exited 1 && printed "FAIL  scripts/launch-tests/test_relaunch.py" && printed "ok    scripts/a-tests/slow.sh"
check "a failure of test_relaunch.py fails the run"
rm -r "$repo/scripts/a-tests/slow.sh" "$repo/scripts/launch-tests"

echo 'exit 0' >"$repo/scripts/a-tests/not_executable.sh"
run "$repo/scripts/test_tools.sh" scripts
exited 1 && printed "FAIL  scripts/a-tests/not_executable.sh"
check "a test that isn't executable fails instead of being skipped"

run "$repo/scripts/test_tools.sh" unknown
exited 4
check "an unknown group is rejected"

if [ "$failed" = 0 ]; then
    rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
