#!/usr/bin/env bash

# Runs a RimWorld mod project under `dotnet watch`, so C# edits are applied to the running game
# (hot reload) without restarting it. RimWorld 1.7 and later only, since they run on CoreCLR. The
# project is the one whose scripts symlink it is called through, whatever the current folder.
#
# `dotnet watch` builds the mod's project (Source/$MOD_NAME/$MOD_NAME.csproj), then starts this
# script again with --launch as the project's RunCommand. That installs the mod with build.sh and
# starts the game the way debug-launch.sh does, inside Steam's Flatpak sandbox and Steam Linux
# Runtime container, passing on the environment variables `dotnet watch` sets for its hot reload
# agent. Edits `dotnet watch` can't apply to a running game make it ask whether to restart the game,
# which rebuilds and reinstalls the mod first; DOTNET_WATCH_RESTART_ON_RUDE_EDIT=true restarts
# without asking. Ctrl+R restarts the game too.
#
# The agent talks to `dotnet watch` through a socket in `dotnet watch`'s temp folder. This script
# sets that folder to the Steam Flatpak's /tmp, which is the game's /tmp, so Steam must be running.
#
# The game's output goes to .savedatafolder/<version>/Player.log, not to the terminal.
#
# Configuration is loaded from .vscode/build_config.sh, the same file build.sh reads. Recognized
# variables:
# - MOD_NAME: Name of the mod (required)
# - CONFIGURATION: Must be Debug (the default), since hot reload needs an unoptimized build
# - STEAM_COMMON, GAMES_DIR, RIMWORLD_EXECUTABLE: Where the game is (optional); see launch_lib.sh
#
# Usage: hot-reload.sh [<version>] [<dotnet watch options>] [-- <RimWorld arguments>]
# The version defaults to 1.7. Intermediate output goes to obj/watch/<version> in each project.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/launch_lib.sh"
enter_mod "$(dirname "${BASH_SOURCE[0]}")/.."
CONFIG_FILE="$PROJECT_DIR/.vscode/build_config.sh"
OBJ_DIR=obj/watch

MOD_NAME=""
CONFIGURATION=""

VARS="$(build_config_vars MOD_NAME CONFIGURATION STEAM_COMMON GAMES_DIR RIMWORLD_EXECUTABLE)"
eval "$VARS"

: "${MOD_NAME:?MOD_NAME is not set in $CONFIG_FILE}"
if [[ "${CONFIGURATION:-Debug}" != Debug ]]; then
    echo "CONFIGURATION is $CONFIGURATION in $CONFIG_FILE; hot reload needs a Debug build" >&2
    exit 1
fi
# Where the Steam Flatpak's /tmp is visible on the host.
FLATPAK_TMP="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/.flatpak/com.valvesoftware.Steam/tmp"

check_version() {
    if runs_on_mono "$1"; then
        echo "RimWorld $1 runs on Mono, not CoreCLR; only 1.7 and later support hot reload" >&2
        exit 1
    fi
}

# Starts `dotnet watch` with this script as the project's RunCommand.
watch() {
    local version=1.7
    if [[ "${1:-}" =~ ^[0-9]+\.[0-9]+$ ]]; then
        version="$1"
        shift
    fi
    check_version "$version"
    find_game "$version"

    if [[ ! -d "$FLATPAK_TMP" ]]; then
        echo "$FLATPAK_TMP does not exist; start Steam first" >&2
        exit 1
    fi
    # The hot reload agent's socket is created here, where the game sees it as /tmp.
    export TMPDIR="$FLATPAK_TMP"

    if [[ -e "$PROJECT_DIR/.deps" ]]; then
        export RimWorldSteamWorkshopFolderPath="$PROJECT_DIR/.deps/refs"
    fi

    # Same global properties as build.sh's build, so its build at launch has nothing to recompile.
    exec dotnet watch \
        --project "$PROJECT_DIR/Source/$MOD_NAME/$MOD_NAME.csproj" \
        --configuration Debug \
        --property "RimWorldVersion=$version" \
        --property "BaseIntermediateOutputPath=$OBJ_DIR/$version/" \
        --property "RunCommand=$PROJECT_DIR/scripts/hot-reload.sh" \
        --property "RunArguments=--launch $version" \
        --property "RunWorkingDirectory=$PROJECT_DIR" \
        "$@"
}

