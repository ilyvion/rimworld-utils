#!/usr/bin/env bash
# Tests which installed test assemblies build.sh deletes, in throwaway folders with a fake dotnet
# command.
#
# Usage: scripts/build-tests/test_assembly_cleanup.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder build-tests.test_assembly_cleanup) || exit 1
mkdir "$base/bin"
printf '%s\n' '#!/usr/bin/env bash' 'exit 0' >"$base/bin/dotnet"
chmod +x "$base/bin/dotnet"
# HOME holds build.sh's default TARGET.
export PATH="$base/bin:$PATH" HOME="$base/home"
unset OBJ_DIR REBUILD REFS_DIR

# Creates a mod in $base/$1/Mod whose TARGET is $base/$1/$2/Mod, next to another folder with test
# assemblies.
setup() {
    echo "## $1"
    installed=$base/$1/$2
    mkdir -p "$base/$1/Mod/.vscode" "$base/$1/Mod/1.7/Assemblies" "$base/$1/Mod/About" \
        "$installed/Other/1.7"
    cd "$base/$1/Mod" || exit 1
    ln -s "$src" scripts
    printf '%s\n' 'MOD_NAME=Mod' "TARGET='$installed/Mod'" "${@:3}" >.vscode/build_config.sh
    touch 1.7/Assemblies/{Mod,Mod.Tests,DevTools}.dll About/About.xml \
        "$installed/Other/1.7"/{Other,Other.Tests,DevTools}.dll
}

run() {
    output=$("$@" 2>&1 </dev/null)
    code=$?
}
built() { [ "$code" = 0 ] && [ -f "$installed/Mod/1.7/Assemblies/Mod.Tests.dll" ]; }

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        printf '%s\n' "$output" | sed 's/^/      /'
        failed=1
    fi
}

setup mods-folder Mods
run scripts/build.sh 1.7
built && [ "$(cd "$installed/Other/1.7" && echo *)" = "Other.dll" ]
check "other mods' test assemblies are deleted from a Mods folder"
[ "$(ls "$installed/Mod/1.7/Assemblies")" = "$(ls 1.7/Assemblies)" ]
check "only the mod's own files are installed next to its assemblies"

setup other-folder Projects
run scripts/build.sh 1.7
built && [ "$(cd "$installed/Other/1.7" && echo * | wc -w)" = 3 ]
check "nothing next to TARGET is deleted when its parent isn't a Mods folder"

setup kept-target Projects SKIP_MOD_FOLDER_REMOVAL=true
mkdir -p "$installed/Mod/1.6"
touch "$installed/Mod/1.6"/{Mod,Old.Tests,DevTools}.dll
run scripts/build.sh 1.7
built && [ "$(cd "$installed/Mod/1.6" && echo *)" = "Mod.dll" ]
check "old test assemblies in TARGET itself are deleted wherever it is"

setup new-target Projects SKIP_MOD_FOLDER_REMOVAL=true
run scripts/build.sh 1.7
built
check "a TARGET that doesn't exist yet is created"

if [ "$failed" = 0 ]; then
    cd / && rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
