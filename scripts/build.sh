#!/usr/bin/env bash

# This script builds a RimWorld mod and copies the necessary files to the target directory.
# Run it from the project folder as scripts/build.sh, through the project's scripts symlink to
# rimworld-utils/scripts. Meant to be used with the tasks.json file from this repository.
#
# Usage: build.sh [--if-outdated | --dependencies] [version]
# - --if-outdated: Do nothing if the version is installed and was built from the mod's current source.
# - --dependencies: Install only the user's own mods that this one depends on.
#
# With the mod, it installs the user's other mods (own_mods.py) that this one depends on, or that the
# save folder's ModsConfig.xml or the launched test plan lists, for the same version. Those that are
# already installed from their current source are left alone. A build fails if one the mod depends on
# can't be installed; for a listed one it prints a line that starts with "Warning: Could not install".
#
# .install-state in the installed mod holds a fingerprint of the source each version was built from.
# Installing one version keeps the others that were built from the current source and deletes the rest,
# so an installed version is never older than the mod's shared files.
#
# Configuration is loaded from .vscode/build_config.sh.
# The script expects the following variables to be set:
# - MOD_NAME: Name of the mod (required)
# - CONFIGURATION: Build configuration (optional, default: Debug)
# - TARGET: Mod folder to install into (optional, default: Mods/$MOD_NAME in the Flatpak Steam RimWorld install)
# - RIMWORLD_VERSION: Version of RimWorld (optional, default: 1.7; the first command line argument, when given, takes precedence)
# - EXTRA_FILES: Array of additional files to copy (optional, default: empty). Of About/, only About.xml,
#   Preview.png, PublishedFileId.txt and ModIcon.png are copied unless other files are named here.
# - EXTRA_RW_<major>_<minor>_FILES (e.g. EXTRA_RW_1_7_FILES): Array of additional files to copy when building that version (optional, default: empty)
# - SKIP_BUILD: If set to true, the build step is skipped (optional, default false)
# - SKIP_MOD_FOLDER_REMOVAL: If set to true, nothing in the target mod folder is deleted before copying (optional, default false)
#
# Read from the environment only, not from the config file:
# - OBJ_DIR: Folder, relative to each project, that holds intermediate output as <OBJ_DIR>/<version>
#   (optional, default: obj/<version>, from Common.props). Agents use obj/agent, so they never share
#   a folder with an IDE; a path under obj/ is already excluded from git and from compilation.
# - REBUILD: If set to true, every project of the mod is recompiled.
# - REFS_DIR: Folder other mods' reference assemblies resolve from (optional, default: .deps/refs).
# - SKIP_LISTED_MODS: If set to true, only mods that this one depends on are installed with it.
# - SMOKE_SAVE_DIR: Save folder of a smoke run, used in place of .savedatafolder/<version>.
# - TEST_PLAN: Name of the DevTools test plan that is about to be launched.
# - SKIP_PSEUDO_LANGUAGE: If set to true, the pseudo-language isn't installed even if the save folder's
#   Prefs.xml selects it (see lang_pseudo.sh).
# - INSTALL_LOCK_FD: Set by gabs-launch.sh: its open file descriptor for the install lock,
#   Mods/.install-lock, which stays locked after this script exits, until that launcher closes it.
#
# Compiling waits until no other script is compiling a mod (build_lock_lib.sh).
#
# Installing into a Mods folder waits for the install lock, which another mod's build.sh holds while
# it installs, and its gabs-launch.sh until the game has started. The other mods are checked and
# installed under the same lock, so no other build can replace them before this mod's game starts.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

maybe_copy() {
    local src=$1
    local dst=$2

    if [[ ! -e $src ]]; then
        echo "No '$src'; skipping." >&2
        return 0  # not an error, just skip
    fi

    cp -R --preserve=timestamps "$src" "$dst"
}

get_script_path() {
    local SOURCE="${BASH_SOURCE[0]}"
    while [ -h "$SOURCE" ]; do # resolve symlink
        local DIR
        DIR="$(cd -P "$(dirname "$SOURCE")" >/dev/null 2>&1 && pwd)"
        SOURCE="$(readlink "$SOURCE")"
        [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE" # relative symlink
    done
    local DIR
    DIR="$(cd -P "$(dirname "$SOURCE")" >/dev/null 2>&1 && pwd)"
    echo "$DIR/$(basename "$SOURCE")"
}

MODE=build
case "${1:-}" in
    --if-outdated | --dependencies) MODE="${1#--}"; shift ;;
    -*)
        echo "Unknown option: $1" >&2
        exit 2
        ;;
esac

PROJECT_DIR="$(pwd -P)"
UTILS_DIR="$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")"
# shellcheck source=build_lock_lib.sh
source "$UTILS_DIR/scripts/build_lock_lib.sh"

