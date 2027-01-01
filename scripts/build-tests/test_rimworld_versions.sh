#!/usr/bin/env bash
# Tests that Common.props refuses a RimWorld version it has no settings for, and accepts the others
# with the right framework, package versions and suppressed warnings.
# Restores nothing: every check ends before NuGet is asked for a package.
#
# Usage: scripts/build-tests/test_rimworld_versions.sh
set -uo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
base=$(mktemp -d -t version-tests.XXXXXX)
trap 'rm -rf "$base"' EXIT
mkdir -p "$base/Source/Mod"
# Without it, dotnet uses the newest installed SDK there.
cp "$root/global.json" "$base" || exit 1
echo "<Project><Import Project=\"$root/Common.props\" /></Project>" >"$base/Directory.Build.props"
echo "<Project><Import Project=\"$root/Common.targets\" /></Project>" >"$base/Directory.Build.targets"
echo '<Project Sdk="Microsoft.NET.Sdk" />' >"$base/Source/Mod/Mod.csproj"
cd "$base/Source/Mod" || exit 1
for format in sln slnx; do
    (cd "$base" && dotnet new sln --name Mod --format "$format" && dotnet sln "Mod.$format" add Source/Mod) \
        >/dev/null || exit 1
done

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
    for format in sln slnx; do
        ! target "$base/Mod.$format" Restore "$version" && refused "$version"
        check "restoring a .$format for $version fails and names the version"
    done
    ! target Mod.csproj Build "$version" && refused "$version"
    check "building for $version fails and names the version"
done

for version in 1.3 1.4 1.5 1.6 1.7; do
    target Mod.csproj CheckRimWorldVersion "$version"
    check "$version is accepted"
done

# Prints the version that a project for RimWorld version $1 asks for of package $2.
package_version() {
    dotnet msbuild -nologo -getItem:PackageReference "-property:RimWorldVersion=$1" |
        jq -r --arg name "$2" '.Items.PackageReference[] | select(.Identity == $name) | .Version'
}

for version in 1.3 1.4 1.5 1.6 1.7; do
    output=$(package_version "$version" Lib.Harmony 2>&1) &&
        [[ "$output" =~ ^\[[0-9][0-9A-Za-z.-]*\]$ ]]
    check "$version uses one exact Harmony version"
    output=$(package_version "$version" Krafs.Rimworld.Ref 2>&1) && [[ "$output" == "$version.*" ]]
    check "$version uses the newest stable reference assemblies"
done

# A copy of the shared files whose Games folder has only 1.5.
mkdir -p "$base/utils/Games/1.5/RimWorld" "$base/Source/Local"
cp "$root/Common.props" "$root/Common.targets" "$base/utils/"
cat >"$base/Source/Local/Local.csproj" <<EOF
<Project>
    <Import Project="$base/utils/Common.props" />
    <Import Project="Sdk.props" Sdk="Microsoft.NET.Sdk" />
    <Import Project="Sdk.targets" Sdk="Microsoft.NET.Sdk" />
</Project>
EOF
# Prints the folder that Krafs.Rimworld.Ref.Local is told to take the game's assemblies from.
game_folder() {
    dotnet msbuild "$base/Source/Local/Local.csproj" -nologo -getProperty:RimWorldDirectory \
        -property:ImportDirectoryBuildProps=false -property:ImportDirectoryBuildTargets=false \
        "-property:RimWorldVersion=$1" "${@:2}"
}

output=$(game_folder 1.5 2>&1) && [[ "$output" -ef "$base/utils/Games/1.5/RimWorld" ]]
check "1.5 is built against the game in Games/1.5"
for version in 1.6 1.7; do
    output=$(game_folder "$version" 2>&1) && [[ -z "$output" ]]
    check "$version has no game folder of its own when Games doesn't have it"
done
output=$(RimWorldDirectory=/elsewhere game_folder 1.5 2>&1) && [[ "$output" == /elsewhere ]]
check "a RimWorldDirectory that is already set is kept"

for version in 1.3 1.4 1.5 1.6 1.7; do
    output=$(dotnet msbuild -nologo -getItem:PackageReference "-property:RimWorldVersion=$version" 2>&1) &&
        jq -e '.Items.PackageReference[] | select(.Identity == "Krafs.Rimworld.Ref.Local")
            | .PrivateAssets == "all" and .Version != ""' <<<"$output" >/dev/null
    check "$version can be built against the installed game"
done

# Prints the warnings that project $1 turns off for RimWorld version $2.
suppressed_warnings() {
    dotnet msbuild "$1" -nologo -getProperty:NoWarn "-property:RimWorldVersion=$2"
}

for name in Mod.Tests Mod.UnitTests; do
    project="$base/Source/$name/$name.csproj"
    mkdir "$base/Source/$name"
    cp Mod.csproj "$project"
    output=$(suppressed_warnings "$project" 1.6 2>&1) && [[ "$output" == *IDE0370* ]]
    check "$name may have a '!' on 1.6 that only 1.7 needs"
    output=$(suppressed_warnings "$project" 1.7 2>&1) && [[ "$output" != *IDE0370* ]]
    check "$name can't have an unnecessary '!' on 1.7"
done
output=$(suppressed_warnings Mod.csproj 1.6 2>&1) && [[ "$output" != *IDE0370* ]]
check "a mod's own code can't have an unnecessary '!' on 1.6"

framework 1.6 && [[ "$output" == net481 ]]
check "1.6 is built for .NET Framework"
framework 1.7 && [[ "$output" == net10.0 ]]
check "1.7 is built for .NET"

exit "$failed"
