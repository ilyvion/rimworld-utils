#!/usr/bin/env bash
# Tests how release_mod.yml makes the Steam change note and which ones it stops the release for, and
# that scripts/steam_markup.sh converts the same way. The steps run with only the rimworld-utils files
# that the workflow checks out. Needs PyYAML, and the steamdown checkout that steam_markup.sh describes.
#
# Usage: scripts/release-workflow-tests/change_note.sh
set -uo pipefail

root=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../.." && pwd)
base=$(mktemp -d -t release-workflow-tests.XXXXXX)

python3 - "$root" "$base" <<'PY' || exit 1
import shutil
import sys
from pathlib import Path

import yaml

root, base = map(Path, sys.argv[1:])
workflow = (root / ".github/workflows/release_mod.yml").read_text(encoding="utf-8")
steps = {step["name"]: step for step in yaml.safe_load(workflow)["jobs"]["release"]["steps"]}
for file, name in {
    "prepare": "Prepare Changelog for Steam",
    "strip": "Strip List Item Indentation from Steam Markup",
    "check": "Check Steam Change Note",
}.items():
    (base / f"{file}.sh").write_text(steps[name]["run"], encoding="utf-8")
for file in steps["Checkout rimworld-utils Repository"]["with"]["sparse-checkout"].split():
    target = base / "rimworld-utils" / file
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(root / file, target)
names = list(steps)
if names.index("Check Steam Change Note") > names.index("Create Release"):
    sys.exit("The change note is checked after the GitHub release is created")
PY
cd "$base" || exit 1

# Runs the step $1 with the variable $2 set to $3, as GitHub Actions does for `shell: bash`.
run_step() {
    : >output
    env "$2=$3" GITHUB_OUTPUT="$base/output" bash --noprofile --norc -eo pipefail "$1.sh" >log 2>&1
}
# Prints the value of the only output in the output file.
output_value() { sed '1d;$d' output; }

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        sed 's/^/      /' log output
        failed=1
    fi
}

# shellcheck disable=SC2016
markdown='- Uses `__result` in ``a`b``.
    - Nested.'
# shellcheck disable=SC2016
prepared='- Uses [b]\_\_result[/b] in [b]a\`b[/b].
    - Nested.'
run_step prepare CHANGELOG_CONTENT "$markdown" && [ "$(output_value)" = "$prepared" ]
check "inline code becomes bold, with its punctuation escaped"

run_step strip STEAM_MARKUP $'[list]\n    [*]One\n\n\t[*]Two\n    text\n[/list]' &&
    [ "$(output_value)" = $'[list]\n[*]One\n\n[*]Two\n    text\n[/list]' ]
check "list items lose their indentation, and other lines keep theirs"

"$root/scripts/steam_markup.sh" <<<"$markdown" >output 2>log &&
    rg -q -F '[*]Uses [b]__result[/b] in [b]a`b[/b].' output && rg -q '^\[\*\]Nested\.' output
check "steam_markup.sh converts inline code and list items the same way"

# The size includes the line break after the markup. é is two bytes.
fits="$(printf 'é%.0s' {1..3999})a"
run_step check STEAM_MARKUP "$fits" && rg -q -F '8000 bytes' log
check "a change note of 8000 bytes is accepted"

! run_step check STEAM_MARKUP "${fits}a" && rg -q -F "1 bytes over Steam's change note limit" log &&
    rg -q '^::error ' log
check "a change note over 8000 bytes stops the release"

! run_step check STEAM_MARKUP 'A "quoted" word.' && rg -q -F 'double quote' log && rg -q '^::error ' log
check "a double quote stops the release"

cd / && rm -rf "$base"
exit "$failed"
