#!/usr/bin/env bash

# Switches a mod's game to a pseudo-language, which shows texts that can't be translated and layouts that
# are too tight for a longer language.
# Run it as scripts/lang_pseudo.sh, through the project's scripts symlink to rimworld-utils/scripts, while
# the game isn't running.
#
# Usage: lang_pseudo.sh on|off [version]
# - version: The RimWorld version whose save folder to change (default: RIMWORLD_VERSION in
#   .vscode/build_config.sh, or 1.7).
#
# It only sets <langFolderName> in .savedatafolder/<version>/Config/Prefs.xml, which it creates if needed.
# While that names the pseudo-language, build.sh adds the language to the installed mod
# (pseudo_language.py), never to the mod's repository. So it is there after a build in VS Code and in
# a live session under GABS. Test runs get no pseudo-language, and the game then uses English; it may also save
# that choice, so run "on" again after one.
#
# What the texts in the game mean:
# - «Šééťťíňğš», with « and »: the mod's own text, translated.
# - Accents without « and »: a text of the game or another mod, which has no pseudo-language. The game adds
#   these accents only in development mode; without it, these texts are in plain English.
# - Plain English, in development mode: written in the code, or from a def. A def's text can be translated,
#   but the language has it only if the mod has a Languages/English/DefInjected file with it.
#
# Exit codes: 0 done, 1 the save folder can't be changed, 2 usage error.
#
# Tests: scripts/lang-pseudo-tests/test_lang_pseudo.py

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

# Logical, not physical (cd -P), so the project is the folder holding the scripts symlink.
cd "$(dirname "${BASH_SOURCE[0]}")/.."
PROJECT_DIR="$PWD"
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/launch_lib.sh"

case "${1:-}" in
    on) language=Pseudo ;;
    off) language=English ;;
    *)
        echo "Usage: lang_pseudo.sh on|off [version]" >&2
        exit 2
        ;;
esac
RIMWORLD_VERSION=""
VARS="$(build_config_vars RIMWORLD_VERSION)"
eval "$VARS"
version="${2:-${RIMWORLD_VERSION:-1.7}}"
if [[ $# -gt 2 ]] || ! [[ "$version" =~ ^1\.[0-9]+$ ]]; then
    echo "Usage: lang_pseudo.sh on|off [version]" >&2
    exit 2
fi

prefs=".savedatafolder/$version/Config/Prefs.xml"
[[ -e "$prefs" ]] || scripts/setup_savedata.sh "$version"
if grep -q '<langFolderName>' "$prefs"; then
    sed -i "s#<langFolderName>[^<]*</langFolderName>#<langFolderName>$language</langFolderName>#" "$prefs"
else
    sed -i "s#</PrefsData>#  <langFolderName>$language</langFolderName>\n</PrefsData>#" "$prefs"
fi
if ! grep -q "<langFolderName>$language</langFolderName>" "$prefs"; then
    echo "Could not set <langFolderName> in $prefs" >&2
    exit 1
fi

if [[ "$language" == Pseudo ]]; then
    echo "RimWorld $version uses the pseudo-language from the next build or GABS launch on."
    echo "Switch back with: scripts/lang_pseudo.sh off $version"
    if git ls-files --error-unmatch "$prefs" >/dev/null 2>&1; then
        echo "Git tracks $prefs: switch back before committing."
    fi
else
    echo "RimWorld $version uses English."
fi
exit
}
