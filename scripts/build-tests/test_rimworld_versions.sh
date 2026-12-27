#!/usr/bin/env bash
# Tests that Common.props refuses a RimWorld version it has no settings for, and accepts the others.
# Restores nothing: every check ends before NuGet is asked for a package.
#
# Usage: scripts/build-tests/test_rimworld_versions.sh
set -uo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
base=$(mktemp -d -t version-tests.XXXXXX)
trap 'rm -rf "$base"' EXIT
mkdir -p "$base/Source/Mod"
echo "<Project><Import Project=\"$root/Common.props\" /></Project>" >"$base/Directory.Build.props"
echo "<Project><Import Project=\"$root/Common.targets\" /></Project>" >"$base/Directory.Build.targets"
echo '<Project Sdk="Microsoft.NET.Sdk" />' >"$base/Source/Mod/Mod.csproj"
cd "$base/Source/Mod" || exit 1
(cd "$base" && dotnet new sln --name Mod --format sln && dotnet sln add Source/Mod) >/dev/null || exit 1

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        sed 's/^/      /' <<<"$output"
        failed=1
    fi
}

# Runs one target for a version; the output is in $output, the exit code is returned.
target() {
    output=$(dotnet msbuild "$1" -nologo -tl:off "-target:$2" "-property:RimWorldVersion=$3" 2>&1)
}
framework() {
    output=$(dotnet msbuild -nologo -getProperty:TargetFramework "-property:RimWorldVersion=$1" 2>&1)
}
refused() { rg -q "error RWVERSION: .*RimWorld $1" <<<"$output" && ! rg -q 'error NU' <<<"$output"; }

for version in 1.2 1.8 1.10; do
    ! target Mod.csproj Restore "$version" && refused "$version"
    check "restoring a project for $version fails and names the version"
    ! target "$base/Mod.sln" Restore "$version" && refused "$version"
    check "restoring a solution for $version fails and names the version"
    ! target Mod.csproj Build "$version" && refused "$version"
    check "building for $version fails and names the version"
done

for version in 1.3 1.4 1.5 1.6 1.7; do
    target Mod.csproj CheckRimWorldVersion "$version"
    check "$version is accepted"
done

framework 1.6 && [[ "$output" == net481 ]]
check "1.6 is built for .NET Framework"
framework 1.7 && [[ "$output" == net10.0 ]]
check "1.7 is built for .NET"

exit "$failed"
