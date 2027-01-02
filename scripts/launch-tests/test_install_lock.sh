#!/usr/bin/env bash
# Tests that a build of one mod waits while another mod's game is starting, since installing a mod
# deletes every mod's test assemblies. Runs gabs-launch.sh and build.sh on two throwaway mods that
# share a Mods folder, with fake dotnet and flatpak-spawn commands and a fake game.
#
# Usage: scripts/launch-tests/test_install_lock.sh
set -uo pipefail

src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=scripts/test_folder_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../test_folder_lib.sh"
base=$(new_test_folder launch-tests.test_install_lock) || exit 1
mkdir "$base/bin"
export PATH="$base/bin:$PATH" HOME="$base/home" FAKE_BASE="$base"
unset OBJ_DIR REBUILD REFS_DIR GABP_SERVER_PORT TEST_RAND_SEED

# The Steam install gabs-launch.sh finds the game in.
game=$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/RimWorld
mkdir -p "$game"
echo "1.7.1 rev1" >"$game/Version.txt"
touch "$game/RimWorld"

# Fails for a mod with a broken file. Leaves a process running, like the real one's build servers, for longer
# than any check waits, so that one that holds a lock makes a check fail.
cat >"$base/bin/dotnet" <<'FAKE'
#!/usr/bin/env bash
sleep 600 </dev/null >/dev/null 2>&1 &
echo $! >>"$FAKE_BASE/servers"
[[ ! -e broken ]]
FAKE

# Runs commands meant for the host directly, but the fake game in place of the real launch.
cat >"$base/bin/flatpak-spawn" <<'FAKE'
#!/usr/bin/env bash
shift
[[ "$*" == *"flatpak run"* ]] || exec "$@"
exec "$FAKE_BASE/bin/fake-game" "$@"
FAKE

# Loads its mod's assemblies once $scenario/load exists, then writes Test.log if it runs tests. If
# $scenario/load-in-steps exists, loads ModA.BridgeTools.Tests.dll before that, once load-first exists. Writes
# a plan's end line once $scenario/finish-plan exists, that of several runs once $scenario/finish-all
# does, and exits once $scenario/quit does.
cat >"$base/bin/fake-game" <<'FAKE'
#!/usr/bin/env python3
import glob, mmap, os, sys, time

scenario = os.environ["SCENARIO"]
save_dir = next(a for a in sys.argv if a.startswith("-savedatafolder=")).split("=", 1)[1]


def reached(name):
    return os.path.exists(f"{scenario}/{name}")


def wait_for(name):
    while not reached(name):
        if reached("quit"):
            sys.exit(0)
        time.sleep(0.05)


open(f"{scenario}/started", "w").close()
maps = []


def load(pattern):
    for path in glob.glob(f"{scenario}/Mods/ModA/1.7/Assemblies/{pattern}"):
        with open(path, "rb") as file:
            maps.append(mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ))


if reached("load-in-steps"):
    wait_for("load-first")
    load("ModA.BridgeTools.Tests.dll")
    open(f"{scenario}/loaded-first", "w").close()
wait_for("load")
load("*.dll")
if "--test" in sys.argv or "--test-plan" in sys.argv:
    with open(f"{save_dir}/Test.log", "w") as log:
        log.write("Starting tests with seed: 1\nTest runner finished. Result: Passed\n")
wait_for("finish-plan")
with open(f"{save_dir}/Test.log", "a") as log:
    log.write("Test plan finished. Result: Passed\n")
wait_for("finish-all")
with open(f"{save_dir}/Test.log", "a") as log:
    log.write("All test runs finished. Result: Passed\n")
