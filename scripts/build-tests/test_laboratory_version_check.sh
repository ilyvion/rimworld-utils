#!/usr/bin/env bash
# Tests which projects Common.props runs the Laboratory version check (LaboratoryVersionAnalyzer) for.
# Only evaluates projects, so it restores and builds nothing.
#
# Usage: scripts/build-tests/test_laboratory_version_check.sh
set -uo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
base=$(mktemp -d -t version-check-tests.XXXXXX)
trap 'rm -rf "$base"' EXIT
# "ModExtras" starts with the other mod's name.
for project in Mod/Source/Mod Mod/Source/Mod.Tests ModExtras/Source/ModExtras; do
    mkdir -p "$base/$project"
    cat >"$base/$project/$(basename "$project").csproj" <<EOF
<Project>
    <PropertyGroup><UseLaboratory>true</UseLaboratory></PropertyGroup>
    <Import Project="$root/Common.props" />
</Project>
EOF
done

failed=0
# Checks that the project $2 has the version check on or off ($3), with the MSBuild options after it.
check() {
    local name=$1 project=$2 expected=$3 output analyzers=0
    output=$(dotnet msbuild "$base/$project" -nologo -getProperty:CheckLaboratoryVersion \
        -getItem:ProjectReference "${@:4}" 2>&1)
    [[ "$expected" == false ]] || analyzers=1
    if rg -q "\"CheckLaboratoryVersion\": \"$expected\"" <<<"$output" &&
        [[ "$(rg -c '"Identity": .*LaboratoryVersionAnalyzer' <<<"$output" || echo 0)" == "$analyzers" ]]; then
        echo "ok    $name"
    else
        echo "FAIL  $name"
        sed 's/^/      /' <<<"$output"
        failed=1
    fi
}

mod=Mod/Source/Mod/Mod.csproj
extras=ModExtras/Source/ModExtras/ModExtras.csproj
check "a mod is checked" $mod true
check "test projects aren't checked" Mod/Source/Mod.Tests/Mod.Tests.csproj false
check "the mod being built is checked" $mod true "-property:BuiltModPath=$base/Mod"
check "a trailing slash makes no difference" $mod true "-property:BuiltModPath=$base/Mod/"
check "its test projects aren't checked" Mod/Source/Mod.Tests/Mod.Tests.csproj false \
    "-property:BuiltModPath=$base/Mod"
check "a mod it depends on isn't checked" $extras false "-property:BuiltModPath=$base/Mod"

exit "$failed"
