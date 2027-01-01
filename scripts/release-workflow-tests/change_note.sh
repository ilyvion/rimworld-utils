#!/usr/bin/env bash
# Tests how release_mod.yml makes the Steam change note, which change notes and descriptions it stops the
# release for, and that scripts/steam_markup.sh converts the same way. The steps run with only the rimworld-utils files
# that the workflow checks out. Needs PyYAML, and the steamdown checkout that steam_markup.sh describes.
#
# Usage: scripts/release-workflow-tests/change_note.sh
set -uo pipefail

root=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../.." && pwd)
base=$(mktemp -d -t release-workflow-tests.XXXXXX)
trap 'rm -rf "$base"' EXIT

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
    "finish": "Finish Steam Markup",
    "check": "Check Steam Change Note",
    "description": "Check Steam Description Size",
}.items():
    (base / f"{file}.sh").write_text(steps[name]["run"], encoding="utf-8")
for file in steps["Checkout rimworld-utils Repository"]["with"]["sparse-checkout"].split():
    target = base / "rimworld-utils" / file
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(root / file, target)
names = list(steps)
for name in ("Check Steam Change Note", "Check Steam Description Size"):
    if names.index(name) > names.index("Create Release"):
        sys.exit(f"'{name}' runs after the GitHub release is created")
if steps["Finish Steam Markup"]["env"].get("VERSION") != "${{ steps.variables.outputs.version }}":
    sys.exit("'Finish Steam Markup' doesn't get the release's version")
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

VERSION=v1.2.0 run_step finish STEAM_MARKUP $'[list]\n    [*]One\n\n\t[*]Two\n    text\n[/list]' &&
    [ "$(output_value)" = $'[h2]v1.2.0[/h2]\n\n[list]\n[*]One\n\n[*]Two\n    text\n[/list]' ]
check "the version is the header, list items lose their indentation, and other lines keep theirs"

"$root/scripts/steam_markup.sh" <<<"$markdown" >output 2>log &&
    rg -q -F '[*]Uses [b]__result[/b] in [b]a`b[/b].' output && rg -q '^\[\*\]Nested\.' output
check "steam_markup.sh converts inline code and list items the same way"

! rg -q -F '[h2]' output && "$root/scripts/steam_markup.sh" v1.2.0 <<<"$markdown" >output 2>log &&
    [ "$(head -n 3 output)" = $'[h2]v1.2.0[/h2]\n\n[list]' ]
check "steam_markup.sh puts the version above the notes only if it is given one"

# A stand-in for steamdown that reports an error, but exits as if it had succeeded.
(
    mkdir -p steamdown/dist && cd steamdown && git init -q &&
        echo 'console.log("::error::Broken markup")' >dist/index.js && git add . &&
        git -c user.name=test -c user.email=test@example.invalid -c commit.gpgsign=false commit -qm "test: init" &&
        git update-ref refs/remotes/origin/main HEAD
) || exit 1
! STEAMDOWN_DIR="$base/steamdown" "$root/scripts/steam_markup.sh" <<<"$markdown" >output 2>log &&
    rg -q -F 'Broken markup' log && [ ! -s output ]
check "steam_markup.sh fails with the errors that steamdown reports"

# é is two bytes.
fits="$(printf 'é%.0s' {1..3999})a"
run_step check STEAM_MARKUP "$fits" && rg -q -F '7999 bytes (limit 7999)' log
check "a change note of 7999 bytes is accepted"

! run_step check STEAM_MARKUP "${fits}a" && rg -q -F "1 bytes over Steam's change note limit" log &&
    rg -q '^::error ' log
check "a change note of 8000 bytes stops the release"

! run_step check STEAM_MARKUP 'A "quoted" word.' && rg -q -F 'double quote' log && rg -q '^::error ' log
check "a double quote stops the release"

# The step reads the mod's SteamDescription.txt, not a variable.
printf '%s\r\n' "$fits" >SteamDescription.txt
run_step description UNUSED '' && rg -q -F '7999 bytes (limit 7999)' log
check "a description of 7999 bytes is accepted"

printf '%s\n' "${fits}a" >SteamDescription.txt
! run_step description UNUSED '' && rg -q -F "1 bytes over Steam's description limit" log && rg -q '^::error ' log
check "a description of 8000 bytes stops the release"

exit "$failed"
