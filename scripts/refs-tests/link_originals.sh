#!/usr/bin/env bash
# Tests how link_originals.sh reads .deps/originals_config.sh, in throwaway mod folders.
#
# Usage: scripts/refs-tests/link_originals.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
base=$(mktemp -d -t refs-tests.XXXXXX)

# Creates a mod whose README.md already lists the originals 1 and 2, with the config given on stdin.
setup() {
    echo "## $1"
    mkdir -p "$base/$1/.deps"
    cd "$base/$1" || exit 1
    ln -s "$src" scripts
    printf '%s\n' '- 1: One' '- 2: Two' >.deps/README.md
    cat >.deps/originals_config.sh
}

run() {
    output=$("$@" 2>&1 </dev/null)
    code=$?
}

says() { [[ "$output" == *"$1"* ]]; }

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        printf '%s\n' "$output" | sed 's/^/      /'
        failed=1
    fi
}

setup links <<'SH'
ORIGINALS=(1 2)
ORIGINALS_ROOT="/work shop/"
README=other.md
SH
run scripts/link_originals.sh
[ "$code" = 0 ] && [ "$(readlink .deps/originals/1 .deps/originals/2 | paste -sd :)" = "/work shop/1:/work shop/2" ]
check "every item in the config gets a link"
[ ! -e .deps/other.md ] && ! says "Could not determine"
check "other variables in the config have no effect"

setup no-items <<<'ORIGINALS_ROOT=/workshop'
run scripts/link_originals.sh
[ "$code" = 1 ] && says "ORIGINALS is not set"
check "a config without items is an error"

setup broken <<<'return 1'
run scripts/link_originals.sh
[ "$code" = 1 ] && [ ! -e .deps/originals ]
check "a config that fails to load is an error"

setup missing <<<''
rm .deps/originals_config.sh
run scripts/link_originals.sh
[ "$code" = 1 ] && says "Config file not found"
check "a missing config is an error"

if [ "$failed" = 0 ]; then
    cd / && rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
