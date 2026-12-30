#!/usr/bin/env bash
# Builds TestKit/ for RimWorld 1.6 and 1.7 the way a mod's test project does (TestKit.Check), with
# warnings in it as errors. It always builds rimworld-utils' own TestKit, also when called through a
# mod's scripts symlink.
#
# Usage: scripts/check_testkit.sh [with-laboratory|without-laboratory]
#
# Without an argument, it builds both with and without ilyvion.Laboratory. Needs the DevTools
# checkout in ../Third-Party/DevTools and, with the Laboratory, the one in ../ilyvion.Laboratory. All
# output goes to TestKit.Check/bin/ and the projects' obj/testkit-check/, so neither checkout's own
# build output changes. Compiling waits until no other script is compiling a mod (build_lock_lib.sh).
#
# Exit codes: 0 every build succeeded, 1 at least one failed, 2 a checkout is missing, 4 usage error.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -uo pipefail

cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." || exit 2
# shellcheck source=build_lock_lib.sh
source scripts/build_lock_lib.sh

case "${1:-}" in
    "") variants=(without-laboratory with-laboratory) ;;
    with-laboratory | without-laboratory) variants=("$1") ;;
    -h | --help)
        sed -n '2,13s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"
        exit 0
        ;;
    *)
        echo "Unknown argument: $1 (expected with-laboratory or without-laboratory)" >&2
        exit 4
        ;;
esac

projects=(../Third-Party/DevTools/DevTools/DevTools.csproj)
if [[ " ${variants[*]} " == *" with-laboratory "* ]]; then
    projects+=(../ilyvion.Laboratory/Source/ilyvion.Laboratory/ilyvion.Laboratory.csproj)
fi
for project in "${projects[@]}"; do
    if [[ ! -f "$project" ]]; then
        echo "Missing checkout: $project" >&2
        exit 2
    fi
done

logs=$(mktemp -d -t check-testkit.XXXXXX) || exit 2
trap 'rm -rf "$logs"' EXIT

build_variant() {
    local variant=$1 version with_laboratory=false failed=0
    [[ "$variant" == with-laboratory ]] && with_laboratory=true
    for version in 1.6 1.7; do
        echo "== TestKit for RimWorld $version, $variant"
        # These properties also apply to the referenced projects.
        dotnet build TestKit.Check/TestKit.Check.csproj --nologo \
            --property "RimWorldVersion=$version" \
            --property "TestKitWithLaboratory=$with_laboratory" \
            --property "BaseIntermediateOutputPath=obj/testkit-check/$variant/$version/" \
            --property "OutDir=$PWD/TestKit.Check/bin/$variant/$version/" ||
            failed=1
    done
    return "$failed"
}

# A variant's two versions are built one after the other: both builds of ilyvion.Laboratory unpack
# its last release into the same folder.
build_variants() {
    local variant i pids=() failed=0
    for variant in "${variants[@]}"; do
        build_variant "$variant" >"$logs/$variant" 2>&1 </dev/null &
        pids+=("$!")
    done
    for i in "${!variants[@]}"; do
        wait "${pids[$i]}" || failed=1
        cat "$logs/${variants[$i]}"
    done
    return "$failed"
}
with_build_lock build_variants
exit
}
