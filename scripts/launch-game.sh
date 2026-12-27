#!/usr/bin/env bash

# Starts a RimWorld mod project's game and waits for it to exit. launch.json's configurations run it,
# after building the mod; it doesn't build anything itself. Run it from the project folder.
#
# Usage: launch-game.sh [--shared-saves] <version> [<RimWorld arguments>]
#
#   --shared-saves  Use the saves and config of games started from Steam, not .savedatafolder/<version>
#
# The game's output goes to .savedatafolder/<version>/Player.log, and for 1.7 and later to the
# terminal too. The exit code is the game's.
#
# STEAM_COMMON, GAMES_DIR and RIMWORLD_EXECUTABLE in .vscode/build_config.sh are described in
# launch_lib.sh.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

PROJECT_DIR="$(pwd)"
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/launch_lib.sh"

VARS="$(build_config_vars STEAM_COMMON GAMES_DIR RIMWORLD_EXECUTABLE)"
eval "$VARS"

SHARED_SAVES=false
if [[ "${1:-}" == --shared-saves ]]; then
    SHARED_SAVES=true
    shift
fi
RIMWORLD_VERSION="${1:?usage: launch-game.sh [--shared-saves] <version> [<RimWorld arguments>]}"
shift

SAVE_DIR="$PROJECT_DIR/.savedatafolder/$RIMWORLD_VERSION"
LAUNCH_ENV=()
find_game "$RIMWORLD_VERSION"
find_steam
mkdir -p "$SAVE_DIR"
set_game_command "$@"

if [[ "$HAS_LOGFILE" == true ]]; then
    exec_game
fi
(exec_game) 2>&1 | tee >(strip_colors >"$SAVE_DIR/Player.log")
exit
}
