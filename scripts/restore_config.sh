#!/usr/bin/env bash
# Makes the config of a mod's game instance safe to edit or copy: if a killed test launch left the mod list
# and preferences of its run in .savedatafolder/<version>/Config, puts the instance's own back. Run it before
# editing or copying ModsConfig.xml, which the next launch would otherwise replace.
#
# Usage: scripts/restore_config.sh [<version>]
#
#   <version>  The instance's RimWorld version; default RIMWORLD_VERSION from .vscode/build_config.sh, else 1.7.
#
# The mod list that it replaces is kept in Config/ModsConfig.xml.replaced.
#
# Exit codes:
#   0  the config is the instance's own, whether or not anything had to be put back
#   1  a game or launch of the instance is running, or the host couldn't be asked about it; nothing was changed
#   4  usage error, or the mod has no instance for the version

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="$(readlink -f "${BASH_SOURCE[0]}")"
source "$(dirname "$SCRIPT")/launch_lib.sh"
enter_mod "$(dirname "${BASH_SOURCE[0]}")/.."

case "${1:-}" in
    -h | --help) sed -n '2,/^$/s/^# \{0,1\}//p' "$SCRIPT"; exit 0 ;;
    -*) echo "Unknown option: $1" >&2; exit 4 ;;
esac
if [[ $# -gt 1 ]]; then
    echo "Only one version can be given" >&2
    exit 4
fi
VERSION="${1:-}"
if [[ -z "$VERSION" ]]; then
    VERSION="$(default_rimworld_version "$PROJECT_DIR")" || exit 4
fi

SAVE_DIR="$PROJECT_DIR/.savedatafolder/$VERSION"
if [[ ! -d "$SAVE_DIR/Config" ]]; then
    echo "There is no game instance for RimWorld $VERSION: $SAVE_DIR/Config doesn't exist" >&2
    exit 4
fi
if ! nothing_runs "$SAVE_DIR"; then
    echo "A game or launch with $SAVE_DIR is still running, or the host couldn't be asked about it. Nothing was changed; run this again once it has exited." >&2
    exit 1
fi
restore_killed_launch_config "$SAVE_DIR"
echo "$SAVE_DIR/Config has the instance's own config."
exit
}
