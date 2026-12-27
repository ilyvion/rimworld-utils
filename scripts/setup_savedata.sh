#!/usr/bin/env bash

# Gives a mod's .savedatafolder/<version>/Config a default Prefs.xml, so the game opens in a window
# with development mode on and no music.
# Run it as scripts/setup_savedata.sh, through the project's scripts symlink to rimworld-utils/scripts.
#
# Usage: setup_savedata.sh [--size WIDTHxHEIGHT] [version...]
# - version...: Set up only these versions (default: every version in About/About.xml's
#   <supportedVersions>).
# - --size: The game window's size (default: 1720x1371).
#
# An existing Prefs.xml is left alone. If .savedatafolder has no .gitignore, it gets one that keeps
# everything but the versions' ModsConfig.xml and Prefs.xml out of git.
#
# Exit codes: 0 done, 1 no versions found, 2 usage error.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

# Logical, not physical (cd -P), so the project is the folder holding the scripts symlink.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

size=1720x1371
versions=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --size)
            size="${2:-}"
            shift
            ;;
        1.[0-9] | 1.[0-9][0-9]) versions+=("$1") ;;
        *)
            echo "Unknown argument: $1" >&2
            exit 2
            ;;
    esac
    shift || true
done
if ! [[ "$size" =~ ^([1-9][0-9]*)x([1-9][0-9]*)$ ]]; then
    echo "--size needs a size such as 1720x1371" >&2
    exit 2
fi
width="${BASH_REMATCH[1]}"
height="${BASH_REMATCH[2]}"

if [[ ! -f About/About.xml ]]; then
    echo "No About/About.xml in $PWD: run this through a mod's scripts symlink." >&2
    exit 1
fi
if [[ ${#versions[@]} -eq 0 ]]; then
    mapfile -t versions < <(
        sed -n '/<supportedVersions>/,/<\/supportedVersions>/s:.*<li>\s*\([0-9.]*\)\s*</li>.*:\1:p' About/About.xml |
            sort -V
    )
fi
if [[ ${#versions[@]} -eq 0 ]]; then
    echo "No versions found in About/About.xml <supportedVersions>." >&2
    exit 1
fi

mkdir -p .savedatafolder
if [[ ! -e .savedatafolder/.gitignore ]]; then
    # Git doesn't look inside an ignored folder, so the folders have to be re-included as well.
    printf '%s\n' '*' '!*/' '!/.gitignore' '!/*/Config/ModsConfig.xml' '!/*/Config/Prefs.xml' \
        >.savedatafolder/.gitignore
    echo "Created .savedatafolder/.gitignore"
fi

for version in "${versions[@]}"; do
    prefs=".savedatafolder/$version/Config/Prefs.xml"
    if [[ -e "$prefs" ]]; then
        echo "Kept $prefs"
        continue
    fi
    mkdir -p "$(dirname "$prefs")"
    # Only fields that every version from 1.3 on has; the game fills in the rest with its defaults.
    # A size of 0x0, the default, makes the game start in full screen whatever <fullscreen> says.
    # <runInBackground> has to be there for gabs-launch.sh to switch it on for test runs.
    cat >"$prefs" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<PrefsData>
  <volumeMusic>0</volumeMusic>
  <screenWidth>$width</screenWidth>
  <screenHeight>$height</screenHeight>
  <fullscreen>False</fullscreen>
  <uiScale>1</uiScale>
  <runInBackground>False</runInBackground>
  <devMode>True</devMode>
  <langFolderName>English</langFolderName>
</PrefsData>
EOF
    echo "Created $prefs"
done
exit
}
