# shellcheck shell=bash
# What several of the scripts need to know about a mod: its config files, default RimWorld version, test
# framework and test results, and the names of the release markers. Also has the check for ripgrep that every script
# which uses it makes, and how a script gets to the folder it works on.
#
# The functions take the mod's folder or file as an argument, and depend neither on the current folder
# nor on the caller's variables, except for confirm_current_folder.

# Stops the script with the exit code $1 (default 4) if ripgrep is missing: a condition that runs it would
# only count as false. Also keeps the user's ripgrep config from changing what the script finds.
require_rg() {
    unset RIPGREP_CONFIG_PATH
    command -v rg >/dev/null && return
    echo "ripgrep (rg) is not installed" >&2
    exit "${1:-4}"
}

# Stops the script with the exit code 4 if the option $1 has no value after it: require_value "$@"
require_value() {
    [[ -z "${2:-}" ]] || return 0
    echo "$1 needs a value" >&2
    exit 4
}

# Changes to the root of the mod $1 and sets PROJECT_DIR to it. A script passes the folder that its link
# is in, so that it works on that mod whatever the current folder is:
#   enter_mod "$(dirname "${BASH_SOURCE[0]}")/.."
# Stops the script with the exit code 4 if that isn't a mod, such as when it was called by its path in
# rimworld-utils. For the message, $2 is another way to name the mod, and $3 the script's folder in a mod
# (default: scripts). Relative paths to the script and to the files it sources don't work afterwards.
enter_mod() {
    # Without -P, cd takes the .. off the path as it is written, so links aren't followed.
    if ! cd -L -- "$1" >/dev/null || [[ ! -f About/About.xml ]]; then
        echo "$PWD isn't a mod (it has no About/About.xml). Call this script through the mod's link: <mod>/${3:-scripts}/$(basename "$0")${2:+, or $2}" >&2
        exit 4
    fi
    # shellcheck disable=SC2034 # used by the scripts that source this file
    PROJECT_DIR="$PWD"
}

# For a script that works on whatever folder is current: asks whether to do $1 there, unless $2 is true.
# Stops the script with the exit code 1 on anything but a yes, which includes having no input.
confirm_current_folder() {
    local answer=""
    [[ "$2" != true ]] || return 0
    echo "This will $1 in $PWD."
    read -r -p "Continue? [y/N] " answer || true
    case "$answer" in
        [yY] | [yY][eE][sS]) return 0 ;;
    esac
    echo "Nothing was done (pass --yes to do it without this question)." >&2
    exit 1
}

# Prints declarations of the named variables that the config file $1 sets, for the caller to eval:
#   VARS="$(config_vars FILE NAME...)"
#   eval "$VARS"
# Prints nothing if there is no such file, and fails with a message if it can't be loaded.
config_vars() (
    config_file=$1
    shift
    [[ -f "$config_file" ]] || exit 0
    set +u
    # shellcheck source=/dev/null
    source "$config_file" || {
        echo "Could not load $config_file" >&2
        exit 1
    }
    for var in "$@"; do
        # The exact declaration, which preserves arrays and quotes.
        if [[ -v "$var" ]]; then
            declare -p "$var"
        fi
    done
)

# Prints the RimWorld version that is used for the mod in folder $1 when none is given:
# RIMWORLD_VERSION from its .vscode/build_config.sh, else 1.7. Fails if the config can't be loaded.
default_rimworld_version() {
    local RIMWORLD_VERSION="" vars
    vars="$(config_vars "$1/.vscode/build_config.sh" RIMWORLD_VERSION)" || return 1
    eval "$vars"
    echo "${RIMWORLD_VERSION:-1.7}"
}

# Prints the RimWorld versions in <supportedVersions> of the About.xml $1, one per line, oldest first. Several can
# be on the same line of the file.
supported_versions() {
    tr '\n' ' ' <"$1" \
        | sed -n 's:.*<supportedVersions>\(.*\)</supportedVersions>.*:\1:p' \
        | sed 's:<li>:\n&:g' \
        | sed -n 's:^<li>\s*\([0-9.]*\)\s*</li>.*:\1:p' \
        | sort -V
}

