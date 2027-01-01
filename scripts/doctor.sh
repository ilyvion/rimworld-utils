#!/usr/bin/env bash
# Lists the programs, game copies and checkouts that the scripts and skills need and this computer doesn't
# have, with what needs each and how to get it, and the mods next to rimworld-utils whose CLAUDE.md doesn't
# lead to CLAUDE.shared.md, or whose entry in GABS's config is missing or outdated. It checks the computer, not
# a mod, so it can be called from anywhere, and it changes nothing.
#
# Usage: scripts/doctor.sh
#
# What building and testing any mod needs is listed apart from what only some tasks need. The linters aren't
# checked, since uvx downloads them. Whether gh is logged in is checked by contacting GitHub.
#
# Environment:
#   STEAM_COMMON      the Steam install's steamapps/common folder (default: the Flatpak Steam's)
#   HARMONY_MOD_DIR   the Harmony mod's folder (default: the one in that Steam install's Workshop content)
#   STEAMDOWN_DIR     the steamdown checkout (default: the one steam_markup.sh uses)
#   CONTAINER_ENGINE  the container engine for run_unit_tests.sh (default: podman or docker)
#
# Exit codes:
#   0  nothing that every mod needs is missing; something that only some tasks need may be
#   1  something that every mod needs is missing
#   4  usage error
#
# Tests: scripts/doctor-tests/test_doctor.py

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -uo pipefail

SCRIPT="${BASH_SOURCE[0]}"
case "${1:-}" in
    "") ;;
    -h | --help)
        sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "$SCRIPT"
        exit 0
        ;;
    *)
        echo "Unknown argument: $1" >&2
        exit 4
        ;;
esac

utils="$(cd "$(dirname "$(readlink -f "$SCRIPT")")/.." && pwd)"
steam_common="${STEAM_COMMON:-}"
# shellcheck source=scripts/launch_lib.sh
source "$utils/scripts/launch_lib.sh"
STEAM_COMMON="$steam_common"
set_steam_common
harmony_mod="${HARMONY_MOD_DIR:-$(dirname "$STEAM_COMMON")/workshop/content/294100/2009463077}"
steamdown="${STEAMDOWN_DIR:-$utils/../../steamdown}"
checkouts="$(dirname "$utils")"

checked=0
missing_always=()
missing_sometimes=()

# check always|sometimes <name> <what needs it> <how to get it> <command that succeeds if it is there>...
check() {
    local when=$1 entry
    checked=$((checked + 1))
    if "${@:5}" >/dev/null 2>&1 </dev/null; then
        return
    fi
    entry="  $2"$'\n'"      Needed for: $3"$'\n'"      To get it: $4"
    if [[ "$when" == always ]]; then
        missing_always+=("$entry")
    else
        missing_sometimes+=("$entry")
    fi
}

has() {
    local command
    for command in "$@"; do
        command -v "$command" || return 1
    done
}

# Whether the programs exist where gabs-launch.sh runs them.
host_has() {
    if ! has flatpak-spawn; then
        has "$@"
        return
    fi
    # shellcheck disable=SC2016 # expanded by the host's shell
    flatpak-spawn --host bash -c 'for command in "$@"; do command -v "$command" || exit 1; done' bash "$@"
}

# The scripts use it themselves, and gabs-launch.sh also on the host.
has_rg() {
    has rg && host_has rg
}

# In rimworld-utils, dotnet fails without an SDK that suits its global.json.
has_dotnet_sdk() (
    cd "$utils" && dotnet --version
)

has_container_engine() {
    if [[ -n "${CONTAINER_ENGINE:-}" ]]; then
        has "$CONTAINER_ENGINE"
    else
        has podman || has docker
    fi
}

# Whether git has a key to sign with. Doesn't sign, which could ask for a passphrase.
can_sign() {
    local format key
    format="$(git config gpg.format)"
    key="$(git config user.signingkey)"
    case "${format:-openpgp}" in
        openpgp)
            "$(git config gpg.program || echo gpg)" --batch --list-secret-keys "${key:-$(git config user.email)}"
            ;;
        *) [[ -n "$key" ]] || git config gpg.ssh.defaultKeyCommand ;;
    esac
}

