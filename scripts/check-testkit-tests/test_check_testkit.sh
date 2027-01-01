#!/usr/bin/env bash
# Checks which builds check_testkit.sh runs and how it reports them, in a throwaway copy of the
# repositories' layout with a fake dotnet command that records its arguments.
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder check-testkit-tests) || exit 1
devtools=$base/Third-Party/DevTools/DevTools
laboratory=$base/ilyvion.Laboratory/Source/ilyvion.Laboratory
mkdir -p "$base/rimworld-utils/scripts" "$base/bin" "$base/mod" "$devtools" "$laboratory"
cp "$src/check_testkit.sh" "$src/build_lock_lib.sh" "$base/rimworld-utils/scripts/"
ln -s "$base/rimworld-utils/scripts" "$base/mod/scripts"
touch "$devtools/DevTools.csproj" "$laboratory/ilyvion.Laboratory.csproj"

cat >"$base/bin/dotnet" <<'EOF'
#!/usr/bin/env bash
echo "$*" >>"$CALLS"
[[ "$*" != *"${FAIL:-none}"* ]]
EOF
chmod +x "$base/bin/dotnet"
export PATH="$base/bin:$PATH" CALLS="$base/calls" HOME="$base/home"

run() {
    : >"$CALLS"
    output=$("$@" 2>&1)
    code=$?
}
exited() { [ "$code" = "$1" ]; }
builds() { [ "$(wc -l <"$CALLS")" = "$1" ]; }
built() { rg --quiet "RimWorldVersion=$1 .*TestKitWithLaboratory=$2 " "$CALLS"; }

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        failed=1
    fi
}

script=$base/rimworld-utils/scripts/check_testkit.sh
run "$script"
exited 0 && builds 4 && built 1.6 true && built 1.6 false && built 1.7 true && built 1.7 false
check "both versions are built with and without the Laboratory"

[ "$(rg --only-matching 'OutDir=\S+' "$CALLS" | sort -u | rg --count "=$base/rimworld-utils/TestKit.Check/bin/")" = 4 ] \
    && [ "$(rg --only-matching 'BaseIntermediateOutputPath=\S+' "$CALLS" | sort -u | wc -l)" = 4 ]
check "every build has output folders of its own, outside the other repositories' own output"

run "$base/mod/scripts/check_testkit.sh" with-laboratory
exited 0 && builds 2 && built 1.6 true && built 1.7 true
check "only the named variant is built, also through a mod's scripts symlink"

FAIL=RimWorldVersion=1.6 run "$script" without-laboratory
exited 1 && builds 2
check "a failed build fails the run, and the other version is still built"

mkdir -p "$HOME/.cache/rimworld-utils"
exec {lock}>>"$HOME/.cache/rimworld-utils/build-lock"
flock "$lock"
: >"$CALLS"
"$script" >"$base/output" 2>&1 {lock}>&- &
waiting() { rg --quiet '^Waiting for another build to finish' "$base/output"; }
deadline=$((SECONDS + 60))
until waiting || ! kill -0 "$!" 2>/dev/null || ((SECONDS >= deadline)); do
    sleep 0.05
done
sleep 0.5 # Time for a build that doesn't wait after all.
builds 0 && waiting
check "it waits for another script's build"
exec {lock}>&-
wait "$!" && builds 4
check "it builds once the other build is done"

run "$script" unknown
exited 4 && builds 0
check "an unknown variant is rejected"

rm "$laboratory/ilyvion.Laboratory.csproj"
run "$script"
exited 2 && builds 0 && [[ "$output" == *"Missing checkout: ../ilyvion.Laboratory/"* ]]
check "a missing Laboratory checkout is reported"

run "$script" without-laboratory
exited 0 && builds 2
check "the variant without the Laboratory doesn't need its checkout"

if [ "$failed" = 0 ]; then
    rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
