#!/usr/bin/env bash
# Tests which refs release_mod.yml's "Check Tag Matches Mod Version" step accepts for a mod's
# <modVersion>. Needs PyYAML.
#
# Usage: scripts/release-workflow-tests/mod_version.sh
set -uo pipefail

root=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../.." && pwd)
base=$(mktemp -d -t release-workflow-tests.XXXXXX)
trap 'rm -rf "$base"' EXIT

python3 - "$root/.github/workflows/release_mod.yml" >"$base/step.sh" <<'PY' || exit 1
import sys

import yaml

with open(sys.argv[1], encoding="utf-8") as file:
    steps = yaml.safe_load(file)["jobs"]["release"]["steps"]
[step] = [step for step in steps if step.get("name") == "Check Tag Matches Mod Version"]
print(step["run"])
PY

failed=0
mkdir "$base/About"
# Checks that the step exits with $1 and prints $2 for the ref $3 and an About.xml containing $4.
check_ref() {
    local expected=$1 message=$2 ref=$3 element=$4 status=0
    printf '%s\n' '<?xml version="1.0" encoding="utf-8"?>' \
        "<ModMetaData><name>Mod</name>$element</ModMetaData>" >"$base/About/About.xml"
    (cd "$base" && GITHUB_REF=$ref bash --noprofile --norc -eo pipefail step.sh) >"$base/log" 2>&1 || status=$?
    # Without a message, the step must print nothing.
    if [ "$status" = "$expected" ] &&
        if [ -n "$message" ]; then rg -q -F -- "$message" "$base/log"; else [ ! -s "$base/log" ]; fi; then
        echo "ok    $ref with '$element' exits with $expected"
    else
        echo "FAIL  $ref with '$element' exits with $status, not $expected with '$message'"
        sed 's/^/      /' "$base/log"
        failed=1
    fi
}

check_ref 0 "" refs/tags/v1.1.0 '<modVersion>1.1.0</modVersion>'
check_ref 0 "" refs/tags/v1.1.0 '<modVersion IgnoreIfNoMatchingField="True">1.1.0</modVersion>'
check_ref 0 "" refs/tags/v1.1.0-beta.1 '<modVersion>1.1.0-beta.1</modVersion>'
check_ref 0 "No Mod Version" refs/tags/v1.1.0 ''
check_ref 1 "Version Mismatch" refs/tags/v1.1.0 '<modVersion>1.0.0</modVersion>'
check_ref 1 "Version Mismatch" refs/tags/v1.1.0-beta.1 '<modVersion>1.1.0</modVersion>'
check_ref 1 "Not a Version Tag" refs/tags/1.1.0 '<modVersion>1.1.0</modVersion>'
check_ref 1 "Not a Version Tag" refs/heads/main '<modVersion>1.1.0</modVersion>'

exit "$failed"
