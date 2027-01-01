# shellcheck shell=bash
# How a mod project's game is started: which install a RimWorld version comes from, and the flatpak
# command that runs it, and the lock that keeps agents' games from running at the same time. Sourced by
# gabs-launch.sh, debug-launch.sh, hot-reload.sh, launch-game.sh, restore_config.sh,
# run_devtools_tests.sh, run_tests.sh, smoke.sh, wait_for_game.sh and wait_for_test_runner.sh.
#
# Every version runs inside Steam's Flatpak sandbox and the Steam Linux Runtime Steam itself launches
# it in: 1.7 and later in Steam Linux Runtime 4.0, 1.6 and earlier in 2.0 (soldier) with 1.0 (scout)
# on top. RimWorld 1.7 and later have no -logfile option, so the launcher has to write the game's
# output to Player.log.

# shellcheck source=lib.sh
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/lib.sh"

# Set by build_config.sh only, not by the environment (see find_game).
STEAM_COMMON=""
GAMES_DIR=""
RIMWORLD_EXECUTABLE=""

# config_vars for the .vscode/build_config.sh in PROJECT_DIR.
build_config_vars() {
    config_vars "$PROJECT_DIR/.vscode/build_config.sh" "$@"
}

set_steam_common() {
    STEAM_COMMON="${STEAM_COMMON:-$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common}"
}

# How long run_tests.sh, smoke.sh and wait_for_game.sh wait for another mod's game by default. With it,
# a run that waited usually still ends within the 10 minutes that an agent's foreground command has.
# shellcheck disable=SC2034 # used by the scripts that source this file
GAME_LOCK_WAIT=240

# Takes the lock that one game at a time holds, whichever mod it is for, waiting up to $1 seconds for
# it. $2 says what it is for, such as "RimWorld 1.7, a test run". Returns 7, after a message that names
# the mod whose game is running, if it didn't get the lock.
#
# Only gabs-launch.sh, run_tests.sh and smoke.sh take it, so games the user starts in another way neither
# wait nor count. The lock lasts until every copy of the descriptor GAME_LOCK_FD is closed: gabs-launch.sh
# keeps it until the game has exited. Programs that can outlive the game, such as dotnet's build
# servers, must not inherit it (without_game_lock). Reads PROJECT_DIR and STEAM_COMMON.
take_game_lock() {
    local wait=$1 file holder
    set_steam_common
    file="$STEAM_COMMON/RimWorld/Mods/.game-lock"
    mkdir -p "$(dirname "$file")"
    exec {GAME_LOCK_FD}>>"$file"
    if ! flock --nonblock "$GAME_LOCK_FD"; then
        holder="$(cat "$file")"
        if ((wait > 0)); then
            echo "Waiting up to $wait s for another game to exit: $holder"
        fi
        if ((wait == 0)) || ! flock --timeout "$wait" "$GAME_LOCK_FD"; then
            echo "Nothing was started, because another game is running: $(cat "$file")"
            exec {GAME_LOCK_FD}>&-
            GAME_LOCK_FD=""
            return 7
        fi
    fi
    echo "$(basename "$PROJECT_DIR") on $2 ($PROJECT_DIR)" >"$file"
}

