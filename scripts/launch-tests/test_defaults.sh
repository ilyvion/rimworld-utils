#!/usr/bin/env bash
# Tests which RimWorld version and test framework run_tests.sh and wait_for_test_runner.sh find for a mod, and
# what they do with an option that lacks its value, in throwaway folders. No game is started.
#
# Usage: scripts/launch-tests/test_defaults.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder launch-tests.test_defaults) || exit 1
unset RIMWORLD_VERSION

# The commands that the scripts need, and a stand-in that finds no running game.
mkdir "$base/bin"
for command in basename bash cat dirname readlink rg sed; do
    ln -s "$(command -v "$command")" "$base/bin/$command"
done
printf '#!/usr/bin/env bash\nexit 1\n' >"$base/bin/flatpak-spawn"
chmod +x "$base/bin/flatpak-spawn"

# Creates a mod with the config given on stdin, and a test project that references $2, if given.
setup() {
    echo "## $1"
    mkdir -p "$base/$1/.vscode" "$base/$1/Source/Mod.Tests"
    cd "$base/$1" || exit 1
    ln -s "$src" scripts
    cat >.vscode/build_config.sh
    [ -z "${2:-}" ] || echo "<ProjectReference Include=\"$2\" />" >Source/Mod.Tests/Mod.Tests.csproj
}

run() {
    output=$(PATH="$base/bin" "$@" 2>&1 </dev/null)
    code=$?
}

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1 (exit code $code)"
        printf '%s\n' "$output" | sed 's/^/      /'
        failed=1
    fi
}

# Both scripts say which version they use.
uses_version() {
    run scripts/run_tests.sh --stop
    [[ "$code" = 0 && "$output" == "No game for RimWorld $1 is running"* ]] || return 1
    run scripts/wait_for_test_runner.sh --timeout 0
    [[ "$code" = 124 && "$output" == "Waiting for the DevTools test run on RimWorld $1 "* ]]
}

setup version DevTools.csproj <<<'RIMWORLD_VERSION=1.6'
uses_version 1.6
check "the default version is the config's"
RIMWORLD_VERSION=1.5 uses_version 1.6
check "the config's version is used whatever the environment has"

setup no-version DevTools.csproj <<<'MOD_NAME=Mod'
uses_version 1.7
check "the default version is 1.7 when the config has none"
rm .vscode/build_config.sh
uses_version 1.7
check "the default version is 1.7 without a config"

setup broken-config DevTools.csproj <<<'return 1'
run scripts/run_tests.sh --stop
[ "$code" = 4 ] && [[ "$output" == *build_config.sh* ]] && run scripts/wait_for_test_runner.sh --timeout 0 \
    && [ "$code" = 4 ] && [[ "$output" == *build_config.sh* ]]
check "a config that fails to load is named, and isn't reported as failed tests"

setup no-value DevTools.csproj <<<'MOD_NAME=Mod'
for option in --filter --since --plan --timeout --hang-timeout --wait --seed; do
    run scripts/run_tests.sh "$option"
    [ "$code" = 4 ] && [[ "$output" == "$option needs a value" ]] && run scripts/run_tests.sh "$option" "" \
        && [ "$code" = 4 ] && [[ "$output" == "$option needs a value" ]]
    check "run_tests.sh $option without a value isn't reported as failed tests"
done
for option in "--since HEAD" --dry-run; do
    # shellcheck disable=SC2086 # an option and its value
    run scripts/run_tests.sh $option
    [ "$code" = 4 ] && [[ "$output" == "--since and --dry-run need --changed" ]]
    check "run_tests.sh $option without --changed runs nothing"
done
run scripts/run_tests.sh --changed --plan One
[ "$code" = 4 ] && [[ "$output" == *"can't be combined with --plan"* ]]
check "run_tests.sh --changed with only a plan runs nothing"
for option in --timeout --hang-timeout; do
    run scripts/wait_for_test_runner.sh "$option"
    [ "$code" = 4 ] && [[ "$output" == "$option needs a value" ]]
    check "wait_for_test_runner.sh $option without a value isn't reported as failed tests"
done

setup rimtest '..\RimTestRedux.csproj' <<<''
run scripts/run_tests.sh --filter x
[ "$code" = 4 ] && [[ "$output" == *"need a DevTools test project"* ]]
check "run_tests.sh finds a RimTest project"
run scripts/run_tests.sh --changed
[ "$code" = 4 ] && [[ "$output" == *"need a DevTools test project"* ]]
check "run_tests.sh --changed isn't for a RimTest project"
run scripts/wait_for_test_runner.sh --timeout 0
[ "$code" = 124 ] && [[ "$output" == "Waiting for the RimTest test run"* ]]
check "wait_for_test_runner.sh finds a RimTest project"

setup no-framework Other.csproj <<<''
for script in run_tests.sh wait_for_test_runner.sh; do
    run "scripts/$script"
    [ "$code" = 4 ] && [[ "$output" == "No test project"* ]]
    check "$script stops without a test project it knows"
done

setup no-ripgrep DevTools.csproj <<<'MOD_NAME=Mod'
rm "$base/bin/rg"
# Every script that uses ripgrep and isn't only sourced.
mapfile -t scripts < <(cd "$src" && rg -l '^[^#]*\brg -' ./*.sh | rg -v 'lib\.sh$')
[ "${#scripts[@]}" -gt 10 ]
check "the scripts that use ripgrep are found"
for script in "${scripts[@]}"; do
    # They stop before they look at their arguments or the mod.
    run "scripts/$script"
    expected=4
    # Its description names 1 for anything that it doesn't find.
    [ "$script" != ./steam_markup.sh ] || expected=1
    [ "$code" = "$expected" ] && [[ "$output" == *"ripgrep (rg) is not installed"* ]]
    check "$script says that ripgrep is missing"
done

if [ "$failed" = 0 ]; then
    cd / && rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
