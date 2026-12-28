#!/usr/bin/env bash
# Waits until no game started by gabs-launch.sh, run_tests.sh or smoke.sh is running, for any mod. Run it
# before games_start when a launch was refused because another mod's game is running. run_tests.sh and
# smoke.sh wait by themselves. It doesn't reserve the turn, so another game can still start first.
#
# Usage: scripts/wait_for_game.sh [--wait SECONDS]
#
#   --wait   Give up after SECONDS (default 240).
#
# Exit codes:
#   0  no game is running
#   4  usage error
#   7  a game was still running after --wait; it is named

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
PROJECT_DIR="$(cd "$(dirname "$SCRIPT")/.." && pwd)"
# shellcheck source=launch_lib.sh
source "$(dirname "$(readlink -f "$SCRIPT")")/launch_lib.sh"

WAIT="$GAME_LOCK_WAIT"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --wait) WAIT="${2:-}"; shift $(($# > 1 ? 2 : 1)) ;;
        -h | --help) sed -n '2,/^$/s/^# \{0,1\}//p' "$SCRIPT"; exit 0 ;;
        *) echo "Unknown argument: $1" >&2; exit 4 ;;
    esac
done
if ! [[ "$WAIT" =~ ^(0|[1-9][0-9]*)$ ]]; then
    echo "--wait needs a number of seconds" >&2
    exit 4
fi

VARS="$(build_config_vars STEAM_COMMON)"
eval "$VARS"
take_game_lock "$WAIT" "no game, only checking" || exit
echo "No other game is running."
exit
}
