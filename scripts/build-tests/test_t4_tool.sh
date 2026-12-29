#!/usr/bin/env bash
# Tests that a build with a T4 template says so when the T4 tool isn't where Common.targets looks for it.
# Restores nothing.
#
# Usage: scripts/build-tests/test_t4_tool.sh
set -uo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
base=$(mktemp -d -t t4-tests.XXXXXX)
trap 'rm -rf "$base"' EXIT
mkdir -p "$base/Source/Mod"
# Without it, dotnet uses the newest installed SDK there.
cp "$root/global.json" "$base" || exit 1
echo "<Project><Import Project=\"$root/Common.props\" /></Project>" >"$base/Directory.Build.props"
echo "<Project><Import Project=\"$root/Common.targets\" /></Project>" >"$base/Directory.Build.targets"
echo '<Project Sdk="Microsoft.NET.Sdk" />' >"$base/Source/Mod/Mod.csproj"
cd "$base/Source/Mod" || exit 1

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

# Runs the target that transforms the templates, with $base/packages as the NuGet packages folder.
transform() {
    output=$(dotnet msbuild Mod.csproj -nologo -tl:off -target:TransformTextTemplates \
        "-property:NuGetPackageRoot=$base/packages/" 2>&1)
}

transform
check "a project without templates doesn't need the tool"

echo 'text' >Template.tt
! transform && rg -q 'error T4TOOL: .*/packages/dotnet-t4/' <<<"$output" && ! rg -q 'MSB3073' <<<"$output"
check "a missing tool is an error that names the folder it was looked for in"

exit "$failed"
