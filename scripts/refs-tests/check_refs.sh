#!/usr/bin/env bash
# Tests how check_refs.sh handles its arguments and a mod without refs, in a throwaway mod folder, and how
# check_all_refs.sh handles an unknown option and finds the mods.
#
# Usage: scripts/refs-tests/check_refs.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder refs-tests.check_refs) || exit 1
mkdir "$base/.deps"
ln -s "$src" "$base/scripts"
git init -q "$base"

failed=0
# Runs check_refs.sh with the arguments after $2, and checks its exit code $1 and the start of its output $2.
check() {
    local output code
    output=$("$base/scripts/check_refs.sh" "${@:3}" 2>&1 </dev/null)
    code=$?
    if [[ "$code" = "$1" && "$output" == "$2"* ]]; then
        echo "ok    arguments: ${*:3}"
    else
        echo "FAIL  arguments: ${*:3} (exit code $code)"
        printf '%s\n' "$output" | sed 's/^/      /'
        failed=1
    fi
}

check 4 "Usage: " --unknown
check 0 "No tracked refs in " --list
rmdir "$base/.deps"
for arguments in "" --list --update; do
    # shellcheck disable=SC2086 # no argument at all for the empty one
    check 0 "No tracked refs in $base/.deps/refs." $arguments
done

output=$("$src/check_all_refs.sh" --unknown 2>&1)
code=$?
if [[ "$code" = 4 && "$output" == "Usage: "* ]]; then
    echo "ok    check_all_refs.sh refuses an unknown option"
else
    echo "FAIL  check_all_refs.sh --unknown (exit code $code): $output"
    failed=1
fi

# check_all_refs.sh finds the mods from its own path, so it runs as a copy with a mod next to it.
mkdir -p "$base/projects/rimworld-utils" "$base/projects/Mod/.deps"
cp -R "$src" "$base/projects/rimworld-utils/scripts"
ln -s ../rimworld-utils/scripts "$base/projects/Mod/scripts"
touch "$base/projects/Mod/.deps/originals_config.sh"
for caller in rimworld-utils Mod; do
    output=$("$base/projects/$caller/scripts/check_all_refs.sh" --list 2>&1 </dev/null)
    code=$?
    if [[ "$code" = 0 && "$output" == *"=== Summary ==="$'\n'"Mod: up to date" ]]; then
        echo "ok    check_all_refs.sh finds the mods next to rimworld-utils when called through $caller"
    else
        echo "FAIL  check_all_refs.sh --list through $caller (exit code $code): $output"
        failed=1
    fi
done

if [ "$failed" = 0 ]; then
    rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