# Lists the content of a repository's working tree, committed or not, or only of the given paths in it.
tree_content() (
    cd "$1" || exit 1
    shift
    dir="$(mktemp -d)" || exit 1
    trap 'rm -rf "$dir"' EXIT
    # With a copy of the index, git reads only the files that changed.
    cp "$(git rev-parse --git-path index)" "$dir/index" || exit 1
    export GIT_INDEX_FILE="$dir/index"
    git add -A -- "${@:-.}" && tree="$(git write-tree)" && git ls-tree -r "$tree" -- "$@"
)

# A fingerprint of everything the installed files are made from: the mod's source and the shared build
# files, but not notes, release check markers or .savedatafolder. Prints nothing if the mod isn't a
# git repository.
source_fingerprint() {
    local mod shared
    [[ -e .git ]] || return 0
    mod="$(tree_content . 2>/dev/null)" || return 0
    shared="$(tree_content "$UTILS_DIR" Common.props Common.targets AssetPackBaker \
        LaboratoryVersionAnalyzer LanguageDataGenerator TaggedUnions scripts/build.sh 2>/dev/null)" || return 0
    {
        echo "$CONFIGURATION"
        echo "$shared"
        grep -vP '\t(\.savedatafolder/|\.claude/|\.full_suite$|\.rimbridge_run|(?!CHANGELOG\.md$|README\.md$)[^/]*\.md$)' <<<"$mod"
    } | sha1sum | cut -c1-40
}

# Load configuration
CONFIG_FILE="./.vscode/build_config.sh"

# Define allowed variables
ALLOWED_VARS=(
    CONFIGURATION MOD_NAME TARGET RIMWORLD_VERSION SKIP_BUILD SKIP_MOD_FOLDER_REMOVAL EXTRA_FILES
    EXTRA_RW_1_7_FILES EXTRA_RW_1_6_FILES EXTRA_RW_1_5_FILES EXTRA_RW_1_4_FILES EXTRA_RW_1_3_FILES
)

# Source config in a subshell so it doesn't pollute our environment
if [[ -f "$CONFIG_FILE" ]]; then
    VARS=$(
        (
            set +u
            # shellcheck source=/dev/null
            source "$CONFIG_FILE" || exit 1
            for var in "${ALLOWED_VARS[@]}"; do
                if [[ -v "$var" ]]; then
                    # Dump the exact declaration (preserves arrays, scalars, quotes)
                    declare -p "$var"
                fi
            done
        )
    )
    eval "$VARS"
else
    echo "Config file not found: $CONFIG_FILE" >&2
    exit 1
fi

# Ensure required variables are set or given default values
CONFIGURATION="${CONFIGURATION:-Debug}"
: "${MOD_NAME:?MOD_NAME is not set}"
TARGET="${TARGET:-$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/RimWorld/Mods/$MOD_NAME}"
RIMWORLD_VERSION="${1:-${RIMWORLD_VERSION:-1.7}}"
SKIP_BUILD="${SKIP_BUILD:-false}"
SKIP_MOD_FOLDER_REMOVAL="${SKIP_MOD_FOLDER_REMOVAL:-false}"

case "${SKIP_BUILD,,}" in
    true|1|yes|on)
        echo "Skipping build because SKIP_BUILD is set to true."
        exit 0
        ;;
esac

CLEANUP_ROOT="$(dirname "$TARGET")"
STATE_FILE="$TARGET/.install-state"
# Taken before the build, so a change made during it counts as not installed.
FINGERPRINT="$(source_fingerprint)"

# Whether version $1 is installed and was built from the current source.
is_current() {
    [[ -n "$FINGERPRINT" && -d "$TARGET/$1" ]] \
        && grep -qxF -- "$1 $FINGERPRINT" "$STATE_FILE" 2>/dev/null
}

# Waits until no other mod is being installed or started. The lock file holds the name of the mod that
# has the lock. A folder that isn't named Mods isn't the game's and has no lock.
take_install_lock() {
    [[ "$(basename "$CLEANUP_ROOT")" == Mods ]] || return 0
    if [[ -z "${INSTALL_LOCK_FD:-}" ]]; then
        mkdir -p "$CLEANUP_ROOT"
        exec {INSTALL_LOCK_FD}>>"$CLEANUP_ROOT/.install-lock"
    fi
    if ! flock --nonblock "$INSTALL_LOCK_FD"; then
        echo "Waiting for $(cat "$CLEANUP_ROOT/.install-lock"), which is being installed or started"
        flock "$INSTALL_LOCK_FD"
    fi
    echo "$MOD_NAME on RimWorld $RIMWORLD_VERSION ($PWD)" >"$CLEANUP_ROOT/.install-lock"
}

