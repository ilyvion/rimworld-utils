#!/usr/bin/env bash

# Launches a RimWorld mod project's game (1.7 and later, which run on CoreCLR) so a debugger can
# attach before any game or mod code runs. The project is the one whose scripts symlink it is called
# through, whatever the current folder. tasks.json's "start 1.7 for debugging" task runs it, as the
# preLaunchTask of launch.json's attach config.
#
# The game runs inside Steam's Flatpak sandbox and Steam Linux Runtime container, which have their
# own /tmp and PID namespace. The runtime names its debugger pipes and diagnostics socket after its
# PID inside that namespace, in that /tmp, so a debugger on the host can't find them. Once they
# exist, this script symlinks them into the host's temp folder under the game's host PID, and it
# removes the links when the game exits.
#
# The game is started with the WaitForDebugger startup hook (rimworld-utils/WaitForDebugger,
# built into .savedatafolder/<version>/WaitForDebugger), which holds it before RimWorld's Main runs
# until a debugger attaches, or until WAIT_FOR_DEBUGGER_TIMEOUT seconds (default 60) have passed.
# Once the links exist, the script prints "RimWorld is waiting for a debugger (PID <pid>)", the
# line tasks.json's problem matcher waits for. Stopping the script (e.g. terminating the task)
# also closes the game.
#
# Building the hook waits until no other script is compiling a mod (build_lock_lib.sh).
#
# Configuration is loaded from .vscode/build_config.sh, the same file build.sh reads. Recognized
# variables (all optional):
# - STEAM_COMMON, GAMES_DIR, RIMWORLD_EXECUTABLE: Where the game is; see launch_lib.sh
#
# The first argument is the RimWorld version (default: 1.7); any further arguments are passed to
# RimWorld.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

UTILS_DIR="$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")"
source "$UTILS_DIR/scripts/launch_lib.sh"
# shellcheck source=build_lock_lib.sh
source "$UTILS_DIR/scripts/build_lock_lib.sh"
enter_mod "$(dirname "${BASH_SOURCE[0]}")/.."

VARS="$(build_config_vars STEAM_COMMON GAMES_DIR RIMWORLD_EXECUTABLE)"
eval "$VARS"

RIMWORLD_VERSION="${1:-1.7}"
[[ $# -gt 0 ]] && shift
if runs_on_mono "$RIMWORLD_VERSION"; then
    echo "RimWorld $RIMWORLD_VERSION runs on Mono, not CoreCLR; only 1.7 and later are supported" >&2
    exit 1
fi

find_game "$RIMWORLD_VERSION"
SAVE_DIR="$PROJECT_DIR/.savedatafolder/$RIMWORLD_VERSION"
HOOK_DIR="$SAVE_DIR/WaitForDebugger"
HOST_TMP="${TMPDIR:-/tmp}"
# Where the Steam Flatpak's /tmp is visible on the host.
FLATPAK_TMP="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/.flatpak/com.valvesoftware.Steam/tmp"

if find_game_pid > /dev/null; then
    echo "RimWorld is already running with $SAVE_DIR; close it first" >&2
    exit 1
fi

find_steam

mkdir -p "$SAVE_DIR"
restore_killed_launch_config_if_unused "$SAVE_DIR"
with_build_lock dotnet build "$UTILS_DIR/WaitForDebugger/WaitForDebugger.csproj" \
    --configuration Release --nologo --verbosity quiet --output "$HOOK_DIR"

LINKS=()
remove_links() {
    rm -f -- "${LINKS[@]}"
}
stop_game() {
    pkill -f -- "-savedatafolder=$SAVE_DIR" || true
    exit 130
}
trap remove_links EXIT
trap stop_game INT TERM HUP

echo "Starting RimWorld $RIMWORLD_VERSION"
# The game's output goes to Player.log, minus terminal color codes, as well as to the terminal.
LAUNCH_ENV=(
    DOTNET_STARTUP_HOOKS="$HOOK_DIR/WaitForDebugger.dll"
    WAIT_FOR_DEBUGGER_TIMEOUT="${WAIT_FOR_DEBUGGER_TIMEOUT:-60}"
)
set_game_command "$@"
(exec_game) 2>&1 | tee >(strip_colors > "$SAVE_DIR/Player.log") &
LAUNCH_PID=$!

# Fails the script if the game (or its launch) has exited.
ensure_running() {
    if ! kill -0 "$1" 2> /dev/null; then
        echo "RimWorld exited before a debugger could attach" >&2
        exit 1
    fi
}

game_pid=""
until game_pid="$(find_game_pid)"; do
    ensure_running "$LAUNCH_PID"
    sleep 0.1
done

ns_pid="$(awk '/^NSpid:/ { print $NF }' "/proc/$game_pid/status")"
start_time="$(awk '{ print $22 }' "/proc/$game_pid/stat")"
game_tmp="$(tr '\0' '\n' < "/proc/$game_pid/environ" | sed -n 's/^TMPDIR=//p')"
game_tmp="/proc/$game_pid/root${game_tmp:-/tmp}"

names=(
    "clr-debug-pipe-$ns_pid-$start_time-in"
    "clr-debug-pipe-$ns_pid-$start_time-out"
    "dotnet-diagnostic-$ns_pid-$start_time-socket"
)
for name in "${names[@]}"; do
    until [[ -e "$game_tmp/$name" ]]; do
        ensure_running "$game_pid"
        sleep 0.1
    done
done

for name in "${names[@]}"; do
    # The Flatpak's /tmp path is the one known to work for attaching; the path through /proc is
    # only used when the game's temp folder isn't that one.
    source_path="$game_tmp/$name"
    if [[ "$FLATPAK_TMP/$name" -ef "$source_path" ]]; then
        source_path="$FLATPAK_TMP/$name"
    fi
    link="$HOST_TMP/${name/-$ns_pid-/-$game_pid-}"
    if [[ "$link" -ef "$source_path" ]]; then
        continue
    fi
    ln -sfn -- "$source_path" "$link"
    LINKS+=("$link")
done

echo "RimWorld is waiting for a debugger (PID $game_pid)"

set +e
wait "$LAUNCH_PID"
GAME_EXIT=$?
set -e
exit "$GAME_EXIT"
}