# In subshells, since find_game sets variables that its next call would use.
has_game() (
    find_game "$1"
)
has_steam_runtime() (
    # Set also when the game itself isn't found.
    find_game "$1"
    [[ -e "$RUNTIME_ENTRY_POINT" && ( ${#RUNTIME_LAYER[@]} -eq 0 || -e "${RUNTIME_LAYER[0]}" ) ]]
)

# Whether the installed csharpier has the version that the formatting is checked with.
has_csharpier() {
    [[ "$(csharpier --version)" == "$csharpier" ]]
}

gh_logged_in() {
    local options=(--active --hostname github.com)
    # Versions of gh with this option otherwise replace an expiring login.
    if [[ "$(gh auth status --help)" == *--no-refresh* ]]; then
        options+=(--no-refresh)
    fi
    gh auth status "${options[@]}"
}

# Whether a mod's CLAUDE.md neither links to or imports the instructions for rimworld-utils itself, nor is a
# broken link.
has_mod_instructions() {
    if [[ -L "$1" ]]; then
        [[ -e "$1" && ! "$1" -ef "$utils/CLAUDE.md" ]]
    else
        [[ "$(<"$1")" != *"@../rimworld-utils/CLAUDE.md"* ]]
    fi
}

package="with the system's package manager"
csharpier="$(sed -n 's/^CSHARPIER=csharpier@//p' "$utils/scripts/build_all.sh")"

check always git "everything" "$package" has git
check always ".NET SDK" "building and testing" \
    "https://dotnet.microsoft.com/download, a version that suits $utils/global.json" has_dotnet_sdk
check always python3 "building, launching the game, the changelog scripts" "$package" has python3
check always "rg (ripgrep)" "most scripts, searches by agents" "$package" has_rg
check always "flock (util-linux)" "building or installing a mod, launching the game" "$package" has flock
check always flatpak-spawn "run_tests.sh, smoke.sh, live game sessions" "$package" has flatpak-spawn
check always "flatpak, pgrep and pkill (procps)" "launching and stopping the game" "$package" \
    host_has flatpak pgrep pkill
check always "Steam as a Flatpak" "launching the game" \
    "flatpak install flathub com.valvesoftware.Steam" flatpak info com.valvesoftware.Steam
check always "RimWorld 1.7" "installing and testing mods" "install RimWorld in Steam" has_game 1.7
check always "Steam Linux Runtime 4.0" "launching RimWorld 1.7" \
    "install it in Steam, where it is listed under Tools" has_steam_runtime 1.7
check always "the Harmony mod" "running mods in the game, check_harmony.sh, run_on_game_runtime.sh, run_unit_tests.sh" \
    "subscribe to https://steamcommunity.com/sharedfiles/filedetails/?id=2009463077" test -d "$harmony_mod"
check always "the DevTools checkout" "building mods with in-game tests, check_testkit.sh, run_devtools_tests.sh" \
    "clone https://github.com/ilyvion/SmashPhil-DevTools to $checkouts/Third-Party/DevTools" \
    test -f "$checkouts/Third-Party/DevTools/DevTools/DevTools.csproj"

check sometimes "the ilyvion.Laboratory checkout" "mods that use the Laboratory, check_testkit.sh" \
    "clone it to $checkouts/ilyvion.Laboratory" \
    test -f "$checkouts/ilyvion.Laboratory/Source/ilyvion.Laboratory/ilyvion.Laboratory.csproj"
check sometimes "csharpier $csharpier" "formatting single files, build_all.sh --format without a network connection" \
    "dotnet tool install --global csharpier --version $csharpier --allow-downgrade" has_csharpier
old_versions="$(sed -n 's/^VERSIONS = \[\(.*\)\]$/\1/p' "$utils/scripts/setup_games.py" | tr -d '",')"
version_missing=false
for version in $old_versions; do
    check sometimes "RimWorld $version" "launching RimWorld $version, such as with smoke.sh" \
        "run $utils/scripts/setup_games.py $version in a terminal" has_game "$version"
    has_game "$version" >/dev/null 2>&1 || version_missing=true
done
if $version_missing; then
    loader="$(sed -n 's/^LOADER = Path("\(.*\)")$/\1/p' "$utils/scripts/setup_games.py")"
    check sometimes "$loader (32-bit glibc)" "setup_games.py, whose SteamCMD is a 32-bit program" \
        "install glibc.i686 (Fedora) or libc6:i386 (Debian, Ubuntu)" test -e "$loader"
fi
check sometimes "Steam Linux Runtime 1.0 and 2.0" "launching RimWorld 1.6 and earlier" \
    "open steam://install/1070560 and steam://install/1391110" has_steam_runtime 1.6
check sometimes gamescope "test and smoke runs of RimWorld 1.6 and earlier without a visible window" \
    "$package" host_has gamescope
check sometimes "podman or docker" "run_unit_tests.sh for RimWorld 1.6 and earlier" "$package" \
    has_container_engine
check sometimes refasmer "generate_refs.sh and check_refs.sh, for mods that build against other mods" \
    "dotnet tool install --global JetBrains.Refasmer.CliTool" has refasmer
check sometimes jq "check_harmony.sh, release_preflight.sh, run_on_game_runtime.sh, run_unit_tests.sh, fetch-description.sh, doctor.sh's check of the MCP servers" \
    "$package" has jq
check sometimes curl "check_harmony.sh, fetch-description.sh" "$package" has curl
check sometimes "uv and uvx" "release_preflight.sh, steam_workshop_update.py, html_to_steam.py, test_tools.sh lint and scripts" \
    "https://docs.astral.sh/uv/" has uv uvx
check sometimes "a key that git can sign with" "bump_version.sh, which signs the release's tag" \
    "set user.signingkey with git config, and have its secret key" can_sign
check sometimes node "steam_markup.sh, steam_changelog_check.sh" "https://nodejs.org" has node
check sometimes "the steamdown checkout" "steam_markup.sh, steam_changelog_check.sh" \
    "clone https://github.com/ilyvion/steamdown to $steamdown" \
    git -C "$steamdown" rev-parse --verify -q origin/main
check sometimes "the report scripts in ~/.claude" "the move-to-mods skill, other skills that write reports" \
    "clone https://github.com/ilyvion/dot-claude to $HOME/.claude" \
    test -f "$HOME/.claude/scripts/report/report.py"
check sometimes "gh (GitHub CLI)" "the setup-github-repo and release-mod skills, work on GitHub issues" "$package" has gh
if has gh >/dev/null; then
    check sometimes "a login to GitHub in gh" "the setup-github-repo and release-mod skills, work on GitHub issues" \
        "gh auth login; 'gh auth status' says what is wrong, such as no network connection" gh_logged_in
fi
check sometimes "magick (ImageMagick)" "cropping screenshots in live game checks" "$package" has magick
check sometimes ssh-keygen "test_tools.sh scripts" "$package" has ssh-keygen
check sometimes "PyYAML for python3" "test_tools.sh scripts" "$package" python3 -c "import yaml"

# The programs that .mcp.json starts. Servers with a URL have none.
if has jq >/dev/null; then
    while IFS=$'\t' read -r server program; do
        case "$server" in
            gabs) needed_for="live game sessions by agents" source="https://github.com/pardeike/GABS" ;;
            decompiler)
                needed_for="looking up the game's code by agents"
                source="https://github.com/pardeike/DecompilerServer"
                ;;
            *) needed_for="agents' $server tools" source="its website" ;;
        esac
        check sometimes "the $server MCP server" "$needed_for" \
            "from $source, as $program, the path in $utils/.mcp.json" has "$program"
    done < <(jq -r '.mcpServers | to_entries[] | select(.value.command) | [.key, .value.command] | @tsv' \
        "$utils/.mcp.json")
fi

for instructions in "$checkouts"/*/CLAUDE.md; do
    if [[ "$instructions" == "$utils/CLAUDE.md" || ! ( -e "$instructions" || -L "$instructions" ) ]]; then
        continue
    fi
    if [[ -L "$instructions" ]]; then
        correction="ln -sfn ../rimworld-utils/CLAUDE.shared.md $instructions"
    else
        correction="import @../rimworld-utils/CLAUDE.shared.md in it instead of @../rimworld-utils/CLAUDE.md"
    fi
    check sometimes "the shared instructions in ${instructions#"$checkouts/"}" \
        "work on that mod by agents" "$correction" has_mod_instructions "$instructions"
done

# Without a config, GABS isn't in use on this computer.
if [[ -e "$HOME/.gabs/config.json" ]]; then
    for entry in "$checkouts"/*/scripts/gabs_entry.py; do
        mod="${entry%/scripts/gabs_entry.py}"
        if [[ ! -f "$mod/About/About.xml" || ! "$entry" -ef "$utils/scripts/gabs_entry.py" ]]; then
            continue
        fi
        check sometimes "an up-to-date GABS entry for ${mod##*/}" "live game sessions of that mod by agents" \
            "$entry --apply, which shows what it changes without --apply" "$entry"
    done
fi

if [[ ${#missing_always[@]} -gt 0 ]]; then
    echo "Missing, and needed for every mod:"
    printf '%s\n' "${missing_always[@]}"
fi
if [[ ${#missing_sometimes[@]} -gt 0 ]]; then
    echo "Missing, and needed only for some tasks:"
    printf '%s\n' "${missing_sometimes[@]}"
fi
echo "$checked checked, $((${#missing_always[@]} + ${#missing_sometimes[@]})) missing."
if ! pgrep -x steam >/dev/null 2>&1; then
    echo "Steam isn't running. It has to be when a game is launched."
fi
[[ ${#missing_always[@]} -eq 0 ]]
exit
}
