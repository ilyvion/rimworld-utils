# shellcheck shell=bash
# How a mod project's game is started: which install a RimWorld version comes from, and the flatpak
# command that runs it. Sourced by gabs-launch.sh, debug-launch.sh, hot-reload.sh, launch-game.sh,
# run_tests.sh and smoke.sh.
#
# Every version runs inside Steam's Flatpak sandbox and the Steam Linux Runtime Steam itself launches
# it in: 1.7 and later in Steam Linux Runtime 4.0, 1.6 and earlier in 2.0 (soldier) with 1.0 (scout)
# on top. RimWorld 1.7 and later have no -logfile option, so the launcher has to write the game's
# output to Player.log.

# Set by build_config.sh only, not by the environment (see find_game).
STEAM_COMMON=""
GAMES_DIR=""
RIMWORLD_EXECUTABLE=""

# Prints declarations of the named variables that .vscode/build_config.sh in PROJECT_DIR sets, for
# the caller to eval.
build_config_vars() (
    [[ -f "$PROJECT_DIR/.vscode/build_config.sh" ]] || exit 0
    set +u
    # shellcheck source=/dev/null
    source "$PROJECT_DIR/.vscode/build_config.sh" || exit 1
    for var in "$@"; do
        if [[ -v "$var" ]]; then
            declare -p "$var"
        fi
    done
)

# Whether a version runs on Mono rather than CoreCLR.
runs_on_mono() {
    [[ "$1" == 1.[0-6] ]]
}

# Finds the game for a version. The Steam install is used for the version its Version.txt names, and
# GAMES_DIR/<version>/RimWorld for every other one. Fails with a message if neither has the version.
#
# Reads, and gives defaults to:
# - STEAM_COMMON: the Flatpak Steam install's steamapps/common folder
# - GAMES_DIR: folder with copies of other RimWorld versions (default: rimworld-utils/Games)
# - RIMWORLD_EXECUTABLE: when already set, used whatever its version
# Sets GAME_DIR, RUNTIME_ENTRY_POINT, RUNTIME_LAYER and HAS_LOGFILE.
find_game() {
    local version=$1 executable_name=RimWorld steam_version=""
    STEAM_COMMON="${STEAM_COMMON:-$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common}"
    GAMES_DIR="${GAMES_DIR:-$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")/Games}"
    HAS_LOGFILE=false
    RUNTIME_ENTRY_POINT="$STEAM_COMMON/SteamLinuxRuntime_4/_v2-entry-point"
    RUNTIME_LAYER=()
    if runs_on_mono "$version"; then
        executable_name=RimWorldLinux
        HAS_LOGFILE=true
        RUNTIME_ENTRY_POINT="$STEAM_COMMON/SteamLinuxRuntime_soldier/_v2-entry-point"
        RUNTIME_LAYER=("$STEAM_COMMON/SteamLinuxRuntime/scout-on-soldier-entry-point-v2" --)
    fi
    if [[ -z "$RIMWORLD_EXECUTABLE" ]]; then
        if [[ -f "$STEAM_COMMON/RimWorld/Version.txt" ]]; then
            # Without the byte order mark and carriage return.
            steam_version="$(tr -d '\357\273\277\r\n' <"$STEAM_COMMON/RimWorld/Version.txt")"
        fi
        if [[ "$steam_version" == "$version."* ]]; then
            RIMWORLD_EXECUTABLE="$STEAM_COMMON/RimWorld/$executable_name"
        else
            RIMWORLD_EXECUTABLE="$GAMES_DIR/$version/RimWorld/$executable_name"
        fi
    fi
    if [[ ! -f "$RIMWORLD_EXECUTABLE" ]]; then
        echo "RimWorld $version is not installed: $RIMWORLD_EXECUTABLE does not exist, and the Steam install holds ${steam_version:-an unknown version}" >&2
        return 1
    fi
    GAME_DIR="$(dirname "$RIMWORLD_EXECUTABLE")"
}

# Sets GAME_COMMAND to the arguments of the flatpak run that starts the game find_game found, with
# the RimWorld arguments given. Reads PROJECT_DIR, SAVE_DIR and:
# - LAUNCH_ENV: array of NAME=value environment variables for the game
# - SHARED_SAVES: if true, the game uses its default save folder instead of SAVE_DIR
set_game_command() {
    local var
    GAME_COMMAND=(
        --filesystem="$PROJECT_DIR"
        --filesystem="$GAME_DIR"
        --env=HARMONY_LOG_FILE="$SAVE_DIR/Harmony.log"
        --env=PRESSURE_VESSEL_FILESYSTEMS_RW="$PROJECT_DIR:$GAME_DIR"
        --env=SteamAppId=294100
        --env=SteamGameId=294100
    )
    for var in "${LAUNCH_ENV[@]}"; do
        GAME_COMMAND+=(--env="$var")
    done
    GAME_COMMAND+=(
        --command="$RUNTIME_ENTRY_POINT"
        com.valvesoftware.Steam
        --verb=waitforexitandrun
        --
        "${RUNTIME_LAYER[@]}"
        "$RIMWORLD_EXECUTABLE"
    )
    if [[ "$HAS_LOGFILE" == true ]]; then
        GAME_COMMAND+=(-logfile "$SAVE_DIR/Player.log")
    else
        # Keeps the game from writing its own Player.log into the main game directory.
        GAME_COMMAND+=(-NoFileLog)
    fi
    [[ "${SHARED_SAVES:-false}" == true ]] || GAME_COMMAND+=(-savedatafolder="$SAVE_DIR")
    GAME_COMMAND+=("$@")
}

# Sets STEAM_PID to the running Steam client's, or fails with a message.
find_steam() {
    STEAM_PID="$(pgrep -o -x steam)" || {
        echo "Steam is not running" >&2
        return 1
    }
}

# Replaces this shell with the game set_game_command prepared. It joins Steam's sandbox
# (--parent-pid) the way Steam's own launches do. Needs find_steam's STEAM_PID.
exec_game() {
    exec flatpak run --parent-pid="$STEAM_PID" --parent-share-pids "${GAME_COMMAND[@]}"
}

# Removes terminal color codes from a game's output.
strip_colors() {
    sed -u 's/\x1b\[[0-9;]*[A-Za-z]//g'
}

# Prints the host PID of the CoreCLR game launched with SAVE_DIR. Its -savedatafolder argument is
# unique per project; the Flatpak and container processes wrapping it carry the same argument, so the
# process name tells the game itself apart.
find_game_pid() {
    local pid
    for pid in $(pgrep -f -- "-savedatafolder=$SAVE_DIR"); do
        if [[ "$(cat "/proc/$pid/comm" 2>/dev/null)" == RimWorld ]]; then
            echo "$pid"
            return 0
        fi
    done
    return 1
}

# Whether a gabs-launch.sh started in PROJECT_DIR, by GABS or by a script, is running. It may still be
# building.
launcher_running() {
    local pid
    for pid in $(pgrep -f 'gabs-launch[.]sh' || true); do
        [[ "$(readlink "/proc/$pid/cwd" 2>/dev/null)" == "$PROJECT_DIR" ]] && return 0
    done
    return 1
}
