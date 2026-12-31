#!/usr/bin/env python3
"""Tests that run_tests.sh launches the game again for the test runs that a crash or hang left out.

Runs it on a throwaway mod with a fake Steam install, game and dotnet.

Usage: scripts/launch-tests/test_relaunch.py
"""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

# Plays the part of the game: does the test runs that its arguments ask for, each with one test. What a
# run does instead of passing is in the file "behavior", by its name.
FAKE_GAME = """#!/usr/bin/env python3
import json, os, signal, sys, time
from pathlib import Path

args = sys.argv[1:]
base = Path(os.environ["FAKE_BASE"])
save = Path(next(a.split("=", 1)[1] for a in args if a.startswith("-savedatafolder=")))
behavior = json.loads((base / "behavior").read_text())
runs = []
for index, arg in enumerate(args):
    if arg == "--test":
        runs.append("unit tests")
    elif arg == "--test-plan":
        runs.append(f"test plan {args[index + 1]}")
with open(base / "launches", "a") as launches:
    launches.write(json.dumps([*runs, *(["--where"] if "--where" in args else [])]) + "\\n")
time.sleep(0.05)
print("Game with", *runs, flush=True)
if behavior.get("loading") == len((base / "launches").read_text().splitlines()):
    sys.exit(3)
results = []
with open(save / "Test.log", "w", buffering=1) as log:
    for index, run in enumerate(runs):
        if len(runs) > 1:
            log.write(f"Test run {index + 1} of {len(runs)}: {run}\\n\\n")
        log.write(f"Starting tests with seed: {index}\\n\\n")
        does = behavior.get(run, "Passed")
        if does == "crash":
            sys.exit(3)
        if does == "hang":
            time.sleep(60)
        if does == "hang until told to quit":
            quits = []
            signal.signal(signal.SIGTERM, lambda *_: quits.append(True))
            while not quits:
                time.sleep(0.05)
            does = "Passed"
        if does == "slow":
            time.sleep(4)
            does = "Passed"
        log.write(f"[{does}]    FooTests (1 ms)\\n--\\t[{does}]    A (1 ms)\\n\\n")
        log.write(f"Test runner finished. Result: {does}\\n")
        if run != "unit tests":
            log.write(f"[{does}]    Job (9 ms)\\n--\\t[{does}]    WaitForProcess (9 ms)\\n\\n")
            log.write(f"Test plan finished. Result: {does}\\n")
        results.append(does)
    total = "Failed" if "Failed" in results else "Passed"
    if len(runs) > 1:
        log.write(f"All test runs finished. Result: {total}\\n")
"""

FAKES = {
    "flatpak": FAKE_GAME,
    "flatpak-spawn": '#!/usr/bin/env bash\nshift\nexec "$@"\n',
    "dotnet": "#!/usr/bin/env bash\n",
    "pgrep": '#!/usr/bin/env bash\nif [[ "$*" == *"-x steam" ]]; then echo 4321; else exec '
    f'{shutil.which("pgrep")} "$@"; fi\n',
}

ALL = ("--suite", "--plan", "One", "--plan", "Two")
SUITE, ONE, TWO = "unit tests", "test plan One", "test plan Two"


