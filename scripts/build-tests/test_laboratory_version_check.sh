#!/usr/bin/env bash
# Tests which projects Common.props runs the Laboratory version check (LaboratoryVersionAnalyzer) for,
# and which XML files it gives them.
# Only evaluates projects, so it restores and builds nothing.
#
# Usage: scripts/build-tests/test_laboratory_version_check.sh
set -uo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
base=$(mktemp -d -t version-check-tests.XXXXXX)
trap 'rm -rf "$base"' EXIT
# "ModExtras" starts with the other mod's name.
for project in Mod/Source/Mod Mod/Source/Mod.Tests Mod/Source/Mod.Other ModExtras/Source/ModExtras \
    Dotted/Source/Author.Dotted; do
    mkdir -p "$base/$project"
    cat >"$base/$project/$(basename "$project").csproj" <<EOF
<Project>
    <PropertyGroup><UseLaboratory>true</UseLaboratory></PropertyGroup>
    <Import Project="$root/Common.props" />
</Project>
EOF
done

for file in 1.7/Patches/P.xml Common/Defs/Sub/D.xml Common/Patches/P.xml \
    Integrations/Other/1.7/Defs/D.xml Integrations/Other/Common/Patches/P.xml \
    Common/Languages/English/Keyed/K.xml; do
    for mod in Mod Dotted; do
        mkdir -p "$base/$mod/$(dirname "$file")"
        echo '<Defs />' >"$base/$mod/$file"
    done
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

# Checks which of the mod's XML files the project $2 gives to the check: "<searched for the
# VersionCheckDef>:<checked>:<file>" for each, sorted.
check_files() {
    local name=$1 project=$2 actual expected
    expected=$(printf '%s\n' "${@:3}" | sort)
    actual=$(dotnet msbuild "$base/$project" -nologo -getItem:AdditionalFiles 2>&1 |
        python3 -c '
import json, os, sys
root = os.path.realpath(sys.argv[1])
for item in json.load(sys.stdin)["Items"]["AdditionalFiles"]:
    path = os.path.relpath(os.path.realpath(item["FullPath"]), root)
    print(item.get("LaboratoryVersionCheck", ""), item.get("LaboratoryXml", ""), path, sep=":")
' "$base/${project%%/*}" 2>&1 | sort)
    if [[ "$actual" == "$expected" ]]; then
        echo "ok    $name"
    else
        echo "FAIL  $name"
        diff <(echo "$expected") <(echo "$actual") | sed 's/^/      /'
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

all_files=(
    :true:1.7/Patches/P.xml
    true:true:Common/Defs/Sub/D.xml
    :true:Common/Patches/P.xml
    :true:Integrations/Other/1.7/Defs/D.xml
    :true:Integrations/Other/Common/Patches/P.xml
)
check_files "the main project checks all Defs and Patches" $mod "${all_files[@]}"
check_files "a project with a dot in its name can be the main one" \
    Dotted/Source/Author.Dotted/Author.Dotted.csproj "${all_files[@]}"
check_files "another project only searches for the VersionCheckDef" \
    Mod/Source/Mod.Other/Mod.Other.csproj true:false:Common/Defs/Sub/D.xml

exit "$failed"
