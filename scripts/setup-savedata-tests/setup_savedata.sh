#!/usr/bin/env bash
# Tests setup_savedata.sh in a throwaway mod.
#
# Usage: scripts/setup-savedata-tests/setup_savedata.sh

set -euo pipefail

scripts="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
base="$(mktemp -d -t setup-savedata.XXXXXX)"
trap 'rm -rf "$base"' EXIT

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

new_mod() {
    mkdir -p "$base/$1/About"
    ln -s "$scripts" "$base/$1/scripts"
    cat >"$base/$1/About/About.xml" <<'EOF'
<ModMetaData>
  <supportedVersions>
    <li>1.6</li>
    <li>1.3</li>
  </supportedVersions>
</ModMetaData>
EOF
    cd "$base/$1"
}

field() { sed -n "s:.*<$2>\(.*\)</$2>.*:\1:p" "$1"; }

new_mod Defaults
scripts/setup_savedata.sh >/dev/null
for version in 1.3 1.6; do
    prefs=".savedatafolder/$version/Config/Prefs.xml"
    python3 -c 'import sys, xml.etree.ElementTree as E; E.parse(sys.argv[1])' "$prefs" ||
        fail "$prefs isn't valid XML"
    [[ "$(field "$prefs" screenWidth)x$(field "$prefs" screenHeight)" == 1720x1371 ]] ||
        fail "$version: without a window size, the game starts in full screen"
    [[ "$(field "$prefs" fullscreen)" == False ]] || fail "$version: not windowed"
    # The exact text gabs-launch.sh looks for.
    rg -q '<runInBackground>False</runInBackground>' "$prefs" ||
        fail "$version: gabs-launch.sh can't switch runInBackground on"
done
[[ ! -e .savedatafolder/1.5 ]] || fail "set up a version the mod doesn't support"

touch .savedatafolder/1.6/{Player.log,Config/{ModsConfig,Knowledge}.xml}
git init -q
visible="$(git status --porcelain -uall .savedatafolder | cut -c4- | sort | tr '\n' ' ')"
expected=".savedatafolder/.gitignore .savedatafolder/1.3/Config/Prefs.xml"
expected+=" .savedatafolder/1.6/Config/ModsConfig.xml .savedatafolder/1.6/Config/Prefs.xml "
[[ "$(tr ' ' '\n' <<<"$visible" | sort)" == "$(tr ' ' '\n' <<<"$expected" | sort)" ]] ||
    fail "git sees: $visible"

new_mod Existing
mkdir -p .savedatafolder/1.6/Config
echo mine >.savedatafolder/1.6/Config/Prefs.xml
echo mine >.savedatafolder/.gitignore
scripts/setup_savedata.sh --size 800x600 1.6 1.5 >/dev/null
[[ "$(<.savedatafolder/1.6/Config/Prefs.xml)" == mine ]] || fail "overwrote Prefs.xml"
[[ "$(<.savedatafolder/.gitignore)" == mine ]] || fail "overwrote .gitignore"
[[ "$(field .savedatafolder/1.5/Config/Prefs.xml screenWidth)" == 800 ]] || fail "ignored --size"
[[ ! -e .savedatafolder/1.3 ]] || fail "set up a version that wasn't named"

new_mod OneLine
for about in '<supportedVersions><li>1.5</li><li>1.6</li><li>1.7</li></supportedVersions>' \
    $'<supportedVersions>\n<li>1.5</li><li>1.6</li>\n<li> 1.7 </li></supportedVersions>'; do
    printf '<ModMetaData>%s<loadBefore><li>1.4</li></loadBefore></ModMetaData>\n' "$about" >About/About.xml
    scripts/setup_savedata.sh >/dev/null
    [[ "$(cd .savedatafolder && echo *)" == "1.5 1.6 1.7" ]] || fail "from '$about', set up: $(ls .savedatafolder)"
    rm -r .savedatafolder
done

new_mod Usage
for arguments in "--size" "--size 0x0" "--size big" "--oops" "latest"; do
    status=0
    # shellcheck disable=SC2086 # Separate arguments.
    scripts/setup_savedata.sh $arguments >/dev/null 2>&1 || status=$?
    [[ "$status" == 4 ]] || fail "'$arguments' exits with $status"
done
[[ ! -e .savedatafolder ]] || fail "a usage error left files behind"

echo "OK"
