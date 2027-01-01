#!/usr/bin/env python3
"""Tests that run_tests.sh launches the game again for the test runs that a crash or hang left out, also
when wait_for_test_runner.sh waits for them after a timeout or after run_tests.sh was killed, and that
the next launch restores the config that a killed one left changed.

Runs it on a throwaway mod with a fake Steam install, game and dotnet.

No result depends on how fast the computer is. A game hangs as soon as its logs have been given an age over the
limit, and a game that a wait has to time out on goes on only when the test tells it to. So a test waits for the
game to be where it needs it ("in" files) or for the script to have looked at it again (wait_for_polls), never for
an amount of time.

Usage: scripts/launch-tests/test_relaunch.py [ARGUMENT...]

Without arguments, all tests run, several at a time, each in a process of its own. With arguments, which are
unittest's, such as Relaunch.test_each_crash_leads_to_another_launch or --durations 10, they run one after
the other.
"""

import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

# Seconds after which something that always happens counts as never happening.
LIMIT = 300

# Plays the part of the game: does the test runs that its arguments ask for, each with one test. What a
# run does instead of passing is in the file "behavior", by its name:
# - "crash"
# - "hang": stays in the run, with logs that are older than the default limit for a hang
# - "hang until told to quit": the same, but goes on when it gets SIGTERM
# - "wait": stays in the run until there is a file "go on"
# - "wait, then crash"
# A game that stays somewhere makes a file "in <run>", or "in loading", once it writes nothing more.
FAKE_GAME = """#!/usr/bin/env python3
import json, os, signal, sys, time
from pathlib import Path

args = sys.argv[1:]
base = Path(os.environ["FAKE_BASE"])
save = Path(next(a.split("=", 1)[1] for a in args if a.startswith("-savedatafolder=")))
behavior = json.loads((base / "behavior").read_text())


def wait_until(condition):
    # Ends at some time even if the test was killed.
    deadline = time.monotonic() + 900
    while not condition():
        if time.monotonic() > deadline:
            sys.exit(4)
        time.sleep(0.05)


def stay(where, until=lambda: False, silent=False):
    if silent:
        for older, name in enumerate(("Test.log", "Player.log", "launch-build.log")):
            if (save / name).exists():
                os.utime(save / name, (time.time() - 400 - older,) * 2)
    (base / f"in {where}").touch()
    wait_until(until)


runs = []
for index, arg in enumerate(args):
    if arg == "--test":
        runs.append("unit tests")
    elif arg == "--test-plan":
        runs.append(f"test plan {args[index + 1]}")
with open(base / "launches", "a") as launches:
    launches.write(json.dumps([*runs, *(arg for arg in ("--fail-fast", "--where") if arg in args)]) + "\\n")
(base / "filter").write_text(args[args.index("--where") + 1] if "--where" in args else "")
time.sleep(0.05)
mods_config = save / "Config/ModsConfig.xml"
if mods_config.exists():
    (base / "mods at start").write_text(mods_config.read_text())
print("Game with", *runs, "in process", os.getpid(), flush=True)
# Another program writes it to the log, which would change the log's age later.
player_log = save / "Player.log"
wait_until(lambda: player_log.exists() and f"in process {os.getpid()}\\n" in player_log.read_text())
# These have the numbers of the launches that do it.
launch = len((base / "launches").read_text().splitlines())
if launch in behavior.get("crash while loading", []):
    sys.exit(3)
for does in ("hang", "wait"):
    if launch in behavior.get(f"{does} while loading", []):
        stay("loading", silent=does == "hang")
if "nothing to run" in behavior:
    sys.exit(2)
results = []
with open(save / "Test.log", "w", buffering=1) as log:
    for index, run in enumerate(runs):
        if len(runs) > 1:
            log.write(f"Test run {index + 1} of {len(runs)}: {run}\\n\\n")
        log.write(f"Starting tests with seed: {index}\\n\\n")
        if run != "unit tests" and "mods of plans" in behavior:
            mods_config.write_text(behavior["mods of plans"])
        does = behavior.get(run, "Passed")
        if does == "crash":
            sys.exit(3)
        if does == "hang":
            stay(run, silent=True)
        if does == "hang until told to quit":
            quits = []
            signal.signal(signal.SIGTERM, lambda *_: quits.append(True))
            stay(run, until=lambda: quits, silent=True)
            does = "Passed"
        if does in ("wait", "wait, then crash"):
            stay(run, until=(base / "go on").exists)
            if does != "wait":
                sys.exit(3)
            does = "Passed"
        log.write(f"[{does}]    FooTests (1 ms)\\n--\\t[{does}]    A (1 ms)\\n\\n")
        log.write(f"Test runner finished. Result: {does}\\n")
        if run != "unit tests":
            log.write(f"[{does}]    Job (9 ms)\\n--\\t[{does}]    WaitForProcess (9 ms)\\n\\n")
            log.write(f"Test plan finished. Result: {does}\\n")
        results.append(does)
        if does == "Failed" and "--fail-fast" in args:
            if index < len(runs) - 1:
                log.write(f"Left out after a failure: {', '.join(runs[index + 1:])}\\n")
            break
    total = "Failed" if "Failed" in results else "Passed"
    if len(runs) > 1:
        log.write(f"All test runs finished. Result: {total}\\n")
"""