# Runs a command that doesn't inherit the game lock.
without_game_lock() (
    exec {GAME_LOCK_FD}>&-
    "$@"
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
    set_steam_common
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
# - NO_SOUND: if true, the game finds no sound output, and goes on without one
set_game_command() {
    local var
    GAME_COMMAND=()
    if [[ "${NO_SOUND:-false}" == true ]]; then
        # Without the sound server, the game would try ALSA, which can play on the sound card directly.
        # With an empty configuration, ALSA knows no devices. Flatpak sets PULSE_SERVER itself, so that
        # variable can't be used.
        GAME_COMMAND+=(--nosocket=pulseaudio --env=ALSA_CONFIG_PATH=/dev/null)
    fi
    GAME_COMMAND+=(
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

# Prints the package ID of the mod in PROJECT_DIR.
mod_package_id() {
    sed -n 's:.*<packageId>\(.*\)</packageId>.*:\1:p' "$PROJECT_DIR/About/About.xml" | head -1
}

# Fails with a message unless the mod list in the save data folder $1 has the mod with the package ID $2. A test
# run needs that, since the game otherwise stays at the main menu without running a test. So does a test plan,
# whose own mod lists are for the games that its jobs start.
check_mod_is_active() {
    local mods_config="$1/Config/ModsConfig.xml" problem
    if [[ ! -f "$mods_config" ]]; then
        problem="$mods_config doesn't exist"
    elif ! rg -qi "<li>\s*${2//./\\.}\s*</li>" "$mods_config"; then
        problem="$mods_config doesn't list $2"
    else
        return 0
    fi
    echo "$problem, so the game would start without the mod and run no tests. Add $2 to its <activeMods>, with Harmony, the official content and the mod's dependencies before it." >&2
    return 1
}

# What wait_for_test_runner.sh writes to game-exited instead of an exit code when the launcher was killed
# before it could write it.
# shellcheck disable=SC2034 # used by the scripts that source this file
LAUNCHER_KILLED="unknown, since its launcher was killed"

# Whether a gabs-launch.sh started in PROJECT_DIR, by GABS or by a script, is running. It may still be
# building.
launcher_running() {
    local pid folder
    # The kernel names a process's folder without links.
    folder="$(readlink -f "$PROJECT_DIR")"
    for pid in $(pgrep -f 'gabs-launch[.]sh' || true); do
        [[ "$(readlink "/proc/$pid/cwd" 2>/dev/null)" == "$folder" ]] && return 0
    done
    return 1
}

# Whether neither a game with the save data folder $1 nor a gabs-launch.sh of PROJECT_DIR is running. If the
# host can't be asked about the game, this fails, as if the game were running.
nothing_runs() {
    ! launcher_running || return 1
    # The bracket keeps the pattern from matching this command line itself.
    # shellcheck disable=SC2016 # the inner Bash expands it
    [[ "$(flatpak-spawn --host bash -c 'pgrep -f -- "$1" >/dev/null || echo "exit code $?"' \
        bash "[-]savedatafolder=$1" 2>/dev/null)" == "exit code 1" ]]
}

# Puts back what gabs-launch.sh changed in the config in the save data folder $1. The file restore-config there
# names it, one per line: "ModsConfig.xml=<backup>" with the name of a backup next to that file, and
# "runInBackground" if the launch switched it on in Prefs.xml.
restore_instance_config() {
    local file="$1/restore-config" config="$1/Config" backup
    [[ -f "$file" ]] || return 0
    backup="$(sed -n 's/^ModsConfig\.xml=//p' "$file")"
    if [[ -n "$backup" && -f "$config/$backup" ]]; then
        cp "$config/$backup" "$config/ModsConfig.xml"
    fi
    if [[ -f "$config/Prefs.xml" && -n "$(sed -n '/^runInBackground$/p' "$file")" ]]; then
        sed -i 's#<runInBackground>True</runInBackground>#<runInBackground>False</runInBackground>#' "$config/Prefs.xml"
    fi
    rm -f "$file"
}

# The same for a launch that was killed before it could do it. The mod list may have been edited since then,
# so a copy of it stays. Only for a caller that knows that no launch or game uses the folder.
restore_killed_launch_config() {
    local mods_config="$1/Config/ModsConfig.xml"
    [[ -f "$1/restore-config" ]] || return 0
    echo "Restoring the config that a killed launch left changed; the mod list it had is in $mods_config.replaced" >&2
    [[ ! -f "$mods_config" ]] || cp "$mods_config" "$mods_config.replaced"
    restore_instance_config "$1"
}

# The same, unless a launch or game may still be using the folder.
restore_killed_launch_config_if_unused() {
    [[ -f "$1/restore-config" ]] || return 0
    ! nothing_runs "$1" || restore_killed_launch_config "$1"
}