class Relaunch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="relaunch.", ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.mod = self.base / "Mod"
        self.save_dir = self.mod / ".savedatafolder/1.7"
        self.earlier = self.save_dir / "earlier-launches"
        common = self.base / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
        for name, text in FAKES.items():
            self.write(self.base / "bin" / name, text)
        self.write(common / "RimWorld/Version.txt", "1.7.1 rev1\n")
        self.write(common / "RimWorld/RimWorld", "")
        self.write(self.mod / "About/About.xml", "<packageId>test.mod</packageId>\n")
        self.write(self.mod / ".vscode/build_config.sh", "MOD_NAME=Mod\n")
        self.write(self.mod / "Source/Mod.Tests/Mod.Tests.csproj", "DevTools.csproj")
        self.write(self.mod / "1.7/Assemblies/Mod.dll", "")
        (self.mod / "scripts").symlink_to(SCRIPTS)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def start(self, script, *args):
        unset = ("OBJ_DIR", "GABP_SERVER_PORT", "TEST_RAND_SEED", "STEAM_COMMON", "GAMES_DIR", "GAME_LOCK_FD")
        return subprocess.Popen(
            [f"scripts/{script}", *args],
            cwd=self.mod,
            env={
                **{key: value for key, value in os.environ.items() if key not in unset},
                "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "FAKE_BASE": str(self.base),
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def finish(self, process, code):
        output, _ = process.communicate(timeout=50)
        self.assertEqual(process.returncode, code, output)
        return output

    def run_tests(self, behavior, *args, code):
        self.write(self.base / "behavior", json.dumps(behavior))
        (self.base / "launches").unlink(missing_ok=True)
        return self.finish(self.start("run_tests.sh", *args, "1.7"), code)

    def launches(self):
        file = self.base / "launches"
        return [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []

    def recorded(self):
        history = self.mod / ".savedatafolder/test-history.jsonl"
        return [json.loads(line).get("plan") for line in history.read_text().splitlines()]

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

    def test_each_crash_leads_to_another_launch(self):
        output = self.run_tests({SUITE: "crash", ONE: "crash"}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO], [TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n  {ONE}: Incomplete\n  {TWO}: Passed\n", output)

    def test_nothing_is_launched_again_when_no_run_is_left(self):
        for behavior, code in (({TWO: "crash"}, 2), ({ONE: "Failed"}, 1), ({}, 0)):
            with self.subTest(behavior=behavior):
                self.run_tests(behavior, *ALL, code=code)
                self.assertEqual(self.launches(), [[SUITE, ONE, TWO]])

    def test_nothing_is_launched_again_when_the_game_never_reached_the_tests(self):
        self.run_tests({"loading": 1}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]])
        # A second launch that doesn't get there either is the last one.
        output = self.run_tests({SUITE: "crash", "loading": 2}, *ALL, code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n", output)

    def test_the_next_call_forgets_the_earlier_launches(self):
        self.run_tests({SUITE: "crash"}, *ALL, code=2)
        output = self.run_tests({}, *ALL, code=0)
        self.assertFalse(self.earlier.exists())
        self.assertIn(f"  {SUITE}: Passed\n", output)

    def test_a_hung_game_is_stopped_and_the_runs_after_it_launched(self):
        output = self.run_tests({SUITE: "hang"}, *ALL, "--hang-timeout", "1", code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n  {ONE}: Passed\n  {TWO}: Passed\n", output)

    def test_a_hung_game_cannot_go_on_with_the_next_run_while_it_is_stopped(self):
        output = self.run_tests({SUITE: "hang until told to quit"}, *ALL, "--hang-timeout", "1", code=2)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO], [ONE, TWO]])
        self.assertIn(f"  {SUITE}: Incomplete\n", output)

    def test_a_silent_plan_has_the_time_of_its_jobs_too(self):
        self.write(self.mod / "TestPlans/One.xml", "<timeOut>900</timeOut>")
        self.run_tests({ONE: "slow"}, *ALL, "--hang-timeout", "1", code=0)
        self.assertEqual(self.launches(), [[SUITE, ONE, TWO]])

    def test_a_hang_is_left_running_when_there_is_one_run_or_no_limit(self):
        for args in (("--hang-timeout", "1"), (*ALL, "--hang-timeout", "0")):
            with self.subTest(args=args):
                self.run_tests({SUITE: "hang"}, *args, "--timeout", "5", code=124)
                self.assertEqual(len(self.launches()), 1)
                self.finish(self.start("run_tests.sh", "--stop", "1.7"), 0)

    def test_a_game_that_was_stopped_on_purpose_is_not_launched_again(self):
        self.write(self.base / "behavior", json.dumps({SUITE: "hang"}))
        process = self.start("run_tests.sh", *ALL, "1.7")
        deadline = time.monotonic() + 20
        log = self.save_dir / "Test.log"
        while not (log.exists() and "Test run 1" in log.read_text()):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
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
                self.assertFalse(self.save_dir.exists())

    def test_plans_whose_logs_have_different_names_run_together(self):
        names = ("My plan", "My-plan", "My.plan", "Myplan", "My plan 2")
        self.run_tests({}, *(arg for name in names for arg in ("--plan", name)), code=0)
        self.assertEqual(self.launches(), [[f"test plan {name}" for name in names]])


if __name__ == "__main__":
    unittest.main()