# Prints the framework of the in-game tests of the mod in folder $1 (DevTools or RimTest), or nothing if
# it has no such project.
detect_test_framework() {
    local csproj
    for csproj in "$1"/Source/*.Tests/*.csproj; do
        [[ -f "$csproj" ]] || continue
        if rg -q 'DevTools\.csproj' "$csproj"; then
            echo DevTools
            return
        elif rg -q 'RimTestRedux\.csproj' "$csproj"; then
            echo RimTest
            return
        fi
    done
}

# Prints the part of the child logs' names that comes from the name of the test plan $1
# (TestProcess.GetLogSuffix in DevTools), in lower case. DevTools refuses a launch with two plans for which
# this is the same.
test_plan_log_name() {
    local log="${1//[^[:alnum:]_.-]/_}"
    echo "${log,,}"
}

# Prints the result of each run in the Test.log $1 of a DevTools launch with several test runs, as
# "<what it ran>\t<result>", such as "unit tests\tPassed" or "test plan Some\tFailed". The result is
# Incomplete if no test matched the run's selection or the game exited during the run. Leaves out runs
# that hadn't started when the game exited. The log of a launch with a single run doesn't say what it
# ran, so for that it prints nothing, unless $2 says it. Prints nothing if there is no such log.
test_run_results() {
    [[ -f "$1" ]] || return 0
    awk -v single="${2:-}" '
        function start(name) {
            run = name
            result = "Incomplete"
            # The jobs of a plan write end lines of their own for their unit tests.
            end = run ~ /^test plan / ? "Test plan finished. Result: " : "Test runner finished. Result: "
        }
        function finish() { if (run != "") print run "\t" result }
        BEGIN { if (single != "") start(single) }
        /^Test run [0-9]+ of [0-9]+: / {
            finish()
            sub(/^[^:]*: /, "")
            sub(/\r$/, "")
            start($0)
        }
        run != "" && index($0, end) == 1 { result = substr($0, length(end) + 1); sub(/\r$/, "", result) }
        END { finish() }
    ' "$1"
}

# How many seconds the logs of a DevTools game may stay the same before run_tests.sh and
# wait_for_test_runner.sh take it to hang, unless --hang-timeout says otherwise. DevTools logs the results
# of a fixture's tests once all of them have ended, so this has to be longer than any fixture takes, with
# its scene.
# shellcheck disable=SC2034 # used by the scripts that source this file
DEFAULT_HANG_TIMEOUT=300

# When the game crashes or hangs in one of several test runs, or before the first, run_tests.sh launches it
# again for the runs that hadn't started. It first copies the logs of the launch that ended to
# earlier-launches/<number>/ in the save data folder, and if a single run is left, writes what that runs,
# "unit tests" or such as "test plan Some", to earlier-launches/last-run. gabs-launch.sh deletes the folder at the next launch that isn't such a repeat.

# Prints test_run_results for these earlier launches of the save data folder $1, oldest first.
earlier_test_run_results() {
    local log
    for log in "$1"/earlier-launches/*/Test.log; do
        test_run_results "$log"
    done
}

# Prints test_run_results for the latest launch of the save data folder $1.
latest_test_run_results() {
    test_run_results "$1/Test.log" "$(cat "$1/earlier-launches/last-run" 2>/dev/null || true)"
}

# The marker file of each release gate → the skill that writes it. bump_check_lib.sh describes them.
declare -A BUMP_CHECK_MARKERS=(
    [.full_suite]=bump-check-full-suite
    [.rimbridge_run]=bump-check-rimbridge
)

# Records an in-game check that found problems, so that the next one checks only what changed since.
# It satisfies no release gate.
BUMP_CHECK_PARTIAL_RIMBRIDGE=.rimbridge_run_partial

# Prints the names of all of these files, one per line. They are in a mod's root.
release_marker_names() {
    printf '%s\n' "${!BUMP_CHECK_MARKERS[@]}" "$BUMP_CHECK_PARTIAL_RIMBRIDGE"
}

# Prints a regular expression that matches exactly these names, for a longer pattern to include.
release_marker_pattern() {
    local names
    names="$(release_marker_names)"
    names="${names//./\\.}"
    echo "(${names//$'\n'/|})"
}
