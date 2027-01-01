# shellcheck shell=bash
# The lock that keeps the scripts from compiling mods, or projects of rimworld-utils, at the same time.
# Sourced by build.sh, run_unit_tests.sh, run_on_game_runtime.sh, check_testkit.sh, check_patches.sh,
# check_harmony.sh, check_asset_pack_baker.sh, smoke.sh, debug-launch.sh, test_tools.sh and
# with_build_lock.sh, which runs a command for Python scripts.
#
# Builds of different mods write the same files: each compiles ilyvion.Laboratory and the analyzers in
# rimworld-utils. Two at once can damage them.
# Tests: scripts/build-tests/test_build_lock.py, scripts/smoke-tests/test_smoke.py

# Runs a command that compiles a mod, after waiting for the build that another script is running, if any.
# Returns the command's exit code. The command must not take the install lock (build.sh) or the game lock
# (launch_lib.sh), whose holders can be waiting for this one. The message about waiting goes to stderr, so that a script that reads the
# command's output can still show it.
with_build_lock() (
    # Not in XDG_CACHE_HOME, which is another folder in a Flatpak sandbox.
    file="$HOME/.cache/rimworld-utils/build-lock"
    mkdir -p "$(dirname "$file")"
    exec {lock_fd}>>"$file"
    if ! flock --nonblock "$lock_fd"; then
        echo "Waiting for another build to finish: $(cat "$file")" >&2
        flock "$lock_fd"
    fi
    echo "$PWD" >"$file"
    # The build servers that dotnet leaves running must not inherit the lock.
    (
        exec {lock_fd}>&-
        "$@"
    )
    exit # Keeps this shell, which holds the lock, from being replaced by the command.
)

# Runs a command, and prints its output, to stderr, only if it fails. Returns its exit code.
print_if_failed() {
    local output status=0
    output="$("$@" 2>&1)" || status=$?
    [[ "$status" == 0 ]] || printf '%s\n' "$output" >&2
    return "$status"
}

# Builds the Release configuration of the project $1 with the build lock. Prints the build's output only if
# it fails.
build_tool() {
    with_build_lock print_if_failed dotnet build "$1" --configuration Release -nologo
}