# Installs the user's other mods that this one is used with, unless they are up to date. Needs the
# install lock.
install_own_mods() {
    [[ "$(basename "$CLEANUP_ROOT")" == Mods ]] || return 0
    local args=(. "$RIMWORLD_VERSION") mods kind folder
    if [[ "$MODE" == build && "${SKIP_LISTED_MODS:-false}" != true ]]; then
        args+=(--mod-list "${SMOKE_SAVE_DIR:-.savedatafolder/$RIMWORLD_VERSION}/Config/ModsConfig.xml")
        [[ -z "${TEST_PLAN:-}" ]] || args+=(--plan "$TEST_PLAN")
    fi
    mods="$(python3 "$UTILS_DIR/scripts/own_mods.py" "${args[@]}")"
    while IFS=$'\t' read -r kind folder; do
        # A mod whose install led to this one is skipped.
        [[ -n "$folder" && ":${INSTALLING_MODS:-}:" != *":$folder:"* ]] || continue
        # This mod's own settings are left out; OBJ_DIR and the lock are shared.
        if ! (
            export INSTALL_LOCK_FD INSTALLING_MODS="${INSTALLING_MODS:-}:$PROJECT_DIR"
            cd "$folder" && env -u CONFIGURATION -u MOD_NAME -u TARGET -u SKIP_BUILD \
                -u SKIP_MOD_FOLDER_REMOVAL -u REBUILD -u REFS_DIR -u RimWorldSteamWorkshopFolderPath \
                scripts/build.sh --if-outdated "$RIMWORLD_VERSION" </dev/null
        ); then
            if [[ "$kind" == needed ]]; then
                echo "$MOD_NAME needs $folder, which could not be installed for RimWorld $RIMWORLD_VERSION." >&2
                return 1
            fi
            echo "Warning: Could not install $folder for RimWorld $RIMWORLD_VERSION; its installed copy is missing or outdated."
        fi
    done <<<"$mods"
}

if [[ "$MODE" != build ]]; then
    # Also when this mod is up to date, one it depends on may not be.
    take_install_lock
    install_own_mods
    if [[ "$MODE" == dependencies ]] || is_current "$RIMWORLD_VERSION"; then
        exit 0
    fi
    echo "Installing $MOD_NAME for RimWorld $RIMWORLD_VERSION: no installed copy matches its source"
fi

mkdir -p ".savedatafolder/$RIMWORLD_VERSION"

if [[ -n "${REFS_DIR:-}" ]]; then
    RimWorldSteamWorkshopFolderPath="$REFS_DIR"
    export RimWorldSteamWorkshopFolderPath
elif [[ -e ".deps" ]]; then
    RimWorldSteamWorkshopFolderPath="$(pwd)/.deps/refs"
    export RimWorldSteamWorkshopFolderPath
fi

OBJ_DIR_PROPERTY=()
if [[ -n "${OBJ_DIR:-}" ]]; then
    OBJ_DIR_PROPERTY=(--property "BaseIntermediateOutputPath=$OBJ_DIR/$RIMWORLD_VERSION/")
fi

# The build servers that dotnet leaves running must not inherit the install lock.
if [[ -n "${INSTALL_LOCK_FD:-}" ]]; then
    dotnet() { command dotnet "$@" {INSTALL_LOCK_FD}>&-; }
fi

build_solution() {
    # Deleting the intermediate assemblies makes their projects recompile. MSBuild's Rebuild target is not
    # used: its Clean step deletes shared outputs such as <version>/Assemblies/DevTools.dll while other
    # projects in the same build are compiling against them.
    REBUILD="${REBUILD:-false}"
    case "${REBUILD,,}" in
        true|1|yes|on)
            find . -path "*/${OBJ_DIR:-obj}/$RIMWORLD_VERSION/$CONFIGURATION/*" -name '*.dll' \
                ! -path '*/PublicizedAssemblies/*' ! -path './.git/*' -print -delete
            ;;
    esac
    dotnet build --configuration "$CONFIGURATION" \
        --property "RimWorldVersion=$RIMWORLD_VERSION" \
        "${OBJ_DIR_PROPERTY[@]}" \
        "$MOD_NAME.sln"
}
with_build_lock build_solution

# Installing changes the Mods folder that every game loads from. The other mods come first: each
# install deletes every mod's test assemblies, and this mod has to keep its own.
if [[ "$MODE" == build ]]; then
    take_install_lock
    install_own_mods
fi
# Again, since the other mods' installs put their names in the lock file.
take_install_lock

