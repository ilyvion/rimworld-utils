#!/usr/bin/env bash

# Launches a RimWorld mod project's game under GABS (CustomCommand launch
# mode) so an MCP client can drive RimBridgeServer, without touching the
# VS Code debug launch configs in launch.json.
#
# Reach it through the project's scripts symlink to rimworld-utils/scripts,
# then register it with GABS:
#
#   gabs games add <game-id>
#     Launch Mode: CustomCommand
#     Target: <absolute path to project>/scripts/gabs-launch.sh
#     Working Directory: <absolute path to project>
#
# The Target decides which project is launched, so it must be the path through that project's scripts
# symlink. The script doesn't use the Working Directory.
#
# GABS execs its CustomCommand target directly (no shell), so a bare command
# string can't do `$GABP_SERVER_PORT`-style expansion of the env vars GABS
# injects. This script exists to read those real process env vars and
# forward them into the Flatpak Steam sandbox, which does not inherit host
# env vars on its own.
#
# Configuration is loaded from .vscode/build_config.sh, the same file
# build.sh reads. Recognized variables (all optional):
# - RIMWORLD_VERSION: Version of RimWorld to launch (default: 1.7)
# - STEAM_COMMON, GAMES_DIR, RIMWORLD_EXECUTABLE: Where the game is; see launch_lib.sh
# - GABS_LAUNCH_ARGS: Array of extra RimWorld command-line arguments
# - MOD_NAME / TARGET: Where build.sh installs the mod (only needed for DevTools test runs)
#
# DevTools test runs, and launches with --hidden-window, show no window: 1.7 and later use -NoWindow,
# 1.6 and earlier run on a hidden display made by gamescope (with a visible window if gamescope isn't
# installed). The game still renders, so tools can take screenshots and click in it.
#
# On 1.7 and later, every launch uses X11 (through Xwayland) instead of Wayland; see LAUNCH_ENV below.
#
# run_tests.sh also runs this script directly, without GABS, for test runs; the GABP variables are
# then not set and not forwarded. With TEST_RAND_SEED set in its environment, a DevTools test run
# uses that run seed (the config's randSeed) instead of a random one. With KEEP_EARLIER_LAUNCHES=true, the
# launch goes on with the test runs of an earlier one, whose logs in earlier-launches/ then stay (lib.sh).
# With KEEP_UNFINISHED_RUN=true, unfinished-run is about this launch and stays too.
#
# smoke.sh runs this script with SMOKE_SAVE_DIR set in its environment, for RimWorld 1.6 and earlier.
# That folder then takes the place of .savedatafolder/<version>, the game runs on a hidden display,
# and the installed mod's test assemblies are deleted, since players don't get them.
#
# Arguments GABS passes to this script (its `args`, profile args and launch inputs) are forwarded
# to RimWorld, except `--rimworld-version <version>`, which overrides RIMWORLD_VERSION for this
# launch, and `--hidden-window`. To pick the version per launch and for DevTools test runs (see devtools/results.md), declare
# launch inputs in the GABS game config, e.g.:
#
#   "launchInputs": {
#     "rimworldVersion": {
#       "description": "RimWorld version to build and launch",
#       "type": "string",
#       "pattern": "1\\.[0-9]+",
#       "args": ["--rimworld-version", "${value}"]
#     },
#     "hiddenWindow": {
#       "description": "Run the game without showing its window",
#       "type": "boolean",
#       "args": ["--hidden-window"]
#     },
#     "runTests": {
#       "description": "Run the DevTools test suite, then quit the game",
#       "type": "boolean",
#       "args": ["--test", "--exit"]
#     },
#     "testFilter": {
#       "description": "DevTools filter expression, e.g. class == WithCountTests",
#       "type": "string",
#       "pattern": "[A-Za-z0-9_.=!~&|() \"-]+",
#       "args": ["--where", "${value}"]
#     }
#   }
#
# and start the game via the MCP `games_start` tool with `launchInputs: {"runTests": true}`. When `--test` is
# among the forwarded arguments, this script adds `--pid <packageId from About/About.xml>` and
# writes Configs/UnitTestConfig.xml into the installed mod folder (the project's own
# Configs/UnitTestConfig.xml, if any, plus a <log> element), and likewise TestPlanConfig.xml for
# `--test-plan` and SmokeTestConfig.xml for `--smoke-test`, so DevTools writes its Test.log to
# .savedatafolder/<version>/Test.log (next to Player.log). It also keeps timestamped backups of
# .savedatafolder/<version>/Config/ModsConfig.xml (ModsConfig.xml.bak-*, newest 5) before test
# runs, and restores the latest one once the game exits, however it exits. If the script itself is
# killed, .savedatafolder/<version>/restore-config stays, and the next launch restores the config.
#
# Runs scripts/build.sh $RIMWORLD_VERSION before launching, so the mod
# folder the game loads from is always up to date for the version being
# launched, and so are the user's other mods in the mod list or test plan. That build uses OBJ_DIR=obj/agent unless OBJ_DIR is already set (see build.sh).
# From that build's install step until the game has loaded (with a test plan, until every test run has
# finished), the script holds the lock Mods/.install-lock, which other mods' builds wait for before
# installing: they delete every mod's test assemblies.
# Under GABS on 1.6, it also replaces a broken library of the installed RimBridgeServer (fix_rimbridge.py).
# While another game started by this script is running, for any mod, it starts nothing and exits with 7
# (take_game_lock in launch_lib.sh). run_tests.sh and smoke.sh wait for that game themselves, and pass
# the open file descriptor of the lock they took as GAME_LOCK_FD.
# .savedatafolder/<version>/launch-pending exists from the start of the script until just
# before the game is spawned. On exit the script leaves launch-failed if the game was never spawned,
# else game-exited.
# It deletes unfinished-run, with which wait_for_test_runner.sh would go on with an earlier test run, except
# for run_tests.sh.
# test-launch.json next to it holds what test_history.py needs to know about the launch.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/launch_lib.sh"
require_rg
# launcher_running in launch_lib.sh recognizes this script by its current folder.
enter_mod "$(dirname "${BASH_SOURCE[0]}")/.."

