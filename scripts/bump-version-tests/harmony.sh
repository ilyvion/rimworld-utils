#!/usr/bin/env bash
# Tests check_harmony.sh, and that bump_version.sh requires it to pass. Stand-ins replace dotnet and curl,
# so nothing is built or read from NuGet. HarmonyCheck.Tests covers the comparison itself.
#
# Usage: scripts/bump-version-tests/harmony.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

mkdir "$base/bin" "$base/harmony" "$base/home"
# HarmonyCheck prints its arguments and exits with CHECK_CODE. A build exits with BUILD_CODE.
cat >"$base/bin/dotnet" <<'STUB'
#!/usr/bin/env bash
case "$*" in
    *-getProperty:RimWorldVersion*) echo 1.7 ;;
    msbuild*RimWorldVersion=1.7) echo '{"Items":{"PackageReference":[{"Identity":"Lib.Harmony","Version":"[3.0.0-rc.13]"}]}}' ;;
    msbuild*RimWorldVersion=1.6) echo '{"Items":{"PackageReference":[{"Identity":"Lib.Harmony","Version":"[2.4.2]"}]}}' ;;
    msbuild*) echo '{"Items":{"PackageReference":[]}}' ;;
    build*) echo "build output"; exit "${BUILD_CODE:-0}" ;;
    */HarmonyCheck.dll*) echo "HarmonyCheck ${*:2}"; exit "${CHECK_CODE:-0}" ;;
    *) echo "unexpected: dotnet $*"; exit 99 ;;
esac
STUB
cat >"$base/bin/curl" <<'STUB'
#!/usr/bin/env bash
[[ -n "${NUGET:-}" ]] && echo "{\"versions\":[$NUGET]}"
STUB
chmod +x "$base/bin/"*
# The build lock is in the home folder.
export HOME=$base/home
export PATH=$base/bin:$PATH HARMONY_MOD_DIR=$base/harmony NUGET='"2.4.3","3.0.0-rc.9","3.0.0-rc.13"'

check_harmony() { run scripts/check_harmony.sh "$@"; }

# Starts a scenario with a mod that has code, for the given RimWorld versions.
setup_code() {
    setup "$1"
    local versions
    versions=$(printf '<li>%s</li>' "${@:2}")
    echo "<ModMetaData><modVersion>1.0.0</modVersion><supportedVersions>$versions</supportedVersions></ModMetaData>" >About/About.xml
    mkdir Source/Mod
    echo '<Project />' >Source/Mod/Mod.csproj
    git add .
    git commit -qm "test: add code"
}

setup_code passing 1.7 1.6
check_harmony
exited 0 && logged "HarmonyCheck $PWD $base/harmony 1.6=2.4.2 1.7=3.0.0-rc.13"
check "each supported version is checked with the Harmony version pinned for it"
! logged "NuGet"
check "nothing is said about NuGet while the pin is the newest"
NUGET='"3.0.0-rc.9","3.0.0-rc.13","3.0.0"' check_harmony
exited 0 && logged "newest Harmony is 3.0.0."
check "a release counts as newer than its pre-releases"
NUGET='"3.0.0-rc.9","3.0.0-rc.14","3.0.0-rc.13"' check_harmony
exited 0 && logged "newest Harmony is 3.0.0-rc.14."
check "pre-releases are compared by number"
NUGET='' check_harmony
exited 0 && logged "couldn't be read"
check "the check passes without NuGet"
CHECK_CODE=1 check_harmony
exited 1
check "missing API fails the check"
CHECK_CODE=2 check_harmony
exited 2
check "a version that can't be checked has its own exit code"
CHECK_CODE=134 check_harmony
exited 2
check "a crash counts as not checked"
BUILD_CODE=1 check_harmony
exited 2 && logged "build output" && ! logged "HarmonyCheck $PWD"
check "a failed build is shown, and counts as not checked"
HARMONY_MOD_DIR=$base/none check_harmony
exited 2 && logged "isn't installed in $base/none"
check "a missing Harmony mod counts as not checked"
check_harmony --list
exited 4
check "an unknown argument is a usage error"

CHECK_CODE=1 bump_to 1.1.0 --skip-patch-check
exited 1 && logged "--skip-harmony-check" && ! tagged 1.1.0 && clean
check "missing API stops a release"
HARMONY_MOD_DIR=$base/none bump_to 1.1.0 --skip-patch-check
exited 1 && logged "--skip-harmony-check" && ! tagged 1.1.0 && clean
check "a missing Harmony mod stops a release"
CHECK_CODE=1 bump_to 1.1.0 --skip-patch-check --skip-harmony-check
exited 0 && ! logged HarmonyCheck && tagged 1.1.0
check "--skip-harmony-check releases without the check"

setup_code gate 1.7
bump_to 1.1.0 --skip-patch-check
exited 0 && logged "HarmonyCheck" && tagged 1.1.0
check "a release goes on after a passed check"

setup_code older 1.6
check_harmony
exited 0 && ! logged "NuGet"
check "NuGet's newest version isn't mentioned for a mod without the newest RimWorld version"

setup_code unpinned 1.2
check_harmony
exited 2 && logged "no Lib.Harmony version found for RimWorld 1.2"
check "a RimWorld version without a pin counts as not checked"

setup single
echo '<Project />' >Source/Mod.csproj
check_harmony
exited 2 && ! logged "no code"
check "a project directly in Source counts as code"

setup no-code
check_harmony
exited 0 && logged "no code"
check "a mod without code passes"

finish