# Other versions whose installed files stay, and their lines for .install-state.
KEPT_VERSIONS=()
KEPT_STATE=""
if [[ -f "$STATE_FILE" ]]; then
    KEPT_STATE="$(grep -v "^${RIMWORLD_VERSION//./\\.} " "$STATE_FILE" || true)"
fi
rm -f "$STATE_FILE"

# remove what is outdated from the mod folder
case "${SKIP_MOD_FOLDER_REMOVAL,,}" in
    true|1|yes|on)
        echo "Skipping mod folder removal because SKIP_MOD_FOLDER_REMOVAL is set to true."
        ;;
    *)
        mkdir -p "$TARGET"
        if [[ -n "$FINGERPRINT" ]]; then
            KEPT_STATE="$(grep -F -- " $FINGERPRINT" <<<"$KEPT_STATE" || true)"
        else
            KEPT_STATE=""
        fi
        KEEP=()
        while read -r version _; do
            [[ -n "$version" && -d "$TARGET/$version" ]] || continue
            KEPT_VERSIONS+=("$version")
            KEEP+=(! -name "$version")
        done <<<"$KEPT_STATE"
        find "$TARGET" -mindepth 1 -maxdepth 1 "${KEEP[@]}" -exec rm -rf -- {} +
        ;;
esac

# The game uses the first DevTools.dll it finds in the active mods, so only the copy this build
# installs is kept. Test assemblies break game startup when DevTools.dll is missing, so every mod's
# are deleted with it. A parent folder not named Mods isn't the game's, and only $TARGET is cleaned.
mkdir -p "$TARGET"
[[ "$(basename "$CLEANUP_ROOT")" == Mods ]] || CLEANUP_ROOT="$TARGET"
find "$CLEANUP_ROOT" \( -name 'DevTools.dll' -o -name 'DevTools.dll.hotswap' \
    -o -name '*.Tests.dll' -o -name '*.Tests.dll.hotswap' \) -delete

# copy mod files
cp -R --preserve=timestamps "$RIMWORLD_VERSION" "$TARGET"
maybe_copy Common "$TARGET"
ABOUT_FILES=(About/About.xml About/Preview.png About/PublishedFileId.txt About/ModIcon.png)
mkdir -p "$TARGET/About"
for file in "${ABOUT_FILES[@]}"; do
    maybe_copy "$file" "$TARGET/About"
done
maybe_copy CHANGELOG.md "$TARGET"
maybe_copy LICENSE "$TARGET"
maybe_copy README.md "$TARGET"
maybe_copy LoadFolders.xml "$TARGET"
for file in "${EXTRA_FILES[@]}"; do
    if [[ -e "$file" ]]; then
        dest="$(dirname "$TARGET/$file")"
        mkdir -p "$dest"
        maybe_copy "$file" "$dest"
    else
        echo "Warning: Extra file '$file' from 'EXTRA_FILES' does not exist, skipping."
    fi
done
for version in "$RIMWORLD_VERSION" "${KEPT_VERSIONS[@]}"; do
    EXTRA_RW_VERSION_FILES="EXTRA_RW_${version//./_}_FILES"
    EXTRA_RW_VERSION_FILES_REF="${EXTRA_RW_VERSION_FILES}[@]"
    for file in "${!EXTRA_RW_VERSION_FILES_REF}"; do
        if [[ -e "$file" ]]; then
            dest="$(dirname "$TARGET/$file")"
            mkdir -p "$dest"
            maybe_copy "$file" "$dest"
        else
            echo "Warning: Extra RW version ${version} file '$file' from '${EXTRA_RW_VERSION_FILES}' does not exist, skipping."
        fi
    done
done

find About -type f | sort | while IFS= read -r file; do
    [[ -e "$TARGET/$file" ]] || echo "Not installed, since EXTRA_FILES doesn't name it: $file"
done

# EXTRA_FILES folders such as Integrations hold every version's test assemblies, but DevTools.dll is
# only installed for the version being built. The search is relative to the mod folder so that a
# version number in $TARGET itself can't match.
(cd "$TARGET" && find . -name '*.Tests.dll' -not -path "*/$RIMWORLD_VERSION/*" -delete)

find "$TARGET" -iname '*.dll' -exec touch {}.hotswap \;

# The pseudo-language is only for looking at the game, so it is made here and not in the repository.
find "$TARGET" -path '*/Languages/Pseudo' -prune -exec rm -rf -- {} +
if [[ "${SKIP_PSEUDO_LANGUAGE:-false}" != true ]] \
    && grep -qs '<langFolderName>Pseudo</langFolderName>' ".savedatafolder/$RIMWORLD_VERSION/Config/Prefs.xml"; then
    echo "Adding the pseudo-language, which scripts/lang_pseudo.sh has switched on"
    python3 "$UTILS_DIR/scripts/pseudo_language.py" "$TARGET" \
        || echo "Warning: The pseudo-language is incomplete."
fi

# Written last, so an install that was cut short counts as outdated.
{
    [[ -z "$KEPT_STATE" ]] || echo "$KEPT_STATE"
    [[ -z "$FINGERPRINT" ]] || echo "$RIMWORLD_VERSION $FINGERPRINT"
} >"$STATE_FILE"
exit
}
