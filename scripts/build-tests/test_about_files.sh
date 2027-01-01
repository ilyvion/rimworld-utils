#!/usr/bin/env bash
# Tests which files in About/ build.sh installs, in a throwaway folder with a fake dotnet command.
#
# Usage: scripts/build-tests/test_about_files.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
base=$(mktemp -d -t build-tests.XXXXXX)
trap 'rm -rf "$base"' EXIT
mkdir -p "$base/bin" "$base/Mod/.vscode" "$base/Mod/1.7" "$base/Mod/About/Art"
printf '%s\n' '#!/usr/bin/env bash' 'exit 0' >"$base/bin/dotnet"
chmod +x "$base/bin/dotnet"
export PATH="$base/bin:$PATH" HOME="$base/home"
unset OBJ_DIR REBUILD REFS_DIR

cd "$base/Mod" || exit 1
ln -s "$src" scripts
touch About/{About.xml,Preview.png,PublishedFileId.txt,LogoText.png,Preview.svg,Art/Icon.png}

failed=0
# Builds with the config lines $4... and checks that About/ is installed with exactly the files $2,
# and that the build names exactly the files $3 as skipped.
check() {
    local name=$1 expected=$2 expected_skipped=$3 output code installed skipped
    printf '%s\n' 'MOD_NAME=Mod' "TARGET='$base/Mods/Mod'" "${@:4}" >.vscode/build_config.sh
    output=$(scripts/build.sh 1.7 2>&1 </dev/null)
    code=$?
    installed=$(cd "$base/Mods/Mod/About" && find . -type f -printf '%P\n' | LC_ALL=C sort | xargs)
    skipped=$(sed -n 's:^Not installed, .*\: About/::p' <<<"$output" | LC_ALL=C sort | xargs)
    if [ "$code" = 0 ] && [ "$installed" = "$expected" ] && [ "$skipped" = "$expected_skipped" ]; then
        echo "ok    $name"
    else
        echo "FAIL  $name: exit $code, installed '$installed', skipped '$skipped'"
        printf '%s\n' "$output" | sed 's/^/      /'
        failed=1
    fi
}

check "only the files the game uses are installed" \
    "About.xml Preview.png PublishedFileId.txt" "Art/Icon.png LogoText.png Preview.svg"
check "files named in EXTRA_FILES are installed too" \
    "About.xml Art/Icon.png LogoText.png Preview.png PublishedFileId.txt" "Preview.svg" \
    'EXTRA_FILES=(About/LogoText.png About/Art)'
touch About/ModIcon.png
rm About/{Preview.png,PublishedFileId.txt}
check "the mod icon is installed, and only About.xml is required" \
    "About.xml ModIcon.png" "Art/Icon.png LogoText.png Preview.svg"

# The mod is the one whose link is used, whatever the current folder.
mkdir -p "$base/Other/.vscode" "$base/Other/1.7" "$base/Other/About"
touch "$base/Other/About/About.xml"
printf '%s\n' 'MOD_NAME=Other' "TARGET='$base/Mods/Other'" >"$base/Other/.vscode/build_config.sh"
rm -r "$base/Mods/Mod"
output=$(cd "$base/Other" && ../Mod/scripts/build.sh 1.7 2>&1 </dev/null)
if [ -f "$base/Mods/Mod/About/About.xml" ] && [ ! -e "$base/Mods/Other" ]; then
    echo "ok    from another mod's folder, the mod whose link is used is installed"
else
    echo "FAIL  from another mod's folder, the wrong mod is installed: $output"
    failed=1
fi
output=$("$src/build.sh" 1.7 2>&1 </dev/null)
code=$?
if [ "$code" = 4 ] && [[ "$output" == *"<mod>/scripts/build.sh"* ]]; then
    echo "ok    called by its own path, it says to use the mod's link"
else
    echo "FAIL  called by its own path: exit $code, $output"
    failed=1
fi

exit "$failed"
