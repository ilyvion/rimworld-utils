# shellcheck shell=bash disable=SC2034 # The scripts that source this file use the variables.
#
# Every variable that the scripts read from a mod's .vscode/build_config.sh. The file is Bash, and what it
# sets wins over the environment. Only MOD_NAME is required; the commented-out lines show the defaults, or
# an example where there is no default.
#
# Tests: scripts/build-tests/test_build_config_example.py

# The name of the .slnx or .sln file, of the main project (Source/<name>/<name>.csproj) and of the installed folder.
MOD_NAME="MyNewMod"

# --- What build.sh installs ---

# Files and folders to install besides About.xml, Preview.png, PublishedFileId.txt and ModIcon.png in About/,
# and Common/, the version's folder, CHANGELOG.md, LICENSE, README.md and LoadFolders.xml. Releases don't
# read this: name what they should have in the workflows' extra_files and license_files.
#EXTRA_FILES=(
#    "LICENSE.Apache-2.0"
#    "LICENSE.MIT"
#    "Integrations"
#    "TestPlans"
#)

# The same, but only for one RimWorld version.
#EXTRA_RW_1_7_FILES=("Odyssey")
#EXTRA_RW_1_6_FILES=("Odyssey")
#EXTRA_RW_1_5_FILES=()
#EXTRA_RW_1_4_FILES=()
#EXTRA_RW_1_3_FILES=()

# The folder to install the mod into. build.sh deletes what is outdated in it.
#TARGET="$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/RimWorld/Mods/$MOD_NAME"

# Don't delete anything from TARGET.
#SKIP_MOD_FOLDER_REMOVAL=false

# --- How it builds ---

# The version to build, launch and test when a script isn't given one. For a mod that doesn't support 1.7.
#RIMWORLD_VERSION="1.7"

# hot-reload.sh needs Debug, and a Release build has no in-game tests.
#CONFIGURATION="Debug"

# Make build.sh do nothing: it neither builds nor installs.
#SKIP_BUILD=false

# --- Where the game is ---

# The steamapps/common folder of the Steam install that has the game. build.sh doesn't read it, so set TARGET
# too.
#STEAM_COMMON="$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"

# The folder with the versions that Steam doesn't have installed, each in <version>/RimWorld. The default is
# Games in rimworld-utils.
#GAMES_DIR="$HOME/RimWorldVersions"

# The game to launch, whichever version is asked for. By default it is found in the two folders above.
#RIMWORLD_EXECUTABLE="$HOME/RimWorld/RimWorld"

# --- Launches by gabs-launch.sh, which are live sessions and test runs ---

# More command line arguments for the game.
#GABS_LAUNCH_ARGS=()
