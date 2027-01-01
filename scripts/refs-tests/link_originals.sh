#!/usr/bin/env bash
# Tests how link_originals.sh reads .deps/originals_config.sh, its questions and its options, in
# throwaway mod folders with a fake refasmer command.
#
# Usage: scripts/refs-tests/link_originals.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder refs-tests.link_originals) || exit 1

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

# A refasmer that makes one ref, for generate_refs.sh.
mkdir -p "$base/bin"
cat >"$base/bin/refasmer" <<'SH'
#!/usr/bin/env bash
while [ "$1" != -O ]; do shift; done
mkdir -p "$2" && touch "$2/Made.dll"
SH
chmod +x "$base/bin/refasmer"
export PATH="$base/bin:$PATH"

# Creates a mod for which every question comes up: item 3 is new, and item 1 is no longer in the config.
# The arguments are lines of item 3's About.xml; without any, the item has none.
setup_changed() {
    local name=$1
    shift
    setup "$name" <<SH
ORIGINALS=(2 3)
ORIGINALS_ROOT="$base/$name/workshop"
SH
    mkdir -p workshop/2 workshop/3 .deps/originals
    ln -s "$base/$name/workshop/1" .deps/originals/1
    ln -s "$base/$name/workshop/2" .deps/originals/2
    if [ $# != 0 ]; then
        mkdir workshop/3/About
        printf '%s\n' "$@" >workshop/3/About/About.xml
    fi
}

links() { (cd .deps/originals && echo *); }
readme() { paste -sd '|' .deps/README.md; }

setup_changed yes '<name>Three &amp; &lt;Four&gt;</name>'
run scripts/link_originals.sh --yes
[ "$code" = 0 ] && [ "$(links)" = "2 3" ]
check "--yes deletes the links that aren't in the config"
[ "$(readme)" = "- 2: Two|- 3: Three & <Four>" ]
check "--yes adds and removes lines in README.md"
[ -e .deps/refs/Made.dll ]
check "--yes makes the refs"
run scripts/link_originals.sh --yes
[ "$code" = 0 ] && says "already in sync"
check "a second run has nothing to do"

setup_changed yes-no-name
run scripts/link_originals.sh --yes
[ "$code" = 1 ] && says "name for 3" && [ "$(readme)" = "- 2: Two" ]
check "--yes leaves out a mod whose name it can't read, and fails"
[ "$(links)" = "2 3" ] && [ -e .deps/refs/Made.dll ]
check "--yes still does the rest then"

setup_changed dry-run '<name>Three</name>'
run scripts/link_originals.sh --dry-run
[ "$code" = 0 ] && [ "$(links)" = "1 2" ] && [ "$(readme)" = "- 1: One|- 2: Two" ] && [ ! -e .deps/refs ]
check "--dry-run changes nothing"
says "Adding symlink for 3" && says "Deleting originals/1" && says "Adding '3: Three'" &&
    says "Removing 1 from README.md" && says "Running scripts/generate_refs.sh"
check "--dry-run names every change"
run scripts/link_originals.sh --yes --dry-run
[ "$code" = 0 ] && [ "$(links)" = "1 2" ]
check "--dry-run wins over --yes"

setup dry-run-new <<'SH'
ORIGINALS=(1 2)
ORIGINALS_ROOT=/workshop
SH
run scripts/link_originals.sh --dry-run
[ "$code" = 0 ] && says "Adding symlink for 1" && [ ! -e .deps/originals ]
check "--dry-run doesn't create the folder for the links"

setup_changed unanswered
run scripts/link_originals.sh
[ "$code" = 0 ] && [ "$(links)" = "1 2 3" ] && [ "$(readme)" = "- 1: One|- 2: Two" ] && [ ! -e .deps/refs ]
check "without answers, only links are added"
says "originals/1" && says "README.md lists '1'" && says "--yes"
check "the questions without an answer are named"
run scripts/link_originals.sh
[ "$code" = 0 ] && ! says "already in sync"
check "what was left undone doesn't count as in sync"

setup_changed answered
output=$(printf '%s\n' y Three y y y | scripts/link_originals.sh 2>&1)
code=$?
[ "$code" = 0 ] && [ "$(links)" = "2 3" ] && [ "$(readme)" = "- 2: Two|- 3: Three" ] && [ -e .deps/refs/Made.dll ]
check "answers on standard input are followed"

setup_changed declined '<name>Three</name>'
output=$(printf '%s\n' n n n n | scripts/link_originals.sh 2>&1)
code=$?
[ "$code" = 0 ] && [ "$(links)" = "1 2 3" ] && [ "$(readme)" = "- 1: One|- 2: Two" ] && [ ! -e .deps/refs ]
check "a declined question changes nothing"

setup_changed only-line '<name>Three</name>'
echo '- 1: One' >.deps/README.md
output=$(printf '%s\n' n '' n y n | scripts/link_originals.sh 2>&1)
code=$?
[ "$code" = 0 ] && [ -z "$(readme)" ] && [ ! -e .deps/README.md.tmp ]
check "the only line of README.md can be removed"

setup_changed no-newline '<name>Three</name>'
printf '%s\n%s' '- 2: Two' '- 1: One' >.deps/README.md
output=$(printf '%s\n' n y y n | scripts/link_originals.sh 2>&1)
code=$?
[ "$code" = 0 ] && [ "$(readme)" = "- 2: Two|- 3: Three" ]
check "a README.md without a final newline gets a separate line"

setup options <<<''
run scripts/link_originals.sh --bogus
[ "$code" = 4 ] && says "Unknown option: --bogus"
check "an unknown option is an error"
run scripts/link_originals.sh --help
[ "$code" = 0 ] && says "--dry-run"
check "--help describes the options"

if [ "$failed" = 0 ]; then
    cd / && rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
