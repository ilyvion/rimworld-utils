#!/usr/bin/env bash

# This script builds a RimWorld mod and copies the necessary files to the target directory.
# Run it from the project folder as scripts/build.sh, through the project's scripts symlink to
# rimworld-utils/scripts. Meant to be used with the tasks.json file from this repository.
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
# - SKIP_MOD_FOLDER_REMOVAL: If set to true, the target mod folder is not emptied before copying (optional, default false)
#
# Read from the environment only, not from the config file:
# - OBJ_DIR: Folder, relative to each project, that holds intermediate output as <OBJ_DIR>/<version>
#   (optional, default: obj/<version>, from Common.props). Agents use obj/agent, so they never share
#   a folder with an IDE; a path under obj/ is already excluded from git and from compilation.
# - REBUILD: If set to true, every project of the mod is recompiled, so warnings in unchanged code
#   are reported again.
# - REFS_DIR: Folder other mods' reference assemblies resolve from (optional, default: .deps/refs).
# - INSTALL_LOCK_FD: Set by gabs-launch.sh: its open file descriptor for the install lock,
#   Mods/.install-lock, which stays locked after this script exits, until that launcher closes it.
#
# Installing into a Mods folder waits for the install lock, which another mod's build.sh holds while
# it installs, and its gabs-launch.sh until the game has started.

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

# Build the project. The build servers it leaves running must not inherit the install lock.
if [[ -n "${INSTALL_LOCK_FD:-}" ]]; then
    dotnet() { command dotnet "$@" {INSTALL_LOCK_FD}>&-; }
fi
dotnet build --configuration "$CONFIGURATION" \
    --property "RimWorldVersion=$RIMWORLD_VERSION" \
    "${OBJ_DIR_PROPERTY[@]}" \
    "$MOD_NAME.sln"

# Installing changes the Mods folder that every game loads from, so it waits while another mod is
# being installed or its game is starting. The lock file holds the name of the mod that has the lock.
CLEANUP_ROOT="$(dirname "$TARGET")"
if [[ "$(basename "$CLEANUP_ROOT")" == Mods ]]; then
    if [[ -z "${INSTALL_LOCK_FD:-}" ]]; then
        mkdir -p "$CLEANUP_ROOT"
        exec {INSTALL_LOCK_FD}>>"$CLEANUP_ROOT/.install-lock"
    fi
    if ! flock --nonblock "$INSTALL_LOCK_FD"; then
        echo "Waiting for $(cat "$CLEANUP_ROOT/.install-lock"), which is being installed or started"
        flock "$INSTALL_LOCK_FD"
    fi
    echo "$MOD_NAME on RimWorld $RIMWORLD_VERSION ($PWD)" >"$CLEANUP_ROOT/.install-lock"
fi

# remove mod folder
case "${SKIP_MOD_FOLDER_REMOVAL,,}" in
    true|1|yes|on)
        echo "Skipping mod folder removal because SKIP_MOD_FOLDER_REMOVAL is set to true."
        ;;
    *)
        mkdir -p "$TARGET"
        find "$TARGET" -mindepth 1 -delete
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
EXTRA_RW_VERSION_FILES="EXTRA_RW_${RIMWORLD_VERSION//./_}_FILES"
EXTRA_RW_VERSION_FILES_REF="${EXTRA_RW_VERSION_FILES}[@]"
for file in "${!EXTRA_RW_VERSION_FILES_REF}"; do
    if [[ -e "$file" ]]; then
        dest="$(dirname "$TARGET/$file")"
        mkdir -p "$dest"
        maybe_copy "$file" "$dest"
    else
        echo "Warning: Extra RW version ${RIMWORLD_VERSION} file '$file' from '${EXTRA_RW_VERSION_FILES}' does not exist, skipping."
    fi
done

find About -type f | sort | while IFS= read -r file; do
    [[ -e "$TARGET/$file" ]] || echo "Not installed, since EXTRA_FILES doesn't name it: $file"
done

# EXTRA_FILES folders such as Integrations hold every version's test assemblies, but DevTools.dll is
# only installed for the version being built. The search is relative to the mod folder so that a
# version number in $TARGET itself can't match.
(cd "$TARGET" && find . -name '*.Tests.dll' -not -path "*/$RIMWORLD_VERSION/*" -delete)

find "$TARGET" -iname '*.dll' -exec touch {}.hotswap \;