wait_for("quit")
FAKE
chmod +x "$base"/bin/*

# Creates ModA and ModB in $base/$1, both installed into $base/$1/Mods.
setup() {
    echo "## $1"
    export SCENARIO=$base/$1
    local mod
    for mod in ModA ModB; do
        mkdir -p "$SCENARIO/$mod/.vscode" "$SCENARIO/$mod/1.7/Assemblies" "$SCENARIO/$mod/About" \
            "$SCENARIO/Mods"
        ln -s "$src" "$SCENARIO/$mod/scripts"
        printf '%s\n' "MOD_NAME=$mod" "TARGET='$SCENARIO/Mods/$mod'" \
            >"$SCENARIO/$mod/.vscode/build_config.sh"
        printf '<packageId>test.%s</packageId>\n' "$mod" >"$SCENARIO/$mod/About/About.xml"
        mkdir -p "$SCENARIO/$mod/.savedatafolder/1.7/Config"
        echo "<li>test.$mod</li>" >"$SCENARIO/$mod/.savedatafolder/1.7/Config/ModsConfig.xml"
        local dll
        for dll in "$mod" "$mod.Tests" DevTools; do
            echo dll >"$SCENARIO/$mod/1.7/Assemblies/$dll.dll"
        done
    done
}

launch_a() {
    (cd "$SCENARIO/ModA" && exec scripts/gabs-launch.sh "$@") >"$SCENARIO/launch.log" 2>&1 </dev/null &
    launch_pid=$!
}
build_b() {
    (cd "$SCENARIO/ModB" && exec scripts/build.sh 1.7) >"$SCENARIO/build.log" 2>&1 </dev/null &
    build_pid=$!
}

# Waits up to a minute for a command to succeed, since the computer can be slow or busy.
eventually() {
    local deadline=$((SECONDS + 60))
    until "$@"; do
        ((SECONDS < deadline)) || return 1
        sleep 0.1
    done
}
exited() { ! kill -0 "$1" 2>/dev/null; }
running() { kill -0 "$1" 2>/dev/null; }
installed() { [[ -f "$SCENARIO/Mods/$1/1.7/Assemblies/$1.Tests.dll" ]]; }
b_done() { exited "$build_pid" && installed ModB; }
says_it_waits() { rg -q 'Waiting.*ModA' "$SCENARIO/build.log"; }
waits_or_exited() { says_it_waits || exited "$build_pid"; }
# Whether ModB's build says that it waits for ModA, and is still held back some time later. The launch looks
# every second at whether it can let go of the lock.
b_waits() { eventually waits_or_exited; sleep 1.5; says_it_waits && running "$build_pid" && installed ModA && ! installed ModB; }
quit_game() { touch "$SCENARIO/quit"; eventually exited "$launch_pid"; }

failed=0
# Reports whether the command before it succeeded.
check() {
    if [ $? = 0 ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1"
        tail -n 20 "$SCENARIO"/*.log | sed 's/^/      /'
        failed=1
    fi
}

setup test-run
launch_a --test --exit
eventually test -e "$SCENARIO/started"
check "the launch's own build doesn't wait for the launch"
build_b
b_waits
check "a build waits while a test run's game is starting, and names the mod it waits for"
touch "$SCENARIO/load"
eventually b_done && running "$launch_pid"
check "the build goes on once the tests have started, while the game is running"
quit_game

setup test-plan
launch_a --test-plan Plan --exit
eventually test -e "$SCENARIO/started"
touch "$SCENARIO/load"
eventually test -e "$SCENARIO/ModA/.savedatafolder/1.7/Test.log"
build_b
b_waits
check "a build waits for a whole test plan, whose jobs start games of their own"
touch "$SCENARIO/finish-plan"
eventually b_done && running "$launch_pid"
check "the build goes on once the plan has finished"
quit_game

setup several-runs
echo '<TestConfig><failOnWarnings>false</failOnWarnings></TestConfig>' >"$SCENARIO/plan-config.xml"
mkdir "$SCENARIO/ModA/Configs"
cp "$SCENARIO/plan-config.xml" "$SCENARIO/ModA/Configs/TestPlanConfig.xml"
launch_a --exit --test --test-plan One --test-plan Two
eventually test -e "$SCENARIO/started"
rg -q "<log><folder>.*/ModA/.savedatafolder/1.7</folder>" "$SCENARIO/Mods/ModA/Configs/UnitTestConfig.xml" \
    && rg -q "failOnWarnings.*<log><folder>.*/ModA/.savedatafolder/1.7</folder>" \
        "$SCENARIO/Mods/ModA/Configs/TestPlanConfig.xml"
check "a launch with unit tests and plans has the config of both"
touch "$SCENARIO/load" "$SCENARIO/finish-plan"
eventually rg -q 'Test plan finished' "$SCENARIO/ModA/.savedatafolder/1.7/Test.log"
build_b
b_waits
check "a build waits for every plan of a launch"
touch "$SCENARIO/finish-all"
eventually b_done && running "$launch_pid"
check "the build goes on once every run has finished"
quit_game

setup no-test-arguments
launch_a
eventually test -e "$SCENARIO/started"
build_b
b_waits
check "a build waits while a game without test arguments is starting"
touch "$SCENARIO/load"
eventually b_done && running "$launch_pid"
check "the build goes on once that game has loaded its test assemblies"
quit_game

setup several-test-assemblies
echo dll >"$SCENARIO/ModA/1.7/Assemblies/ModA.BridgeTools.Tests.dll"
touch "$SCENARIO/load-in-steps"
launch_a
eventually test -e "$SCENARIO/started"
build_b
b_waits && touch "$SCENARIO/load-first" && eventually test -e "$SCENARIO/loaded-first" \
    && sleep 3 && running "$build_pid" && installed ModA && ! installed ModB
check "a build waits while a game has loaded only the first of its test assemblies"
touch "$SCENARIO/load"
eventually b_done && running "$launch_pid"
check "the build goes on once the game has loaded all of them"
quit_game

setup no-test-assemblies
rm "$SCENARIO/ModA/1.7/Assemblies"/{ModA.Tests,DevTools}.dll
launch_a
eventually test -e "$SCENARIO/started"
build_b
eventually b_done && running "$launch_pid"
check "a game that has no test assemblies to load holds no build back"
quit_game

setup game-exits
launch_a --test --exit
eventually test -e "$SCENARIO/started"
quit_game
build_b
eventually b_done
check "a build goes on after a game that exited before its tests started"

setup launch-build-fails
touch "$SCENARIO/ModA/broken"
launch_a --test --exit
eventually exited "$launch_pid"
build_b
eventually b_done
check "a build goes on after a launch whose build failed"

xargs kill <"$base/servers" 2>/dev/null
if [ "$failed" = 0 ]; then
    cd / && rm -rf "$base"
else
    echo "Files: $base"
fi
exit "$failed"
