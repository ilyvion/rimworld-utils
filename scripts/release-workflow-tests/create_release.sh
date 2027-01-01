#!/usr/bin/env bash
# Tests that release_mod.yml's "Create Release" step can run again for a tag that already has a
# release. It runs the step's own script with a fake gh that keeps the release in a folder.
# Needs PyYAML.
#
# Usage: scripts/release-workflow-tests/create_release.sh
set -uo pipefail

root=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../.." && pwd)
base=$(mktemp -d -t release-workflow-tests.XXXXXX)
trap 'rm -rf "$base"' EXIT

python3 - "$root/.github/workflows/release_mod.yml" >"$base/step.sh" <<'PY' || exit 1
import sys

import yaml

with open(sys.argv[1], encoding="utf-8") as file:
    steps = yaml.safe_load(file)["jobs"]["release"]["steps"]
[step] = [step for step in steps if step.get("name") == "Create Release"]
print(step["run"].replace("${{ github.repository }}", "test/mod"))
PY

mkdir "$base/bin"
cat >"$base/bin/gh" <<'SH'
#!/usr/bin/env bash
# The release is the folder $RELEASE: its assets, and the files .notes and .draft.
set -euo pipefail
command="$1 $2" tag=$3
shift 3
[ "$tag" = v1.1.0 ] || { echo "unexpected tag: $tag" >&2; exit 1; }
assets=() clobber=false notes="" draft=""
while [ $# -gt 0 ]; do
    case "$1" in
        --repo) [ "$2" = test/mod ] || exit 1; shift ;;
        --notes) notes=$2; shift ;;
        --title) shift ;;
        --clobber) clobber=true ;;
        --draft=*) draft=${1#*=} ;;
        --verify-tag | --prerelease=*) ;;
        -*) echo "unexpected option: $1" >&2; exit 1 ;;
        *) assets+=("$1") ;;
    esac
    shift
done
if [ "$command" = "release create" ]; then
    [ ! -d "$RELEASE" ] || { echo "a release with the same tag name already exists: $tag" >&2; exit 1; }
    mkdir "$RELEASE"
    echo "$notes" >"$RELEASE/.notes"
elif [ ! -d "$RELEASE" ]; then
    echo "release not found" >&2
    exit 1
fi
case "$command" in
    "release view") ;;
    "release create" | "release upload")
        for asset in "${assets[@]}"; do
            if [ -e "$RELEASE/${asset##*/}" ] && [ "$clobber" = false ]; then
                echo "asset under the same name already exists" >&2
                exit 1
            fi
            cp "$asset" "$RELEASE/"
        done ;;
    "release edit") [ "$draft" != false ] || rm -f "$RELEASE/.draft" ;;
    *) echo "unexpected command: $command" >&2; exit 1 ;;
esac
SH
chmod +x "$base/bin/gh"

# Starts a scenario without a release.
setup() {
    echo "## $1"
    mkdir "$base/$1"
    cd "$base/$1" || exit 1
    export RELEASE=$PWD/release
}
# Runs the step with a zip that has the content $1, as GitHub Actions does for `shell: bash`.
create_release() {
    echo "$1" >Mod.zip
    # The step leaves the temporary folder it makes to GitHub to delete.
    PATH="$base/bin:$PATH" TMPDIR="$base" TAG_NAME=v1.1.0 RELEASE_NOTES=notes ASSET_PATH=./Mod.zip \
        ASSET_NAME=Mod-v1.1.0.zip PRERELEASE=false \
        bash --noprofile --norc -eo pipefail "$base/step.sh" >"$base/log" 2>&1
}
asset_is() { [ "$(cat "$RELEASE/Mod-v1.1.0.zip" 2>/dev/null)" = "$1" ]; }
notes_are() { [ "$(cat "$RELEASE/.notes")" = "$1" ]; }

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        sed 's/^/      /' "$base/log"
        failed=1
    fi
}

setup new
create_release first && asset_is first && notes_are notes
check "the first run creates the release with the zip and the notes"

setup again
create_release first
echo edited >"$RELEASE/.notes"
create_release second && asset_is second
check "running again replaces the zip of the existing release"
notes_are edited
check "running again keeps the existing release's notes"

setup draft
mkdir "$RELEASE"
touch "$RELEASE/.draft"
create_release first && asset_is first && [ ! -e "$RELEASE/.draft" ]
check "a draft left by an interrupted run is completed and published"

exit "$failed"
