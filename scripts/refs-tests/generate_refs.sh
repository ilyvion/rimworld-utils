#!/usr/bin/env bash
# Tests that generate_refs.sh replaces .deps/refs only with a complete new set, in throwaway mod
# folders with a fake refasmer command.
#
# Usage: scripts/refs-tests/generate_refs.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder refs-tests.generate_refs) || exit 1
mkdir "$base/bin"
# Like refasmer, it writes originals/<path> to <-O folder>/<path>. FAKE makes it fail after writing
# some of its output, or succeed without writing any.
cat >"$base/bin/refasmer" <<'SH'
#!/usr/bin/env bash
while [ $# -gt 0 ]; do
    [ "$1" = -O ] && out=$2
    shift
done
[ "${FAKE:-}" = nothing ] && exit 0
cd originals && find -L . -name '*.dll' -exec cp --parents -t "$(mkdir -p "../$out" && cd "../$out" && pwd)" {} +
[ "${FAKE:-}" != fails ]
SH
chmod +x "$base/bin/refasmer"
export PATH="$base/bin:$PATH"

# Creates a mod with one linked original and an older set of refs.
setup() {
    echo "## $1"
    mkdir -p "$base/$1/.deps/originals" "$base/$1/.deps/refs/1/1.6" "$base/$1/workshop/1/1.7"
    cd "$base/$1" || exit 1
    ln -s "$src" scripts
    ln -s "$base/$1/workshop/1" .deps/originals/1
    echo new >workshop/1/1.7/New.dll
    echo old >.deps/refs/1/1.6/Old.dll
}

run() {
    output=$("$@" 2>&1 </dev/null)
    code=$?
}
deps_files() { (cd .deps && find . -type f | sort | xargs); }
# The last run failed, and left the old refs and no other files.
kept() { [ "$code" != 0 ] && [ "$(deps_files)" = ./refs/1/1.6/Old.dll ] && [ "$(echo .deps/*)" = ".deps/originals .deps/refs" ]; }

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

setup success
run scripts/generate_refs.sh
[ "$code" = 0 ] && [ "$(deps_files)" = ./refs/1/1.7/New.dll ] && [ "$(echo .deps/*)" = ".deps/originals .deps/refs" ]
check "new refs replace the old ones"

setup first-run
rm -r .deps/refs
run scripts/generate_refs.sh
[ "$code" = 0 ] && [ "$(deps_files)" = ./refs/1/1.7/New.dll ]
check "refs are created when there are none"

setup refasmer-fails
FAKE=fails run scripts/generate_refs.sh
kept
check "the old refs are kept when refasmer fails"

setup no-output
FAKE=nothing run scripts/generate_refs.sh
kept
check "the old refs are kept when refasmer writes nothing"

setup broken-link
ln -s "$base/broken-link/workshop/2" .deps/originals/2
run scripts/generate_refs.sh
kept && [[ "$output" == *originals/2* ]]
check "the old refs are kept when an original's link is broken, and the link is named"

if [ "$failed" = 0 ]; then
    cd / && rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