MOD_NAME=""
TARGET=""
RIMWORLD_VERSION=""
GABS_LAUNCH_ARGS=()

VARS="$(build_config_vars MOD_NAME TARGET RIMWORLD_VERSION STEAM_COMMON GAMES_DIR RIMWORLD_EXECUTABLE GABS_LAUNCH_ARGS)"
eval "$VARS"

FORWARDED_ARGS=()
HIDE_WINDOW=false
while [[ $# -gt 0 ]]; do
    if [[ "$1" == "--rimworld-version" && $# -ge 2 ]]; then
        RIMWORLD_VERSION="$2"
        shift 2
    elif [[ "$1" == "--hidden-window" ]]; then
        HIDE_WINDOW=true
        shift
    else
        FORWARDED_ARGS+=("$1")
        shift
    fi
done

RIMWORLD_VERSION="${RIMWORLD_VERSION:-1.7}"

SAVE_DIR="${SMOKE_SAVE_DIR:-$PROJECT_DIR/.savedatafolder/$RIMWORLD_VERSION}"
mkdir -p "$SAVE_DIR"

# launch-pending exists until the game is about to be spawned, by which point Test.log has been
# replaced, so a wait on Test.log can't read the previous run's log. When this script exits, it
# leaves launch-failed if the game was never spawned (the build's output is in launch-build.log),
# else game-exited; either holds the exit code.
LAUNCH_PENDING="$SAVE_DIR/launch-pending"
LAUNCH_FAILED="$SAVE_DIR/launch-failed"
GAME_EXITED="$SAVE_DIR/game-exited"
rm -f "$LAUNCH_FAILED" "$GAME_EXITED"
[[ "${KEEP_UNFINISHED_RUN:-}" == true ]] || rm -f "$SAVE_DIR/unfinished-run"
[[ "${KEEP_EARLIER_LAUNCHES:-}" == true ]] || rm -rf "$SAVE_DIR/earlier-launches"
touch "$LAUNCH_PENDING"
on_exit() {
    local status=$?
    if [[ -e "$LAUNCH_PENDING" ]]; then
        echo "$status" > "$LAUNCH_FAILED"
        rm -f "$LAUNCH_PENDING"
    else
        echo "$status" > "$GAME_EXITED"
    fi
}
trap on_exit EXIT

# wait_for_test_runner.sh prints launch-build.log when a launch fails.
if ! find_game "$RIMWORLD_VERSION" 2>"$SAVE_DIR/launch-build.log"; then
    cat "$SAVE_DIR/launch-build.log" >&2
    exit 1
fi

# Held until this script and the flatpak-spawn that runs the game have exited.
if [[ -z "${GAME_LOCK_FD:-}" ]]; then
    take_game_lock 0 "RimWorld $RIMWORLD_VERSION, a live session" >"$SAVE_DIR/launch-build.log" || {
        status=$?
        cat "$SAVE_DIR/launch-build.log" >&2
        exit "$status"
    }
fi

# Names what a launch has to put back in the instance's config, one per line: "ModsConfig.xml=<backup>" with
# the name of a backup next to that file, and "runInBackground" if the launch switched it on in Prefs.xml.
RESTORE_CONFIG="$SAVE_DIR/restore-config"
MODS_CONFIG="$SAVE_DIR/Config/ModsConfig.xml"
PREFS="$SAVE_DIR/Config/Prefs.xml"
restore_instance_config() {
    [[ -f "$RESTORE_CONFIG" ]] || return 0
    local backup
    backup="$(sed -n 's/^ModsConfig\.xml=//p' "$RESTORE_CONFIG")"
    if [[ -n "$backup" && -f "$SAVE_DIR/Config/$backup" ]]; then
        cp "$SAVE_DIR/Config/$backup" "$MODS_CONFIG"
    fi
    if [[ -f "$PREFS" ]] && rg -qx runInBackground "$RESTORE_CONFIG"; then
        sed -i 's#<runInBackground>True</runInBackground>#<runInBackground>False</runInBackground>#' "$PREFS"
    fi
    rm -f "$RESTORE_CONFIG"
}

# An earlier launch was killed before it could do it. The game lock shows that its game has exited. The mod
# list may have been edited since then, so a copy of it stays.
if [[ -f "$RESTORE_CONFIG" ]]; then
    echo "Restoring the config that a killed launch left changed; the mod list it had is in $MODS_CONFIG.replaced" >&2
    [[ ! -f "$MODS_CONFIG" ]] || cp "$MODS_CONFIG" "$MODS_CONFIG.replaced"
    restore_instance_config
fi

# The test runs that the arguments ask DevTools for, in order: the name of each one's test plan, or an
# empty string for unit or smoke tests.
TEST_RUNS=()
# Tests expect English texts, so only live sessions, which GABS starts, get the pseudo-language.
SKIP_PSEUDO_LANGUAGE=true
[[ -z "${GABP_SERVER_PORT:-}" ]] || SKIP_PSEUDO_LANGUAGE=false
for ((i = 0; i < ${#FORWARDED_ARGS[@]}; i++)); do
    case "${FORWARDED_ARGS[i]}" in
        --test-plan|-p) TEST_RUNS+=("${FORWARDED_ARGS[i + 1]:-}"); SKIP_PSEUDO_LANGUAGE=true ;;
        --test|-t|--smoke-test|-s) TEST_RUNS+=(""); SKIP_PSEUDO_LANGUAGE=true ;;
    esac
done
TEST_PLAN="$(printf '%s\n' "${TEST_RUNS[@]}" | rg . || true)"

# Before the build, so that the test history names the code that was built. Git may leave a process
# running (fsmonitor).
if [[ -z "${SMOKE_SAVE_DIR:-}" ]]; then
    without_game_lock "$PROJECT_DIR/scripts/test_history.py" launch "$SAVE_DIR" "$GAME_DIR" "$STEAM_COMMON" "${TEST_RUNS[@]}" \
        || echo "Warning: this run's results won't be added to the test history" >&2
fi

TARGET="${TARGET:-$STEAM_COMMON/RimWorld/Mods/$MOD_NAME}"
# build.sh locks this descriptor when it starts installing. A lock lasts until every copy of its
# descriptor is closed, so it stays held here until release_install_lock's process exits.
INSTALL_LOCK_FD=""
if [[ "$(basename "$(dirname "$TARGET")")" == Mods ]]; then
    mkdir -p "$(dirname "$TARGET")"
    exec {INSTALL_LOCK_FD}>>"$(dirname "$TARGET")/.install-lock"
fi

without_game_lock env OBJ_DIR="${OBJ_DIR:-obj/agent}" INSTALL_LOCK_FD="$INSTALL_LOCK_FD" TEST_PLAN="$TEST_PLAN" \
    SKIP_PSEUDO_LANGUAGE="$SKIP_PSEUDO_LANGUAGE" "$PROJECT_DIR/scripts/build.sh" "$RIMWORLD_VERSION" 2>&1 \
    | tee "$SAVE_DIR/launch-build.log"

if [[ "$RIMWORLD_VERSION" == 1.6 && -n "${GABP_SERVER_PORT:-}" ]]; then
    "$PROJECT_DIR/scripts/fix_rimbridge.py" "$STEAM_COMMON" 2>&1 | tee -a "$SAVE_DIR/launch-build.log" || true
fi

RUNNING_TESTS=false
# A test plan's child process runs unit tests, so UnitTestConfig is always written.
CONFIG_NAMES=(UnitTestConfig)
HAS_PID=false
HIDDEN_STATUS=""
LAUNCH_ENV=()
# Makes 1.7 and later use X11 instead of Wayland. On Wayland, a hidden window renders no frames and so
# runs no OnGUI, and only real mouse or keyboard input lets a program write to the clipboard, which
# clicks made by a tool aren't.
[[ "$HAS_LOGFILE" == true ]] || LAUNCH_ENV+=(WAYLITH_BACKEND=x11)
for arg in "${FORWARDED_ARGS[@]}"; do
    case "$arg" in
        --test|-t) RUNNING_TESTS=true ;;
        --test-plan|-p) RUNNING_TESTS=true; CONFIG_NAMES+=(TestPlanConfig) ;;
        --smoke-test|-s) RUNNING_TESTS=true; CONFIG_NAMES+=(SmokeTestConfig) ;;
    esac
    [[ "$arg" == "--pid" ]] && HAS_PID=true
done

if [[ "$RUNNING_TESTS" == true ]]; then
    if [[ "$HAS_PID" == false ]]; then
        PACKAGE_ID="$(sed -n 's:.*<packageId>\(.*\)</packageId>.*:\1:p' "$PROJECT_DIR/About/About.xml" | head -1)"
        FORWARDED_ARGS=(--pid "$PACKAGE_ID" "${FORWARDED_ARGS[@]}")
    fi
    HIDE_WINDOW=true
    # build.sh deletes Configs from the mod folder, so the config is written after it. Test.log is truncated
    # by DevTools at the start of each run; remove it too so a stale one can't be read.
    mkdir -p "$TARGET/Configs"
    # The project's own Configs/<name>.xml (optional; DevTools settings such as
    # warningsAllowed/errorsAllowed, without a <log> element) is merged with the log folder.
    for name in "${CONFIG_NAMES[@]}"; do
        if [[ -f "$PROJECT_DIR/Configs/$name.xml" ]]; then
            cp "$PROJECT_DIR/Configs/$name.xml" "$TARGET/Configs/$name.xml"
        else
            printf '<TestConfig>\n</TestConfig>\n' > "$TARGET/Configs/$name.xml"
        fi
        sed -i "s#</TestConfig>#<log><folder>$SAVE_DIR</folder></log></TestConfig>#" "$TARGET/Configs/$name.xml"
        if [[ -n "${TEST_RAND_SEED:-}" ]]; then
            sed -i -e 's#<randSeed>[^<]*</randSeed>##' \
                -e "s#</TestConfig>#<randSeed>$TEST_RAND_SEED</randSeed></TestConfig>#" \
                "$TARGET/Configs/$name.xml"
        fi
    done
    rm -f "$SAVE_DIR/Test.log"

    # DevTools test plans can rewrite ModsConfig.xml. Keep timestamped copies (only when the
    # content changed, newest 5) so a run's actual mod list stays available, and note the latest one
    # for restore_instance_config, which puts it back once the game exits.
    if [[ -f "$MODS_CONFIG" ]]; then
        LATEST_BACKUP="$(ls -1t "$MODS_CONFIG".bak-* 2>/dev/null | head -1 || true)"
        if [[ -z "$LATEST_BACKUP" ]] || ! cmp -s "$MODS_CONFIG" "$LATEST_BACKUP"; then
            cp "$MODS_CONFIG" "$MODS_CONFIG.bak-$(date +%Y%m%d-%H%M%S)"
        fi
        ls -1t "$MODS_CONFIG".bak-* 2>/dev/null | tail -n +6 | xargs -r rm --
        LATEST_BACKUP="$(ls -1t "$MODS_CONFIG".bak-* 2>/dev/null | head -1)"
        echo "ModsConfig.xml=$(basename "$LATEST_BACKUP")" >"$RESTORE_CONFIG"
    fi
fi

if [[ -n "${SMOKE_SAVE_DIR:-}" ]]; then
    HIDE_WINDOW=true
    find "$TARGET" \( -name DevTools.dll -o -name '*.Tests.dll' \) -delete
fi

# -NoWindow exists in 1.7+; 1.6 and earlier are not known to support it and run on a hidden display
# instead (HIDDEN_STATUS).
if [[ "$HIDE_WINDOW" == true && "$HAS_LOGFILE" == false ]]; then
    FORWARDED_ARGS+=(-NoWindow)
elif [[ "$HIDE_WINDOW" == true ]]; then
    HIDDEN_STATUS="$SAVE_DIR/hidden-display-status"
fi

# An unfocused or hidden game stops updating, so its tests never start, unless it runs in the
# background. DevTools turns that on for its test runs, and RimBridgeServer does under GABS. RimTest
# Redux doesn't, so without GABS (run_tests.sh), the instance's Prefs.xml is switched on for the
# launch and switched back once the game exits.
if [[ -z "${GABP_SERVER_PORT:-}" && -f "$PREFS" ]] \
    && rg -q '<runInBackground>False</runInBackground>' "$PREFS"; then
    echo runInBackground >>"$RESTORE_CONFIG"
    sed -i 's#<runInBackground>False</runInBackground>#<runInBackground>True</runInBackground>#' "$PREFS"
fi

# flatpak-spawn --host hands the game off to a host-side process tree that isn't a descendant of
# this script (or of the flatpak-spawn client below), so a signal sent to either of those never
# reaches the game. GABS tracks the flatpak-spawn client's PID, so `games_stop`/`games_kill` need
# a trap here that reaches the real game process by another means: its -savedatafolder argument is
# unique per project, so it also can't affect another project's or an unrelated RimWorld instance.
stop_game() {
    flatpak-spawn --host pkill -f -- "-savedatafolder=$SAVE_DIR" || true
    wait "$GAME_PID" 2>/dev/null
    restore_instance_config
    exit 0
}
trap stop_game TERM INT

CAPTURED_LOG=""
[[ "$HAS_LOGFILE" == true ]] || CAPTURED_LOG="$SAVE_DIR/Player.log"

# Launched by run_tests.sh rather than GABS, there is no GABP server to forward, and RimBridgeServer
# (if enabled) runs standalone.
if [[ -n "${GABP_SERVER_PORT:-}" ]]; then
    LAUNCH_ENV+=(
        GABP_SERVER_PORT="$GABP_SERVER_PORT"
        GABP_TOKEN="${GABP_TOKEN:?GABP_TOKEN not set while GABP_SERVER_PORT is}"
        GABS_GAME_ID="${GABS_GAME_ID:-rimworld}"
    )
fi
set_game_command "${GABS_LAUNCH_ARGS[@]}" "${FORWARDED_ARGS[@]}"

# Whether the game still needs its mod's installed files to stay as they are.
game_is_starting() {
    if [[ -n "$TEST_PLAN" ]]; then
        # Each of a plan's jobs starts another game.
        local end='Test plan finished'
        [[ ${#TEST_RUNS[@]} -eq 1 ]] || end='All test runs finished'
        ! rg -q "$end\. Result:" "$SAVE_DIR/Test.log" 2>/dev/null
    elif [[ "$RUNNING_TESTS" == true ]]; then
        # DevTools creates it once everything has loaded.
        [[ ! -e "$SAVE_DIR/Test.log" ]]
    elif [[ -n "${SMOKE_SAVE_DIR:-}" ]]; then
        ! rg -q '^Reached the main menu' "$SAVE_DIR/SmokeTest.log" 2>/dev/null
    else
        # Without test arguments (RimTest Redux, live sessions) no log marks the end of loading.
        local assemblies=("$TARGET/$RIMWORLD_VERSION/Assemblies"/*.Tests.dll)
        [[ -e "${assemblies[0]}" ]] || return 1
        # The bracket keeps the pattern from matching this command line itself.
        ! flatpak-spawn --host bash -c '
            for pid in $(pgrep -f -- "$1"); do
                rg --no-config --no-mmap -qF -- "/$2" "/proc/$pid/maps" 2>/dev/null && exit 0
            done
            exit 1
        ' bash "[-]savedatafolder=$SAVE_DIR" "$(basename "${assemblies[0]}")"
    fi
}

# Runs in the background with the only open copy of INSTALL_LOCK_FD, so the lock ends when this
# returns: once the game has started or exited, or, except with a test plan, after 5 minutes.
release_install_lock() {
    local deadline=$((SECONDS + 300))
    while kill -0 "$GAME_PID" 2>/dev/null && game_is_starting; do
        [[ -n "$TEST_PLAN" ]] || ((SECONDS < deadline)) || break
        sleep 1
    done
}

rm -f "$LAUNCH_PENDING"

# Runs on the host: joins Steam's sandbox (--parent-pid) the way Steam's own launches do, and, when
# given a log path, writes the game's output, minus terminal color codes, to it. When given a status
# path, runs the game on a hidden gamescope display. gamescope always exits with 0, so the game's
# exit code goes through that file. gamescope has to start on this side of flatpak-spawn, which
# passes on the session's DISPLAY rather than the caller's.
[[ -n "$INSTALL_LOCK_FD" ]] || exec {INSTALL_LOCK_FD}>/dev/null
flatpak-spawn --host bash -c '
    set -o pipefail
    log=$1
    hidden_status=$2
    shift 2
    steam_pid=$(pgrep -o -x steam) || { echo "Steam is not running" >&2; exit 1; }
    if [[ -n "$hidden_status" ]] && ! command -v gamescope >/dev/null; then
        echo "gamescope is not installed, so the game window will be visible" >&2
        hidden_status=""
    fi
    if [[ -n "$hidden_status" ]]; then
        rm -f "$hidden_status"
        gamescope --backend headless -W 3440 -H 1440 -r 60 -- bash -c "
            status_file=\$1
            shift
            \"\$@\"
            echo \$? > \"\$status_file\"
        " bash "$hidden_status" \
            flatpak run --parent-pid="$steam_pid" --parent-share-pids "$@"
        # No file: gamescope failed to start, or the game was stopped.
        status=$(cat "$hidden_status" 2>/dev/null) || status=1
        rm -f "$hidden_status"
        exit "$status"
    fi
    if [[ -z "$log" ]]; then
        exec flatpak run --parent-pid="$steam_pid" --parent-share-pids "$@"
    fi
    flatpak run --parent-pid="$steam_pid" --parent-share-pids "$@" 2>&1 \
        | sed -u "s/\x1b\[[0-9;]*[A-Za-z]//g" > "$log"
' bash "$CAPTURED_LOG" "$HIDDEN_STATUS" "${GAME_COMMAND[@]}" {INSTALL_LOCK_FD}>&- &
GAME_PID=$!
release_install_lock &
exec {INSTALL_LOCK_FD}>&-
set +e
wait "$GAME_PID"
GAME_EXIT=$?
set -e
restore_instance_config
exit "$GAME_EXIT"
}
