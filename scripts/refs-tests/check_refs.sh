#!/usr/bin/env bash
# Tests how check_refs.sh handles its arguments, in a throwaway mod folder.
#
# Usage: scripts/refs-tests/check_refs.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
base=$(mktemp -d -t refs-tests.XXXXXX)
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

if [ "$failed" = 0 ]; then
    rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