FAKES = {
    "flatpak": FAKE_GAME,
    # Like the real one, it stays until the command ends, and doesn't pass its open files on, such as the game lock.
    "flatpak-spawn": """#!/usr/bin/env bash
shift
(
    for file in /proc/"$BASHPID"/fd/*; do
        fd=${file##*/}
        ((fd <= 2)) || exec {fd}>&-
    done
    exec "$@"
)
exit
""",
    # Builds until it is killed if there is a file "endless build". Its name has the folder that end_all looks for.
    "dotnet": """#!/usr/bin/env bash
[[ ! -e "$FAKE_BASE/endless build" ]] || { touch "$FAKE_BASE/building"; exec -a "$FAKE_BASE/build" sleep 900; }
""",
    # Notes each call for wait_for_polls.
    "sleep": f'#!/usr/bin/env bash\necho "$*" >>"$FAKE_BASE/sleeps"\nexec {shutil.which("sleep")} "$@"\n',
    "pgrep": '#!/usr/bin/env bash\nif [[ "$*" == *"-x steam" ]]; then echo 4321; else exec '
    f'{shutil.which("pgrep")} "$@"; fi\n',
}

ALL = ("--suite", "--plan", "One", "--plan", "Two")
SUITE, ONE, TWO = "unit tests", "test plan One", "test plan Two"
# Mod lists, as far as the scripts read them.
OWN_MODS = "<li>test.mod</li>"
EDITED_MODS = "<li>test.mod</li><li>test.added</li>"


