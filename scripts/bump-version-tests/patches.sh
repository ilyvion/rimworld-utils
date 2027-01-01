#!/usr/bin/env bash
# Tests check_patches.sh, and that bump_version.sh requires it to pass. A stand-in replaces dotnet, so
# nothing is built. PatchCheck.Tests covers the check of an assembly itself, and
# scripts/build-tests/test_reference_list.py the lists of references that a build writes.
#
# Usage: scripts/bump-version-tests/patches.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

mkdir "$base/bin" "$base/home"
# PatchCheck prints its arguments and the references, and exits with CHECK_CODE, or with 1 for an assembly
# whose path contains FAILING. A build exits with BUILD_CODE.
cat >"$base/bin/dotnet" <<'STUB'
#!/usr/bin/env bash
case "$*" in
    build*) echo "build output"; exit "${BUILD_CODE:-0}" ;;
    */PatchCheck.dll*)
        echo "PatchCheck $2 $4 $5 references: $(tr '\n' ' ' <"$3")"
        [[ -z "${FAILING:-}" || "$2" != *"$FAILING"* ]] || exit 1
        exit "${CHECK_CODE:-0}"
        ;;
    *) echo "unexpected: dotnet $*"; exit 99 ;;
esac
STUB
chmod +x "$base/bin/dotnet"
# The build lock is in the home folder.
export PATH=$base/bin:$PATH HOME=$base/home

check_patches() { run scripts/check_patches.sh "$@"; }

# Starts a scenario with a mod that has the project Mod, for the given RimWorld versions.
setup_code() {
    setup "$1"
    local versions
    versions=$(printf '<li>%s</li>' "${@:2}")
    echo "<ModMetaData><modVersion>1.0.0</modVersion><supportedVersions>$versions</supportedVersions></ModMetaData>" >About/About.xml
    printf '%s\n' obj/ '*.dll' >.gitignore
    add_project Mod
    git add .
    git commit -qm "test: add code"
}

add_project() {
    mkdir -p "Source/$1"
    echo '<Project />' >"Source/$1/$1.csproj"
}

# Puts an assembly into folder $1 for project $2 and version $3, with a list of its references.
built() {
    mkdir -p "$1" "Source/$2/obj/references/$3"
    touch "$1/$2.dll"
    printf '%s\n' "$PWD/$1/$2.dll" /refs/Game.dll "/refs/with space.dll" >"Source/$2/obj/references/$3/$2.txt"
}

setup_code passing 1.7 1.6
built 1.6/Assemblies Mod 1.6
built 1.7/Assemblies Mod 1.7
check_patches
exited 0 && logged "PatchCheck $PWD/1.6/Assemblies/Mod.dll 1.6 $PWD references: /refs/Game.dll /refs/with space.dll" \
    && logged "PatchCheck $PWD/1.7/Assemblies/Mod.dll 1.7 $PWD references: "
check "each supported version is checked with the references it was built with"
check_patches 1.7
exited 0 && logged "Mod.dll 1.7" && ! logged "Mod.dll 1.6"
check "only the given version is checked"
CHECK_CODE=1 check_patches
exited 1 && logged "Mod.dll 1.6" && logged "Mod.dll 1.7"
check "a problem fails the check, after checking every version"
CHECK_CODE=2 check_patches
exited 2
check "an assembly that can't be checked has its own exit code"
CHECK_CODE=134 check_patches
exited 2
check "a crash counts as not checked"
BUILD_CODE=1 check_patches
exited 2 && logged "build output" && ! logged "PatchCheck $PWD"
check "a failed build is shown, and counts as not checked"
check_patches --list
exited 4
check "an unknown argument is a usage error"

CHECK_CODE=1 bump_to 1.1.0 --skip-harmony-check
exited 1 && logged "--skip-patch-check" && ! tagged 1.1.0 && clean
check "a problem stops a release"
CHECK_CODE=1 bump_to 1.1.0 --skip-harmony-check --skip-patch-check
exited 0 && ! logged "PatchCheck $PWD" && tagged 1.1.0
check "--skip-patch-check releases without the check"

setup_code gate 1.7
built 1.7/Assemblies Mod 1.7
bump_to 1.1.0 --skip-harmony-check
exited 0 && logged "PatchCheck $PWD" && tagged 1.1.0
check "a release goes on after a passed check"

setup_code integration 1.7
built 1.7/Assemblies Mod 1.7
add_project Mod.Other
built Integrations/Other/1.7/Assemblies Mod.Other 1.7
add_project Mod.Tests
built 1.7/Assemblies Mod.Tests 1.7
add_project Mod.UnitTests
built 1.7/Assemblies Mod.UnitTests 1.7
touch 1.7/Assemblies/Library.dll
check_patches
exited 0 && logged "Integrations/Other/1.7/Assemblies/Mod.Other.dll" && ! logged "Tests" && ! logged "Library"
check "integrations are checked, and test assemblies and libraries aren't"
FAILING=Mod.Other CHECK_CODE=2 check_patches
exited 1
check "a problem counts for more than an assembly that can't be checked"

setup_code unbuilt 1.6 1.7
built 1.7/Assemblies Mod 1.7
check_patches
exited 2 && logged "1.6: can't check" && logged "Mod.dll 1.7"
check "a version that isn't built counts as not checked"
mkdir -p 1.6/Assemblies
touch 1.6/Assemblies/Mod.dll
check_patches
exited 2 && logged "1.6: can't check Mod: its last build left no list"
check "an assembly without a list of references counts as not checked"

setup_code dropped 1.7
built 1.7/Assemblies Mod 1.7
add_project Mod.Gone
built 1.7/Assemblies Mod.Gone 1.7
rm 1.7/Assemblies/Mod.Gone.dll
check_patches
exited 0 && ! logged "Mod.Gone"
check "a list that an earlier build left is ignored without its assembly"

setup single 1.7
echo '<ModMetaData><modVersion>1.0.0</modVersion><supportedVersions><li>1.7</li></supportedVersions></ModMetaData>' >About/About.xml
echo '<Project />' >Source/Mod.csproj
mkdir -p 1.7/Assemblies Source/obj/references/1.7
touch 1.7/Assemblies/Mod.dll
echo "$PWD/1.7/Assemblies/Mod.dll" >Source/obj/references/1.7/Mod.txt
check_patches
exited 0 && logged "PatchCheck $PWD/1.7/Assemblies/Mod.dll"
check "a project directly in Source is checked"

setup no-code
check_patches
exited 0 && logged "no code"
check "a mod without code passes"

finish