# Installs the mod and starts the game with the hot reload agent `dotnet watch` asked for.
launch() {
    local version="$1"
    shift
    check_version "$version"
    find_game "$version"

    SAVE_DIR="$PROJECT_DIR/.savedatafolder/$version"
    local hook_dir pipe
    hook_dir="$SAVE_DIR/HotReload"

    if find_game_pid > /dev/null; then
        echo "RimWorld is already running with $SAVE_DIR; close it first" >&2
        exit 1
    fi

    find_steam
    restore_killed_launch_config_if_unused "$SAVE_DIR"

    : "${DOTNET_STARTUP_HOOKS:?DOTNET_STARTUP_HOOKS is not set; run this script without --launch}"
    : "${DOTNET_WATCH_HOTRELOAD_NAMEDPIPE_NAME:?DOTNET_WATCH_HOTRELOAD_NAMEDPIPE_NAME is not set}"

    # The variables `dotnet watch` set for the game are passed to the game only. A dotnet process
    # started from here (the build below) would otherwise load the agent too, and take the
    # connection `dotnet watch` waits for from the game.
    local -A game_env=()
    local var
    for var in DOTNET_STARTUP_HOOKS DOTNET_WATCH_HOTRELOAD_NAMEDPIPE_NAME DOTNET_MODIFIABLE_ASSEMBLIES \
        DOTNET_WATCH DOTNET_WATCH_ITERATION HOTRELOAD_DELTA_CLIENT_LOG_MESSAGES; do
        if [[ -v "$var" ]]; then
            game_env[$var]="${!var}"
            unset "$var"
        fi
    done

    OBJ_DIR="$OBJ_DIR" "$PROJECT_DIR/scripts/build.sh" "$version"

    # The agent lives in the host's .NET SDK, which the sandbox can't see, so it runs from a copy
    # in the save folder.
    rm -rf "$hook_dir"
    mkdir -p "$hook_dir"
    local hooks=() hook
    IFS=: read -ra hook_paths <<< "${game_env[DOTNET_STARTUP_HOOKS]}"
    for hook in "${hook_paths[@]}"; do
        cp -- "$hook" "$hook_dir/"
        hooks+=("$hook_dir/$(basename "$hook")")
    done
    game_env[DOTNET_STARTUP_HOOKS]="$(IFS=:; echo "${hooks[*]}")"
    # A relative pipe name resolves against the game's temp folder, which needn't be /tmp; the
    # socket is in the Flatpak's /tmp (see watch).
    pipe="${game_env[DOTNET_WATCH_HOTRELOAD_NAMEDPIPE_NAME]}"
    [[ "$pipe" == /* ]] || game_env[DOTNET_WATCH_HOTRELOAD_NAMEDPIPE_NAME]="/tmp/CoreFxPipe_$pipe"
    : "${game_env[DOTNET_MODIFIABLE_ASSEMBLIES]:=debug}"
    # Makes the agent log its own steps, prefixed with this, to Player.log.
    : "${game_env[HOTRELOAD_DELTA_CLIENT_LOG_MESSAGES]:=[HotReloadAgent]}"

    LAUNCH_ENV=()
    for var in "${!game_env[@]}"; do
        LAUNCH_ENV+=("$var=${game_env[$var]}")
    done
    set_game_command "$@"

    # `dotnet watch` stops the game this way to restart it; exiting with 0 keeps it from reporting
    # that as an error.
    trap 'pkill -f -- "-savedatafolder=$SAVE_DIR" || true; exit 0' INT TERM HUP

    echo "Starting RimWorld $version; its output goes to $SAVE_DIR/Player.log"
    (exec_game) 2>&1 | strip_colors > "$SAVE_DIR/Player.log" &
    wait $!
}

if [[ "${1:-}" == --launch ]]; then
    shift
    launch "$@"
else
    watch "$@"
fi
exit
}
