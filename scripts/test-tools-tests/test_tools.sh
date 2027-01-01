#!/usr/bin/env bash
# Checks which checks test_tools.sh runs and how it reports them, in a throwaway copy of the
# repository's layout with fake dotnet and uvx commands that record their arguments.
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder test-tools-tests) || exit 1
repo=$base/repo
export LOCK=$base/home/.cache/rimworld-utils/build-lock
mkdir -p "$repo/scripts/a-tests" "$repo/.claude/skills/b" "$base/bin" "$base/mod" "$(dirname "$LOCK")"
cp "$src/test_tools.sh" "$src/build_lock_lib.sh" "$src/test_folder_lib.sh" "$repo/scripts/"
ln -s "$repo/scripts" "$base/mod/scripts"
git -C "$repo" init -q

add_script() {
    printf '%s\n' '#!/usr/bin/env bash' "$2" >"$1"
    chmod +x "$1"
}
# shellcheck disable=SC2016 # expanded by the fake command
add_script "$base/bin/uvx" 'echo "uvx $*" >>"$CALLS"; [[ " $* " != *" ${FAIL:-none} "* ]]'
# Also records whether the build lock is held while it runs.
# shellcheck disable=SC2016 # expanded by the fake command
add_script "$base/bin/dotnet" 'lock=held; flock --nonblock "$LOCK" true && lock=free
echo "dotnet $* (lock $lock)" >>"$CALLS"; [[ " $* " != *" ${FAIL:-none} "* ]]'
export PATH="$base/bin:$PATH" CALLS="$base/calls" HOME="$base/home"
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

run "$repo/scripts/test_tools.sh" dotnet
mapfile -t calls <"$CALLS"
exited 0 && [[ ${#calls[@]} == 2 && "${calls[0]}" == "dotnet build "*" -warnaserror "*"(lock held)" ]]
check "the dotnet group builds with the build lock, and with warnings as errors"
[[ "${calls[1]:-}" == "dotnet test "*" --no-build "*"(lock free)" ]]
check "the dotnet group's tests run without the build lock and build nothing"

mkdir "$repo/Some.Tests"
touch "$repo/Some.Tests/Some.Tests.csproj"
run "$repo/scripts/test_tools.sh" Some.Tests
mapfile -t calls <"$CALLS"
exited 0 && [[ ${#calls[@]} == 2 && "${calls[0]}" == "dotnet build Some.Tests/"*" -warnaserror "*"(lock held)" \
    && "${calls[1]}" == "dotnet test Some.Tests/"*" --no-build "*"(lock free)" ]]
check "a named test project is the only thing that is built, with the build lock, and tested"
FAIL="test" run "$repo/scripts/test_tools.sh" Some.Tests
exited 1 && printed "FAIL  "
check "a failed test of a named test project fails the run"
run "$repo/scripts/test_tools.sh" Other.Tests
exited 4 && printed "Other.Tests" && [ ! -s "$CALLS" ]
check "a test project that doesn't exist is a usage error"
rm -r "$repo/Some.Tests"

FAIL=build run "$repo/scripts/test_tools.sh" dotnet
exited 1 && ! called "dotnet test"
check "a failed build fails the dotnet group without running old tests"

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

echo 'exit 0' >"$repo/scripts/a-tests/not_executable.sh"
run "$repo/scripts/test_tools.sh" scripts
exited 1 && printed "FAIL  scripts/a-tests/not_executable.sh"
check "a test that isn't executable fails instead of being skipped"

rm "$repo/scripts/a-tests/not_executable.sh"

export TMPDIR=$base/tmp
mkdir "$TMPDIR"
nothing_left() { [ -z "$(ls -A "$TMPDIR")" ]; }

# What dotnet and uv leave.
# shellcheck disable=SC2016 # expanded by the fake script
add_script "$repo/scripts/a-tests/builds.sh" 'mkdir -p "$TMPDIR"/{Ab12Cd,NuGetScratchme/lock}; touch "$TMPDIR/uv-12ab.lock"'
run "$repo/scripts/test_tools.sh" scripts
exited 0 && nothing_left
check "nothing stays of the temporary files that dotnet and uv leave"
rm "$repo/scripts/a-tests/builds.sh"

add_script "$repo/scripts/a-tests/leaves.sh" 'mktemp -d -t forgotten.XXXXXX'
run "$repo/scripts/test_tools.sh" scripts
exited 1 && printed "FAIL  scripts/a-tests/leaves.sh" && printed "left in its temporary folder: forgotten."
check "a test that leaves a folder behind fails, and the folder is named"
rm "$repo/scripts/a-tests/leaves.sh"

# shellcheck disable=SC2016 # expanded by the fake script
add_script "$repo/scripts/a-tests/keeps.sh" 'folder=$(mktemp -d -t kept.XXXXXX); echo "Files: $folder"; exit 1'
run "$repo/scripts/test_tools.sh" scripts
kept=$(sed -n 's/^ *Files: //p' <<<"$output")
exited 1 && [ -n "$kept" ] && [ -d "$kept" ] && ! printed "left in its temporary folder"
check "the folder that a failed test names is still there after the run"
rm "$repo/scripts/a-tests/keeps.sh"

run "$repo/scripts/test_tools.sh" scripts
exited 0 && nothing_left
check "the next run deletes the folders of an earlier one"

add_script "$repo/scripts/a-tests/fails.sh" 'exit 1'
run "$repo/scripts/test_tools.sh" scripts
exited 1 && nothing_left
check "nothing stays of a run whose failed tests kept no files"
rm "$repo/scripts/a-tests/fails.sh"
unset TMPDIR

run "$repo/scripts/test_tools.sh" unknown
exited 4
check "an unknown group is rejected"

if [ "$failed" = 0 ]; then
    rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
