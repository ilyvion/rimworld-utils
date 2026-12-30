#!/usr/bin/env bash
# Tests check_laboratory_release.py, and that bump_version.sh and release_preflight.sh warn about a
# Laboratory version that players may not have yet. A local web server stands in for GitHub.
#
# Usage: scripts/bump-version-tests/laboratory.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

mkdir "$base/releases"
published() { printf '{"published_at":"%s"}' "$(date -u -d "$1" +%Y-%m-%dT%H:%M:%SZ)" >"$base/releases/$2"; }
published '25 hours ago' v0.30.0
published '23 hours ago' v0.31.0
published '23 hours ago' v0.31.2
echo 'not JSON' >"$base/releases/v0.32.0"

python3 -u -m http.server --bind 127.0.0.1 --directory "$base/releases" 0 >"$base/server.log" 2>&1 &
server=$!
trap 'kill "$server"' EXIT
port=""
for _ in {1..100}; do
    port=$(rg -o 'port (\d+)' -r '$1' "$base/server.log") && break
    sleep 0.1
done
export LABORATORY_RELEASES_URL=http://127.0.0.1:$port/

# Starts a scenario with a mod whose def asks for the Laboratory version $2.$3, with more elements $4.
setup_requiring() {
    setup "$1"
    mkdir -p Common/Defs
    echo "<Defs><ilyvion.Laboratory.VersionCheckDef><majorVersion>$2</majorVersion><minorVersion>$3</minorVersion>${4:-}</ilyvion.Laboratory.VersionCheckDef></Defs>" >Common/Defs/VersionCheck.xml
    git add . && git commit -qm "test: require the Laboratory"
}
look_up() { run scripts/check_laboratory_release.py "$@"; }

setup none
look_up
exited 0 && logged "doesn't require"
check "a mod without a VersionCheckDef passes"
look_up --list
exited 4
check "an unknown argument is a usage error"

setup_requiring old 0 30
look_up
exited 0 && logged "v0.30.0"
check "a version released more than 24 hours ago passes"

cd "$base/none" || exit 1
run ../old/scripts/check_laboratory_release.py
exited 0 && logged "v0.30.0"
check "the mod whose link is used is checked, not the one in the current folder"
run "$src/check_laboratory_release.py"
exited 4 && logged "<mod>/scripts/check_laboratory_release.py"
check "called by its own path, it says to use the mod's link"

setup_requiring build 0 31 '<buildVersion>2</buildVersion>'
look_up
exited 1 && logged "v0.31.2"
check "the build version counts"

setup_requiring other_mod 0 31 '<modId>other.mod</modId>'
look_up
exited 0 && logged "doesn't require"
check "a def that checks another mod's version doesn't count"

setup_requiring unreleased 0 99
look_up
exited 1 && logged "isn't released"
check "a version that isn't released doesn't pass"

setup_requiring unreadable 0 32
look_up
exited 2 && logged "Couldn't look up"
check "an answer that can't be read counts as not looked up"
LABORATORY_RELEASES_URL=http://127.0.0.1:1/ look_up
exited 2 && logged "Couldn't look up"
check "without a connection, it isn't looked up"

setup_requiring recent 0 31
look_up
exited 1 && logged "less than 24 hours ago"
check "a version released less than 24 hours ago doesn't pass"
run scripts/release_preflight.sh 1.1.0
exited 1 && logged "PROBLEM: Players may not have the Laboratory version"
check "the rehearsal reports it as a problem"
bump_to 1.1.0
exited 1 && logged "--allow-recent-laboratory" && clean && ! tagged 1.1.0
check "it stops a release without an answer"
bump_to 1.1.0 --yes
exited 1 && ! tagged 1.1.0
check "--yes doesn't accept it"
run bash -c 'echo n | scripts/bump_version.sh 1.1.0 --skip-release-checks'
exited 1 && ! tagged 1.1.0
check "it stops a release when the answer is no"
bump_to 1.1.0-beta.1
exited 0 && tagged 1.1.0-beta.1 && ! logged "24 hours"
check "a pre-release isn't checked"
run bash -c 'echo y | scripts/bump_version.sh 1.1.0 --skip-release-checks'
exited 0 && tagged 1.1.0
check "it is released when the answer is yes"

setup_requiring allowed 0 31
bump_to 1.1.0 --allow-recent-laboratory
exited 0 && tagged 1.1.0 && ! logged "24 hours"
check "--allow-recent-laboratory releases without a question"

setup_requiring passing 0 30
bump_to 1.1.0
exited 0 && tagged 1.1.0
check "a version that players have had time to get doesn't stop a release"

finish
