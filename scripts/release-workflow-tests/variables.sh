#!/usr/bin/env bash
# Tests which changelog section release_mod.yml's "Generate Variables" step chooses for a tag, and
# which tags it treats as pre-releases. Needs PyYAML.
#
# Usage: scripts/release-workflow-tests/variables.sh
set -uo pipefail

root=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../.." && pwd)
base=$(mktemp -d -t release-workflow-tests.XXXXXX)

python3 - "$root/.github/workflows/release_mod.yml" >"$base/step.sh" <<'PY' || exit 1
import sys

import yaml

with open(sys.argv[1], encoding="utf-8") as file:
    steps = yaml.safe_load(file)["jobs"]["release"]["steps"]
[step] = [step for step in steps if step.get("name") == "Generate Variables"]
print(step["run"].replace("${{ inputs.mod_name }}", "Mod"))
PY

failed=0
# Checks that the step's output for the tag $1 has each of the lines after it.
check_tag() {
    local tag=$1 line ok=true
    shift
    : >"$base/output"
    GITHUB_REF=refs/tags/$tag GITHUB_OUTPUT=$base/output \
        bash --noprofile --norc -eo pipefail "$base/step.sh" || ok=false
    for line in "$@"; do
        rg -q -x -F -- "$line" "$base/output" || ok=false
    done
    if [ "$ok" = true ]; then
        echo "ok    $tag: $*"
    else
        echo "FAIL  $tag: $*"
        sed 's/^/      /' "$base/output"
        failed=1
    fi
}

check_tag v1.1.0 version=v1.1.0 prerelease=false changelog_version=1.1.0
check_tag v1.1.0-beta.1 version=v1.1.0-beta.1 prerelease=true changelog_version=1.1.0-beta.1

rm -rf "$base"
exit "$failed"