class Relaunch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="relaunch.", ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.processes = []
        self.addCleanup(self.end_all)
        self.mod = self.base / "Mod"
        self.save_dir = self.mod / ".savedatafolder/1.7"
        self.earlier = self.save_dir / "earlier-launches"
        self.mods_config = self.save_dir / "Config/ModsConfig.xml"
        self.prefs = self.save_dir / "Config/Prefs.xml"
        common = self.base / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
        for name, text in FAKES.items():
            self.write(self.base / "bin" / name, text)
        self.write(common / "RimWorld/Version.txt", "1.7.1 rev1\n")
        self.write(common / "RimWorld/RimWorld", "")
        self.write(self.mod / "About/About.xml", "<packageId>test.mod</packageId>\n")
        self.write(self.mod / ".vscode/build_config.sh", "MOD_NAME=Mod\n")
        self.write(self.mod / "Source/Mod.Tests/Mod.Tests.csproj", "DevTools.csproj")
        self.write(self.mod / "1.7/Assemblies/Mod.dll", "")
        self.write(self.mods_config, OWN_MODS)
        (self.mod / "scripts").symlink_to(SCRIPTS)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def start(self, script, *args):
        unset = ("OBJ_DIR", "GABP_SERVER_PORT", "TEST_RAND_SEED", "STEAM_COMMON", "GAMES_DIR", "GAME_LOCK_FD")
        process = subprocess.Popen(
            [f"scripts/{script}", *args],
            cwd=self.mod,
            env={
                **{key: value for key, value in os.environ.items() if key not in unset},
                "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "FAKE_BASE": str(self.base),
                # Bash goes by it if the path has links.
                "PWD": str(self.mod),
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        self.processes.append(process)
        return process

    def start_tests(self, behavior, *args):
        """Starts run_tests.sh with a game that does what behavior says."""
        for file in (self.base / "launches", self.base / "go on", *self.base.glob("in *")):
            file.unlink(missing_ok=True)
        self.write(self.base / "behavior", json.dumps(behavior))
        return self.start("run_tests.sh", *args, "1.7")

    def end_all(self):
        """Kills what the test left running."""
        for process in self.processes:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
        # Launches and games have a process group of their own, but the test's folder in their arguments.
        while subprocess.run(["pkill", "-KILL", "-f", str(self.base)]).returncode == 0:
            time.sleep(0.05)
        for process in self.processes:
            if not process.stdout.closed:
                process.communicate(timeout=LIMIT)

    def kill(self, process):
        """Kills a script and what it waits for, as the time limit of an agent's command does, and returns its
        output."""
        os.killpg(process.pid, signal.SIGKILL)
        return process.communicate(timeout=LIMIT)[0]

    def kill_launch(self):
        """Kills the launcher that run_tests.sh started and all that it runs, the game included."""
        launcher = subprocess.run(["pgrep", "-o", "-f", str(self.save_dir)], capture_output=True, text=True)
        os.killpg(os.getpgid(int(launcher.stdout)), signal.SIGKILL)
        self.assertFalse((self.save_dir / "game-exited").exists())
        self.assertFalse((self.save_dir / "launch-failed").exists())

    def kill_launcher_only(self):
        """Kills the launcher that run_tests.sh started, but not the game."""
        pids = subprocess.run(["pgrep", "-f", f"{self.mod}/scripts/gabs-launch.sh"], capture_output=True, text=True)
        for pid in pids.stdout.split():
            os.kill(int(pid), signal.SIGKILL)

    def wait_until(self, condition, failure):
        deadline = time.monotonic() + LIMIT
        while not condition():
            self.assertLess(time.monotonic(), deadline, failure)
            time.sleep(0.05)

    def wait_for_file(self, path):
        self.wait_until(path.exists, f"{path} was never there")

    def wait_for_game(self, where):
        """Waits until the game stays in the run with that name, or in "loading"."""
        self.wait_for_file(self.base / f"in {where}")

    def wait_for_polls(self, number=4):
        """Waits until wait_for_test_runner.sh has looked at the launch again, one time less than the number, since
        the first look may have begun before this. It takes a launch to be over when three looks say so."""

        def polls():
            # No other script that runs in these tests sleeps for 2 s.
            sleeps = self.base / "sleeps"
            return sleeps.read_text().splitlines().count("2") if sleeps.exists() else 0

        end = polls() + number
        self.wait_until(lambda: polls() >= end, "wait_for_test_runner.sh stopped looking at the launch")

    def silence(self, where, age=400):
        """Makes the logs of a game that waits look as if it had written nothing for that many seconds."""
        self.wait_for_game(where)
        for older, name in enumerate(("Test.log", "Player.log", "launch-build.log")):
            if (self.save_dir / name).exists():
                os.utime(self.save_dir / name, (time.time() - age - older,) * 2)

    def go_on(self):
        """Lets a game that waits go on."""
        (self.base / "go on").touch()

    def finish(self, process, code):
        output, _ = process.communicate(timeout=LIMIT)
        self.assertEqual(process.returncode, code, output)
        return output

    def run_tests(self, behavior, *args, code):
        return self.finish(self.start_tests(behavior, *args), code)

    def time_out(self, behavior, *args, where=SUITE):
        """Runs run_tests.sh until it times out, and returns once the game waits in the run with that name."""
        self.run_tests(behavior, *args, "--timeout", "1", code=124)
        self.wait_for_game(where)

    def launches(self):
        file = self.base / "launches"
        return [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []

    def wait_again(self, *args, code):
        return self.finish(self.start("wait_for_test_runner.sh", *args, "1.7"), code)

    def plan(self, name, *time_limits):
        """Writes a test plan with a job for each time limit, which is None for a job that names none."""
        jobs = "".join(
            f"<li><name>Job</name>{'' if limit is None else f'<timeOut>{limit}</timeOut>'}</li>"
            for limit in time_limits
        )
        self.write(
            self.mod / f"TestPlans/{name}.xml",
            f"<TestPlan><name>{name}</name><jobs>{jobs}</jobs></TestPlan>",
        )

    def recorded(self):
        history = self.mod / ".savedatafolder/test-history.jsonl"
        return [json.loads(line).get("plan") for line in history.read_text().splitlines()]

    def test_changed_runs_the_tests_for_the_changes(self):
        self.write(self.mod / ".gitignore", "/.savedatafolder\n/scripts\n/1.7\n")
        self.write(self.mod / "Source/Mod/Foo.cs", "class Foo { int Count() => 1; }")
        self.write(self.mod / "Source/Mod.Tests/FooTests.cs", "[TestFixture] class FooTests { void A() => Foo.Count(); }")
        self.write(self.mod / "Source/Mod.Tests/BarTests.cs", "[TestFixture] class BarTests { }")
        git = ["git", "-C", str(self.mod), "-c", "user.name=Test", "-c", "user.email=test@example.com"]
        for command in (["init", "-q"], ["add", "."], ["commit", "-q", "--no-gpg-sign", "-m", "Mod"]):
            subprocess.run([*git, *command], check=True)
        self.assertIn("nothing was started", self.run_tests({}, "--changed", code=2))
        self.assertEqual(self.launches(), [])
        self.write(self.mod / "Source/Mod/Foo.cs", "class Foo { int Count() => 2; }")
        self.assertIn("Filter: class == FooTests", self.run_tests({}, "--changed", "--dry-run", code=0))
        self.assertEqual(self.launches(), [])
        self.run_tests({}, "--changed", "--filter", "method == B", code=0)
        self.assertEqual((self.base / "filter").read_text(), "(method == B) || class == FooTests")

    def test_the_runs_after_a_crash_get_a_launch_of_their_own(self):
        output = self.run_tests({SUITE: "crash"}, *ALL, "--filter", "class == Foo", code=2)
        # The filter is for the unit tests only, and DevTools would refuse it for a plan.
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO, "--where"], [ONE, TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n  {ONE}: Passed\n  {TWO}: Passed\n", output)
        self.assertEqual(self.recorded(), ["One", "Two"])
        self.assertIn(f"Test run 1 of 3: {SUITE}", (self.earlier / "1/Test.log").read_text())
        self.assertIn(f"Game with {SUITE}", (self.earlier / "1/Player.log").read_text())

    def test_a_single_run_that_is_left_is_reported_with_the_others(self):
        output = self.run_tests({SUITE: "Failed", ONE: "crash"}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [TWO]])
        self.assertIn(f"  {SUITE}: Failed\n  {ONE}: Incomplete\n  {TWO}: Passed\n", output)
        self.assertEqual(self.recorded(), [None, "Two"])
        # The last launch's log doesn't have it.
        self.assertIn("--\t[Failed]    A (1 ms)\n", output)

    def test_each_crash_leads_to_another_launch(self):
        output = self.run_tests({SUITE: "crash", ONE: "crash"}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO], [TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n  {ONE}: Incomplete\n  {TWO}: Passed\n", output)

    def test_nothing_is_launched_again_when_no_run_is_left(self):
        for behavior, code in (({TWO: "crash"}, 2), ({ONE: "Failed"}, 1), ({}, 0)):
            with self.subTest(behavior=behavior):
                self.run_tests(behavior, *ALL, code=code)
                self.assertEqual(self.launches(), [[SUITE, ONE, TWO]])

    def test_runs_left_out_by_fail_fast_are_not_launched(self):
        output = self.run_tests({SUITE: "Failed"}, *ALL, "--fail-fast", code=1)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO, "--fail-fast"]])
        self.assertIn(f"  {SUITE}: Failed\nLeft out after a failure: {ONE}, {TWO}\n", output)
        self.run_tests({}, *ALL, "--fail-fast", code=0)

    def test_runs_left_out_by_fail_fast_are_not_launched_after_a_crash_while_loading(self):
        output = self.run_tests({"crash while loading": [1], SUITE: "Failed"}, *ALL, "--fail-fast", code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO, "--fail-fast"]] * 2)
        self.assertIn(f"  {SUITE}: Failed\nLeft out after a failure: {ONE}, {TWO}\n", output)

    def test_a_crash_or_hang_with_fail_fast_is_the_last_launch(self):
        for behavior, left_out in (({ONE: "crash"}, TWO), ({SUITE: "hang"}, f"{ONE}, {TWO}")):
            with self.subTest(behavior=behavior):
                output = self.run_tests(behavior, *ALL, "--fail-fast", code=2)
                self.assertEqual(self.launches(), [[SUITE, ONE, TWO, "--fail-fast"]])
                self.assertIn(f"Left out because of --fail-fast: {left_out}\n", output)

    def test_waiting_again_after_a_timeout_keeps_to_fail_fast(self):
        self.time_out({SUITE: "wait"}, *ALL, "--fail-fast")
        self.silence(SUITE)
        output = self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO, "--fail-fast"]])
        self.assertIn(f"Left out because of --fail-fast: {ONE}, {TWO}\n", output)

    def test_a_game_that_never_reached_the_tests_is_launched_once_more(self):
        output = self.run_tests({"crash while loading": [1]}, *ALL, "--filter", "class == Foo", code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO, "--where"]] * 2)
        self.assertIn(f"  {SUITE}: Passed\n  {ONE}: Passed\n  {TWO}: Passed\n", output)
        self.assertIn(f"Game with {SUITE}", (self.earlier / "1/Player.log").read_text())
        # A launch with one run has a log that doesn't say what it ran.
        for args, run in (((), SUITE), (("--plan", "One"), ONE)):
            with self.subTest(args=args):
                output = self.run_tests({"crash while loading": [1]}, *args, code=2)
                self.assertEqual(self.launches(), [[run]] * 2)
                self.assertIn(f"  {run}: Passed\n", output)

    def test_a_second_launch_that_never_reaches_the_tests_is_the_last_one(self):
        self.run_tests({"crash while loading": [1, 2]}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]] * 2)
        # Also when another crash came between them.
        output = self.run_tests({SUITE: "crash", "crash while loading": [1, 3]}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [SUITE, ONE, TWO], [ONE, TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n", output)

    def test_a_launch_with_nothing_to_run_is_not_repeated(self):
        for args in ((), ALL):
            with self.subTest(args=args):
                self.run_tests({"nothing to run": True}, *args, code=2)
                self.assertEqual(len(self.launches()), 1)

    def test_the_next_call_forgets_the_earlier_launches(self):
        self.run_tests({SUITE: "crash"}, *ALL, code=2)
        output = self.run_tests({}, *ALL, code=0)
        self.assertFalse(self.earlier.exists())
        self.assertIn(f"  {SUITE}: Passed\n", output)

    def test_a_hung_game_is_stopped_and_the_runs_after_it_launched(self):
        output = self.run_tests({SUITE: "hang"}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n  {ONE}: Passed\n  {TWO}: Passed\n", output)

    def test_a_hung_game_cannot_go_on_with_the_next_run_while_it_is_stopped(self):
        output = self.run_tests({SUITE: "hang until told to quit"}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n", output)

    def test_a_silent_plan_has_the_time_of_its_jobs_too(self):
        for limits in ((1, 900), (1, None), (1, 0)):
            with self.subTest(limits=limits):
                self.plan("One", *limits)
                process = self.start_tests({ONE: "wait"}, *ALL)
                # A look that began before the run did doesn't know of the plan, and would see a hang.
                self.wait_for_game(ONE)
                self.wait_for_polls(2)
                self.silence(ONE)
                self.wait_for_polls(2)
                self.go_on()
                self.finish(process, 0)
                self.assertEqual(self.launches(), [[SUITE, ONE, TWO]])

    def test_a_hung_plan_does_not_have_the_time_of_other_plans(self):
        self.plan("One", 1)
        self.plan("Two", 900)
        output = self.run_tests({ONE: "hang"}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [TWO]])
        self.assertIn(f"  {SUITE}: Passed\n  {ONE}: Incomplete\n  {TWO}: Passed\n", output)
        # Its log doesn't name the plan.
        self.run_tests({ONE: "hang"}, "--plan", "One", code=2)
        self.assertEqual(self.launches(), [[ONE]])

    def test_the_time_limit_is_that_of_the_longest_job(self):
        def limit(*plan):
            command = [SCRIPTS / "plan_time_limit.py", self.mod, *plan]
            return int(subprocess.run(command, capture_output=True, text=True, check=True).stdout)

        self.assertEqual(limit(), 600)
        self.plan("One", 1, 2.5)
        self.plan("Two", 900)
        self.write(self.mod / "TestPlans/Broken.xml", "<TestPlan>")
        self.assertEqual(limit("one"), 3)
        for plan in ((), ("Missing",)):
            self.assertEqual(limit(*plan), 900)

    def test_a_hung_game_is_stopped_when_there_is_one_run(self):
        output = self.run_tests({SUITE: "hang"}, code=2)
        self.assertEqual(self.launches(), [[SUITE]])
        self.assertIn("The game hangs", output)

    def test_a_game_that_hangs_while_loading_is_stopped(self):
        self.plan("One", 900)
        for args in ((), ("--plan", "One"), ALL):
            with self.subTest(args=args):
                output = self.run_tests({"hang while loading": [1, 2]}, *args, code=2)
                self.assertEqual(len(self.launches()), 2)
                self.assertIn("The game hangs", output)

    def test_a_hang_is_left_running_without_a_limit(self):
        process = self.start_tests({SUITE: "hang"}, *ALL, "--hang-timeout", "0")
        self.wait_for_game(SUITE)
        self.wait_for_polls(2)
        self.assertIsNone(process.poll())
        self.assertNotIn("The game hangs", self.kill(process))
        self.assertEqual(len(self.launches()), 1)

    def test_waiting_again_after_a_timeout_launches_the_runs_that_are_left(self):
        args = (*ALL, "--filter", "class == Foo", "--seed", "7", "--hang-timeout", "200")
        self.time_out({SUITE: "wait", ONE: "wait"}, *args)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO, "--where"]])
        # This wait times out too, in the launch after the first hang. It looks for a hang before the time, and
        # both hangs are shorter than the default limit.
        self.plan("One", 1)
        self.silence(SUITE, age=250)
        self.wait_again("--timeout", "1", code=124)
        self.silence(ONE, age=250)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO, "--where"], [ONE, TWO]])
        output = self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO, "--where"], [ONE, TWO], [TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n  {ONE}: Incomplete\n  {TWO}: Passed\n", output)
        config = self.base / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
        config /= "RimWorld/Mods/Mod/Configs/TestPlanConfig.xml"
        self.assertIn("<randSeed>7</randSeed>", config.read_text())

    def test_waiting_again_after_a_timeout_reports_runs_that_end_by_themselves(self):
        self.time_out({SUITE: "wait"}, *ALL)
        self.go_on()
        output = self.wait_again(code=0)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]])
        self.assertIn(f"  {SUITE}: Passed\n  {ONE}: Passed\n  {TWO}: Passed\n", output)
        # There is nothing left to go on with, only a result to print again.
        self.wait_again(code=0)
        self.assertEqual(len(self.launches()), 1)

    def test_waiting_again_can_have_another_limit(self):
        self.time_out({SUITE: "wait"}, "--hang-timeout", "0")
        self.silence(SUITE)
        self.wait_again("--hang-timeout", "200", code=2)
        self.assertEqual(self.launches(), [[SUITE]])

    def test_waiting_again_does_not_launch_a_game_that_was_stopped_on_purpose(self):
        self.time_out({SUITE: "wait"}, *ALL)
        self.finish(self.start("run_tests.sh", "--stop", "1.7"), 0)
        self.wait_again(code=2)
        self.assertEqual(len(self.launches()), 1)

    def test_waiting_again_leaves_the_other_runs_out_while_another_game_runs(self):
        self.time_out({SUITE: "wait, then crash"}, *ALL)
        common = self.base / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
        lock = open(common / "RimWorld/Mods/.game-lock", "a")
        self.addCleanup(lock.close)
        self.go_on()
        # The launch has the lock until the game has exited.
        fcntl.flock(lock, fcntl.LOCK_EX)
        output = self.wait_again("--timeout", "1", code=2)
        self.assertEqual(len(self.launches()), 1)
        self.assertIn("another game is running", output)
        self.assertIn(f"Not started: {ONE}, {TWO}\n", output)

    def test_another_launch_forgets_the_run_that_timed_out(self):
        self.time_out({SUITE: "wait"}, *ALL)
        self.finish(self.start("run_tests.sh", "--stop", "1.7"), 0)
        # The launcher exits after the game, and holds the game lock until then.
        self.finish(self.start("wait_for_game.sh"), 0)
        self.write(self.base / "behavior", json.dumps({SUITE: "crash"}))
        self.finish(self.start("gabs-launch.sh", "--rimworld-version", "1.7", "--test"), 3)
        self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [SUITE]])

    def test_waiting_after_run_tests_was_killed_goes_on_with_the_run(self):
        self.plan("One", 1)
        process = self.start_tests({SUITE: "wait", ONE: "wait"}, *ALL, "--hang-timeout", "200")
        self.wait_for_game(SUITE)
        self.kill(process)
        self.silence(SUITE, age=250)
        # The wait is killed too, in the launch after the first hang.
        process = self.start("wait_for_test_runner.sh", "1.7")
        self.wait_for_game(ONE)
        self.kill(process)
        self.silence(ONE, age=250)
        output = self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO], [TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n  {ONE}: Incomplete\n  {TWO}: Passed\n", output)

    def test_waiting_after_everything_was_killed_launches_the_runs_that_are_left(self):
        process = self.start_tests({SUITE: "wait"}, *ALL)
        self.wait_for_game(SUITE)
        self.kill(process)
        self.kill_launch()
        output = self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n  {ONE}: Passed\n  {TWO}: Passed\n", output)

    def test_waiting_after_everything_was_killed_long_ago_finds_no_hang(self):
        process = self.start_tests({SUITE: "wait"})
        self.wait_for_game(SUITE)
        self.kill(process)
        self.kill_launch()
        self.silence(SUITE)
        output = self.wait_again(code=2)
        self.assertNotIn("The game hangs", output)
        self.assertIn("its launcher was killed", output)
        # The next wait has the same result.
        self.assertIn("its launcher was killed", self.wait_again(code=2))
        self.assertEqual(self.launches(), [[SUITE]])

    def test_waiting_after_a_build_was_killed_launches_all_runs(self):
        # Leaves a Test.log in which all the runs have started.
        self.run_tests({}, *ALL, code=0)
        self.write(self.base / "endless build", "")
        process = self.start("run_tests.sh", *ALL, "1.7")
        self.wait_for_file(self.base / "building")
        self.kill(process)
        self.kill_launch()
        (self.base / "endless build").unlink()
        output = self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]] * 2)
        self.assertIn(f"  {SUITE}: Passed\n  {ONE}: Passed\n  {TWO}: Passed\n", output)

    def kill_everything_in_a_loading_launch(self, number, behavior):
        """Starts a test run and kills it and its game while the game loads in the launch with that number."""
        process = self.start_tests({**behavior, "wait while loading": [number]}, *ALL)
        self.wait_for_game("loading")
        self.kill(process)
        self.kill_launch()

    def test_a_launch_that_was_killed_after_a_crash_while_loading_is_repeated(self):
        self.kill_everything_in_a_loading_launch(2, {"crash while loading": [1]})
        output = self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]] * 3)
        self.assertIn(f"  {SUITE}: Passed\n  {ONE}: Passed\n  {TWO}: Passed\n", output)

    def test_a_crash_while_loading_after_a_launch_that_was_killed_is_repeated(self):
        self.kill_everything_in_a_loading_launch(1, {"crash while loading": [2]})
        output = self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]] * 3)
        self.assertIn(f"  {SUITE}: Passed\n  {ONE}: Passed\n  {TWO}: Passed\n", output)

    def test_crashes_while_loading_before_and_after_a_launch_that_was_killed_are_two(self):
        self.kill_everything_in_a_loading_launch(2, {"crash while loading": [1, 3]})
        self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]] * 3)

    def start_a_plan_that_changes_the_config(self, script, *args):
        """Starts a test plan whose game waits once it has changed the config."""
        self.write(self.mods_config, OWN_MODS)
        self.write(self.prefs, "<runInBackground>False</runInBackground>")
        self.write(self.base / "behavior", json.dumps({ONE: "wait", "mods of plans": "the plan's mods"}))
        process = self.start(script, *args)
        self.wait_for_game(ONE)
        self.assertEqual(self.mods_config.read_text(), "the plan's mods")
        return process

    def wait_for_the_rest_of_a_game(self, *args):
        """Starts to wait for a game that waits, lets it go on once the wait has looked at it several times, and
        returns the output of the wait."""
        process = self.start("wait_for_test_runner.sh", *args, "1.7")
        self.wait_for_polls()
        self.go_on()
        return self.finish(process, 0)

    def kill_a_plan_that_changed_the_config(self, *plans):
        """Leaves the instance's config as a test plan and its launcher had it when all were killed."""
        args = [arg for plan in plans or ("One", "Two") for arg in ("--plan", plan)]
        self.kill(self.start_a_plan_that_changes_the_config("run_tests.sh", *args, "1.7"))
        self.kill_launch()
        self.assertEqual(self.mods_config.read_text(), "the plan's mods")
        self.assertIn("True", self.prefs.read_text())

    def assert_config_was_restored(self):
        self.assertEqual((self.base / "mods at start").read_text(), OWN_MODS)
        self.assertFalse((self.save_dir / "restore-config").exists())
        self.assertEqual(self.mods_config.read_text(), OWN_MODS)
        self.assertEqual(self.prefs.read_text(), "<runInBackground>False</runInBackground>")

    def test_the_next_test_run_restores_the_config_that_a_killed_launch_left(self):
        self.kill_a_plan_that_changed_the_config()
        output = self.run_tests({}, code=0)
        self.assertIn(f"{self.mods_config}.replaced", output)
        self.assert_config_was_restored()
        self.assertEqual((self.save_dir / "Config/ModsConfig.xml.replaced").read_text(), "the plan's mods")

    def test_the_launch_of_a_wait_restores_the_config_that_a_killed_launch_left(self):
        self.kill_a_plan_that_changed_the_config()
        self.wait_again(code=2)
        self.assertEqual(self.launches(), [[ONE, TWO], [TWO]])
        self.assert_config_was_restored()

    def test_a_wait_that_launches_nothing_restores_the_config_that_a_killed_launch_left(self):
        self.kill_a_plan_that_changed_the_config("One")
        self.wait_again(code=2)
        self.assertEqual(self.launches(), [[ONE]])
        self.assert_config_was_restored()

    def test_a_wait_restores_the_config_that_a_killed_launch_through_gabs_left(self):
        args = ("--rimworld-version", "1.7", "--test-plan", "One")
        self.kill(self.start_a_plan_that_changes_the_config("gabs-launch.sh", *args))
        self.wait_again("--plan", code=2)
        self.assertEqual(self.launches(), [[ONE]])
        self.assert_config_was_restored()

    def test_a_wait_restores_the_config_after_a_game_that_outlived_its_launcher(self):
        process = self.start_a_plan_that_changes_the_config("run_tests.sh", "--plan", "One", "1.7")
        self.kill(process)
        self.kill_launcher_only()
        self.wait_for_the_rest_of_a_game()
        self.assert_config_was_restored()

    def start_a_plan_through_gabs_and_kill_only_its_launcher(self):
        args = ("--rimworld-version", "1.7", "--test-plan", "One")
        process = self.start_a_plan_that_changes_the_config("gabs-launch.sh", *args)
        # The launcher also has a subshell, which has the same command line.
        command = ["pgrep", "-g", str(process.pid), "-f", "gabs-launch.sh"]
        for pid in subprocess.run(command, capture_output=True, text=True).stdout.split():
            os.kill(int(pid), signal.SIGKILL)
        self.assertEqual(self.mods_config.read_text(), "the plan's mods")

    def test_a_wait_restores_the_config_after_a_game_through_gabs_that_outlived_its_launcher(self):
        self.start_a_plan_through_gabs_and_kill_only_its_launcher()
        output = self.wait_for_the_rest_of_a_game("--plan")
        self.assertIn(f"{self.mods_config}.replaced", output)
        self.assert_config_was_restored()

    def test_a_wait_ends_when_the_launcher_through_gabs_has_restored_the_config(self):
        args = ("--rimworld-version", "1.7", "--test-plan", "One")
        launcher = self.start_a_plan_that_changes_the_config("gabs-launch.sh", *args)
        output = self.wait_for_the_rest_of_a_game("--plan")
        self.assertNotIn(".replaced", output)
        self.assert_config_was_restored()
        self.finish(launcher, 0)

    def test_a_live_session_restores_the_config_that_a_killed_launch_left(self):
        self.kill_a_plan_that_changed_the_config()
        self.finish(self.start("gabs-launch.sh", "--rimworld-version", "1.7"), 0)
        self.assert_config_was_restored()

    def test_a_config_edited_after_a_launch_that_ended_stays(self):
        self.write(self.mods_config, OWN_MODS)
        self.write(self.prefs, "<runInBackground>False</runInBackground>")
        self.run_tests({"mods of plans": "the plan's mods"}, "--plan", "One", code=0)
        self.assert_config_was_restored()
        self.write(self.mods_config, EDITED_MODS)
        self.write(self.prefs, "<runInBackground>True</runInBackground>")
        self.run_tests({}, code=0)
        self.assertEqual((self.base / "mods at start").read_text(), EDITED_MODS)
        self.assertEqual(self.mods_config.read_text(), EDITED_MODS)
        self.assertIn("True", self.prefs.read_text())

    def test_a_launch_through_gabs_ends_when_everything_was_killed(self):
        self.write(self.base / "behavior", json.dumps({SUITE: "wait"}))
        launcher = self.start("gabs-launch.sh", "--rimworld-version", "1.7", "--test")
        self.wait_for_game(SUITE)
        self.kill(launcher)
        self.assertIn("its launcher was killed", self.wait_again(code=2))
        self.assertEqual(self.launches(), [[SUITE]])

    def test_a_long_build_of_a_mod_behind_a_link_is_waited_for(self):
        link = self.base / "Link"
        link.symlink_to(self.mod)
        self.mod = link
        self.save_dir = link / ".savedatafolder/1.7"
        self.write(self.base / "endless build", "")
        process = self.start_tests({})
        self.wait_for_file(self.base / "building")
        self.wait_for_polls()
        self.assertNotIn("Launching the game again", self.kill(process))

    def test_a_game_that_outlives_its_launcher_is_waited_for(self):
        process = self.start_tests({SUITE: "wait"}, *ALL)
        self.wait_for_game(SUITE)
        self.kill(process)
        self.kill_launcher_only()
        output = self.wait_for_the_rest_of_a_game()
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]])
        self.assertIn(f"  {SUITE}: Passed\n  {ONE}: Passed\n  {TWO}: Passed\n", output)

    def test_a_wait_next_to_run_tests_leaves_the_launches_to_it(self):
        process = self.start_tests({SUITE: "wait"}, *ALL)
        self.wait_for_game(SUITE)
        self.assertIn("Another run_tests.sh", self.wait_again("--timeout", "1", code=124))
        wait = self.start("wait_for_test_runner.sh", "1.7")
        self.silence(SUITE)
        output = self.finish(wait, 2)
        self.finish(process, 2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n  {ONE}: Passed\n  {TWO}: Passed\n", output)

    def test_a_game_is_launched_once_more_across_waits(self):
        process = self.start_tests({"crash while loading": [1], "wait while loading": [2]}, *ALL)
        self.wait_for_game("loading")
        self.kill(process)
        self.silence("loading")
        self.wait_again(code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]] * 2)

    def test_a_hang_in_a_launch_through_gabs_is_found_without_an_option(self):
        self.write(self.base / "behavior", json.dumps({SUITE: "wait"}))
        launcher = self.start("gabs-launch.sh", "--rimworld-version", "1.7", "--test")
        self.silence(SUITE)
        self.wait_again("--hang-timeout", "0", "--timeout", "1", code=124)
        self.assertIn("games_stop", self.wait_again("--timeout", "1", code=8))
        self.finish(self.start("run_tests.sh", "--stop", "1.7"), 0)
        launcher.communicate(timeout=LIMIT)
        self.assertEqual(self.launches(), [[SUITE]])

    def test_there_has_to_be_a_run_to_go_on_with(self):
        self.finish(self.start("run_tests.sh", "--continue", "1.7"), 4)
        self.assertEqual(self.launches(), [])

    def test_a_game_that_was_stopped_on_purpose_is_not_launched_again(self):
        process = self.start_tests({SUITE: "wait"}, *ALL)
        self.wait_for_game(SUITE)
        self.finish(self.start("run_tests.sh", "--stop", "1.7"), 0)
        self.finish(process, 2)
        self.assertEqual(len(self.launches()), 1)

    def test_the_limits_have_to_be_numbers(self):
        for option in ("--timeout", "--hang-timeout"):
            with self.subTest(option=option):
                self.run_tests({}, option, "soon", code=4)
                self.assertEqual(self.launches(), [])

    def test_plans_that_devtools_would_refuse_start_nothing(self):
        clash = "can't run in the same launch, since their child logs have the same name"
        for first, second, message in (
            ("One", "One", "Test plan One is given more than once"),
            ("One", "one", "Test plan one is given more than once"),
            ("My plan", "My_plan", f"Test plans My plan and My_plan {clash}"),
            ("My plan", "my/plan", f"Test plans My plan and my/plan {clash}"),
        ):
            with self.subTest(first=first, second=second):
                plans = ("--plan", first, "--plan", "Two", "--plan", second)
                output = self.run_tests({}, *plans, code=4)
                self.assertIn(message, output)
                self.assertEqual(self.launches(), [])
                self.assertEqual(os.listdir(self.save_dir), ["Config"])

    def test_a_mod_that_is_not_in_the_mod_list_starts_nothing(self):
        # With _steam, the game would load the Workshop's copy, which has no tests.
        for mods in (None, "<li>test.mod.other</li><li>a.test.mod</li><li>testXmod</li>", "<li>test.mod_steam</li>"):
            for framework in ("DevTools", "RimTestRedux"):
                with self.subTest(mods=mods, framework=framework):
                    self.write(self.mod / "Source/Mod.Tests/Mod.Tests.csproj", f"{framework}.csproj")
                    self.mods_config.unlink(missing_ok=True)
                    if mods:
                        self.write(self.mods_config, mods)
                    output = self.run_tests({}, "--timeout", "5", code=4)
                    self.assertIn(str(self.mods_config), output)
                    self.assertIn("test.mod", output)
                    self.assertEqual(self.launches(), [])
                    self.assertEqual(os.listdir(self.save_dir), ["Config"])

    def test_a_test_plan_needs_the_mod_in_the_mod_list_of_the_game_that_starts_it(self):
        self.plan("One", 900)
        self.write(self.mods_config, "<li>test.other</li>")
        self.run_tests({}, "--plan", "One", code=4)
        self.assertEqual(self.launches(), [])
        # The plan's own list is for the games of its jobs.
        self.write(self.mods_config, OWN_MODS)
        self.run_tests({"mods of plans": "the plan's mods"}, "--plan", "One", "--plan", "Two", code=0)
        self.assertEqual(self.launches(), [[ONE, TWO]])

    def test_the_mod_list_can_have_the_mods_id_in_another_case(self):
        self.write(self.mods_config, "<activeMods>\n    <li>Test.Mod</li>\n</activeMods>")
        self.run_tests({}, code=0)

    def test_plans_whose_logs_have_different_names_run_together(self):
        names = ("My plan", "My-plan", "My.plan", "Myplan", "My plan 2")
        self.run_tests({}, *(arg for name in names for arg in ("--plan", name)), code=0)
        self.assertEqual(self.launches(), [[f"test plan {name}" for name in names]])


# How many tests run at a time, whatever the number of processors, since they mostly wait.
AT_A_TIME = 8


def run_test(name):
    command = [sys.executable, __file__, f"{Relaunch.__name__}.{name}"]
    return subprocess.run(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )


def run_all():
    """Runs each test in a process of its own, prints the output of those that fail, and returns the exit code."""
    names = unittest.defaultTestLoader.getTestCaseNames(Relaunch)
    failed = 0
    with ThreadPoolExecutor(AT_A_TIME) as pool:
        for name, result in zip(names, pool.map(run_test, names), strict=True):
            if result.returncode != 0:
                failed += 1
                print(f"FAIL  {name}\n{result.stdout}", flush=True)
    print(f"Ran {len(names)} tests, of which {failed} failed")
    return 1 if failed or not names else 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        unittest.main()
    sys.exit(run_all())
