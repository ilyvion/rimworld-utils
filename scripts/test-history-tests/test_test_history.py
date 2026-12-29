#!/usr/bin/env python3
"""Tests the test history: what a DevTools run adds to it, and run_tests.sh --slowest.

Runs run_tests.sh on a throwaway mod with a fake Steam install, game and dotnet.

Usage: scripts/test-history-tests/test_test_history.py
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

FAKES = {
    # Plays the part of the game: writes the logs of a run, and commits, like a user who works on.
    "flatpak": """#!/usr/bin/env bash
for arg in "$@"; do
    [[ "$arg" != -savedatafolder=* ]] || save="${arg#*=}"
done
sleep 0.05
cp "$FAKE_BASE/Test.log" "$save/Test.log"
git -C "$FAKE_BASE/Mod" commit -q --allow-empty -m "During the run" 2>/dev/null
exit 0
""",
    "flatpak-spawn": '#!/usr/bin/env bash\nshift\nexec "$@"\n',
    "dotnet": "#!/usr/bin/env bash\n",
    "pgrep": '#!/usr/bin/env bash\nif [[ "$*" == *"-x steam" ]]; then echo 4321; else exec '
    f'{shutil.which("pgrep")} "$@"; fi\n',
}

PASSED = """12/28/2026 15:09

Starting tests with seed: 42

Generating world with string: oasis
[Passed]    FooTests (260 ms)
--\t[Passed]    Slow (250 ms)
--\t[Passed]    WithArguments(100, "a (1 ms) b") (10 ms)
--\t[Skipped]   Later (0 ms)

Tests finished in 6439 ms with 0 Failed, 2 Passed, 1 Skipped.
Test runner finished. Result: Passed
"""


class TestHistory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.mod = self.base / "Mod"
        self.save_dir = self.mod / ".savedatafolder/1.7"
        self.history = self.mod / ".savedatafolder/test-history.jsonl"
        common = (
            self.base
            / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
        )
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

    def run_script(self, script, *args):
        unset = ("OBJ_DIR", "GABP_SERVER_PORT", "TEST_RAND_SEED", "STEAM_COMMON", "GAMES_DIR", "GAME_LOCK_FD")
        return subprocess.run(
            [f"scripts/{script}", *args],
            cwd=self.mod,
            env={
                **{key: value for key, value in os.environ.items() if key not in unset},
                "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "FAKE_BASE": str(self.base),
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.invalid",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.invalid",
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )

    def run_tests(self, log, *args, code=0):
        self.write(self.base / "Test.log", log)
        result = self.run_script("run_tests.sh", *args, "1.7")
        self.assertEqual(result.returncode, code, result.stdout)
        self.assertNotIn("Warning", result.stdout)
        return result.stdout

    def records(self):
        if not self.history.exists():
            return []
        return [json.loads(line) for line in self.history.read_text().splitlines()]

    def git(self, *args):
        result = subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
            cwd=self.mod,
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()

    def test_a_run_adds_each_test_once(self):
        self.run_tests(PASSED)
        records = self.records()
        self.assertEqual(
            [(r["fixture"], r["test"], r["outcome"], r["ms"]) for r in records],
            [
                ("FooTests", "Slow", "Passed", 250),
                ("FooTests", 'WithArguments(100, "a (1 ms) b")', "Passed", 10),
                ("FooTests", "Later", "Skipped", 0),
            ],
        )
        for record in records:
            self.assertEqual((record["version"], record["seed"]), ("1.7", 42))
            self.assertNotIn("plan", record)
        self.assertEqual(len({record["started"] for record in records}), 1)
        # Waiting again for a run that has ended prints its result again.
        self.assertEqual(self.run_script("wait_for_test_runner.sh", "1.7").returncode, 0)
        self.assertEqual(len(self.records()), 3)
        self.run_tests(PASSED)
        self.assertEqual(len({record["started"] for record in self.records()}), 2)

    def test_the_commit_and_changes_are_those_at_the_launch(self):
        self.run_tests(PASSED)
        self.assertEqual({(r["commit"], r["dirty"]) for r in self.records()}, {(None, False)})
        self.git("init", "-q")
        self.git("add", ".", ":(exclude).savedatafolder")
        self.git("commit", "-q", "-m", "First")
        for notes in ("TODO.md", "Docs/OPPORTUNITIES.md.orig"):
            self.write(self.mod / notes, "")
        for dirty in (False, True):
            with self.subTest(dirty=dirty):
                self.history.unlink()
                if dirty:
                    self.write(self.mod / "Source/New.cs", "")
                commit = self.git("rev-parse", "HEAD")
                self.run_tests(PASSED)
                self.assertNotEqual(self.git("rev-parse", "HEAD"), commit)
                self.assertEqual({(r["commit"], r["dirty"]) for r in self.records()}, {(commit, dirty)})

    def fingerprint(self, *plan):
        """The fingerprint that a launch at this moment would record."""
        self.save_dir.mkdir(parents=True, exist_ok=True)
        result = self.run_script("test_history.py", "launch", str(self.save_dir), *plan)
        self.assertEqual(result.returncode, 0, result.stdout)
        return json.loads((self.save_dir / "test-launch.json").read_text())["fingerprint"]

    def commit_all(self, repository):
        self.git("init", "-q", str(repository))
        self.git("-C", str(repository), "add", ".")
        self.git("-C", str(repository), "commit", "-q", "-m", "All")

    def test_the_fingerprint_changes_only_with_the_code(self):
        self.assertIsNone(self.fingerprint())
        self.commit_all(self.mod)
        first = self.fingerprint()
        self.assertTrue(first)
        self.write(self.mod / "TODO.md", "Notes")
        self.assertEqual(self.fingerprint(), first)
        self.write(self.mod / "Source/New.cs", "// 1")
        second = self.fingerprint()
        self.write(self.mod / "Source/New.cs", "// 2")
        third = self.fingerprint()
        self.assertEqual(len({first, second, third}), 3)
        self.commit_all(self.mod)
        self.assertEqual(self.fingerprint(), third)
        self.run_tests(PASSED)
        self.assertEqual({r["fingerprint"] for r in self.records()}, {third})

    def test_the_fingerprint_changes_with_the_code_of_the_users_other_mods(self):
        about = (
            "<ModMetaData><packageId>{}</packageId><supportedVersions><li>1.7</li></supportedVersions>"
            "<modDependencies>{}</modDependencies></ModMetaData>"
        )
        needed = "<li><packageId>test.needed</packageId></li>"
        self.write(self.mod / "About/About.xml", about.format("test.mod", needed))
        self.write(
            self.save_dir / "Config/ModsConfig.xml",
            "<ModsConfigData><activeMods><li>test.listed</li></activeMods></ModsConfigData>",
        )
        self.write(
            self.mod / "TestPlans/Other.xml",
            "<TestPlans><plan><name>Other</name><mods><li>test.planned</li></mods></plan></TestPlans>",
        )
        self.commit_all(self.mod)
        for name in ("Needed", "Listed", "Planned", "Unused"):
            other = self.base / name
            self.write(other / "About/About.xml", about.format(f"test.{name.lower()}", ""))
            self.write(other / ".vscode/build_config.sh", f"MOD_NAME={name}\n")
            (other / "scripts").symlink_to(SCRIPTS)
            self.commit_all(other)
        for name, plan, changes in (
            ("Needed", [], True),
            ("Listed", [], True),
            ("Planned", [], False),
            ("Planned", ["Other"], True),
            ("Unused", ["Other"], False),
        ):
            with self.subTest(name=name, plan=plan):
                before = self.fingerprint(*plan)
                self.assertTrue(before)
                with open(self.base / name / "New.cs", "a", encoding="utf-8") as file:
                    file.write("// Changed\n")
                self.assertEqual(self.fingerprint(*plan) != before, changes)

    def test_failed_tests_and_those_before_a_crash_are_added(self):
        failed = (
            "Starting tests with seed: 7\n\n"
            "[Failed]    FooTests (3 ms)  AreEqual  Assertion failure. Values are not equal.\n"
            "Expected: Expected 5 == 4\n"
            "--\t[Failed]    A (1 ms)  AreEqual  Assertion failure. Took (5 ms)\n"
            "Expected: Expected 5 == 4\n  at Foo.A()\n"
            "--\t[Passed]    B (2 ms)\n\n"
        )
        expected = [("A", "Failed", 1), ("B", "Passed", 2)]
        self.run_tests(failed + "Test runner finished. Result: Failed\n", code=1)
        self.assertEqual([(r["test"], r["outcome"], r["ms"]) for r in self.records()], expected)
        self.history.unlink()
        self.run_tests(failed, code=2)
        self.assertEqual([(r["test"], r["outcome"], r["ms"]) for r in self.records()], expected)

    def test_a_fixture_that_fails_outside_its_tests_is_added_without_a_test(self):
        self.run_tests(
            "Starting tests with seed: 7\n\n"
            "[Failed]    BrokenSetUp (0 ms)  Test.Fail  Failed to set up BrokenSetUp!\n"
            "--\t[Skipped]   A (0 ms)\n\n"
            "[Failed]    BrokenTearDown (4 ms)  Test.Fail  Failed to tear down BrokenTearDown!\n"
            "--\t[Passed]    A (4 ms)\n\n"
            "[Failed]    FailedTest (2 ms)  AreEqual\n"
            "--\t[Passed]    A (1 ms)\n--\t[Failed]    B (1 ms)  AreEqual\n\n"
            "Test runner finished. Result: Failed\n",
            code=1,
        )
        self.assertEqual(
            [(r["fixture"], r["test"], r["outcome"], r["seed"]) for r in self.records()],
            [
                ("BrokenSetUp", None, "Failed", 7),
                ("BrokenSetUp", "A", "Skipped", 7),
                ("BrokenTearDown", None, "Failed", 7),
                ("BrokenTearDown", "A", "Passed", 7),
                ("FailedTest", "A", "Passed", 7),
                ("FailedTest", "B", "Failed", 7),
            ],
        )

    def test_a_plans_failed_job_is_not_a_failed_fixture(self):
        self.run_tests(
            "Starting tests with seed: 1\n\n[Failed]    FooTests (1 ms)  AreEqual\n"
            "--\t[Failed]    A (1 ms)  AreEqual\n\nTest runner finished. Result: Failed\n"
            "[Failed]    Alone (9 ms)  IsTrue\n--\t[Failed]    WaitForProcess (9 ms)  IsTrue\n\n"
            "Test plan finished. Result: Failed\n",
            "--plan",
            "Other",
            code=1,
        )
        self.assertEqual([(r["job"], r["fixture"], r["test"]) for r in self.records()], [("Alone", "FooTests", "A")])

    def test_a_plans_tests_name_their_job_and_seed(self):
        jobs = "".join(
            f"Starting tests with seed: {seed}\n\n[Passed]    FooTests (1 ms)\n--\t[Passed]    A (1 ms)\n\n"
            "Test runner finished. Result: Passed\n"
            f"[Passed]    {job} (18189 ms)\n--\t[Passed]    WaitForProcess (18189 ms)\n\n"
            for seed, job in ((1, "With Multiplayer"), (2, "Alone"))
        )
        self.run_tests(
            "Starting tests with seed: 9\n\n" + jobs + "Test plan finished. Result: Passed\n", "--plan", "Other"
        )
        self.assertEqual(
            [(r["plan"], r["job"], r["seed"], r["test"]) for r in self.records()],
            [("Other", "With Multiplayer", 1, "A"), ("Other", "Alone", 2, "A")],
        )

    def add(self, test, *durations, **values):
        with open(self.history, "a", encoding="utf-8") as history:
            for ms in durations:
                record = {
                    "started": "2026-12-28T10:00:00.000+00:00",
                    "version": "1.7",
                    "fixture": "FooTests",
                    "test": test,
                    "outcome": "Passed",
                    "ms": ms,
                    **values,
                }
                history.write(json.dumps(record) + "\n")

    def slowest(self):
        result = self.run_script("run_tests.sh", "--slowest", "1.7")
        self.assertEqual(result.returncode, 0, result.stdout)
        return [line.split(maxsplit=4) for line in result.stdout.splitlines()[2:]]

    def test_the_slowest_tests_come_first(self):
        self.save_dir.mkdir(parents=True)
        self.add("Spike", 5, 900, 5)
        self.add("Slow", 100, 120, 110)
        self.add("FasterNow", *[5000] * 10, *[7] * 10)
        self.add("Slow", 9000, outcome="Failed")
        self.add("Slow", 9000, version="1.6")
        self.add("Slow", 300, plan="Other", job="Alone")
        with open(self.history, "a", encoding="utf-8") as history:
            history.write('{"started": "2026-\n')
        self.assertEqual(
            self.slowest(),
            [
                ["300", "300", "1", "2026-12-28", "FooTests.Slow  (plan Other, job Alone)"],
                ["110", "110", "3", "2026-12-28", "FooTests.Slow"],
                ["7", "7", "10", "2026-12-28", "FooTests.FasterNow"],
                ["5", "5", "3", "2026-12-28", "FooTests.Spike"],
            ],
        )

    def test_only_the_20_slowest_are_listed(self):
        self.save_dir.mkdir(parents=True)
        for ms in range(1, 31):
            self.add(f"T{ms}", ms)
        self.assertEqual([row[0] for row in self.slowest()], [str(ms) for ms in range(30, 10, -1)])

    def test_without_recorded_runs_it_says_so(self):
        result = self.run_script("run_tests.sh", "--slowest", "1.7")
        self.assertEqual(result.returncode, 1)
        self.assertIn("No passed tests on RimWorld 1.7", result.stdout)

    def add_runs(self, test, outcomes, code="a", first_seed=1, same_runs=False, **values):
        """Adds a run for each letter of outcomes, such as "PF", with seeds that count up.

        With same_runs, adds the test to the runs of the previous call.
        """
        if not same_runs:
            self.minute = getattr(self, "minute", 0) + 1
        for index, outcome in enumerate(outcomes):
            self.add(
                test,
                1,
                started=f"2026-12-{index + 1:02}T10:{self.minute:02}:00.000+00:00",
                outcome={"P": "Passed", "F": "Failed", "S": "Skipped"}[outcome],
                seed=first_seed + index,
                **({"fingerprint": code} if code != "unrecorded" else {}),
                **values,
            )

    def flaky(self, code=0):
        result = self.run_script("run_tests.sh", "--flaky", "1.7")
        self.assertEqual(result.returncode, code, result.stdout)
        return result.stdout

    def test_only_tests_with_both_outcomes_for_the_same_code_are_flaky(self):
        self.save_dir.mkdir(parents=True)
        self.add_runs("Fixed", "FF", code="broken")
        self.add_runs("Fixed", "PP", code="fixed")
        self.add_runs("BeforeFingerprints", "PF", code="unrecorded")
        self.add_runs("NoCommit", "PF", code=None)
        self.add_runs("Skipped", "SF")
        self.add_runs("OtherVersion", "P")
        self.add_runs("OtherVersion", "F", version="1.6")
        self.add_runs("OtherJob", "P", plan="Other", job="One")
        self.add_runs("OtherJob", "F", plan="Other", job="Two")
        self.assertIn("ran more than once with the same code: 1\n", self.flaky(code=1))
        self.add_runs("Seldom", "PPPF", first_seed=10)
        self.add_runs("Seldom", "FFF", code="broken")
        self.add_runs("Often", "FPF", first_seed=20)
        self.assertEqual(
            [line.split(maxsplit=4) for line in self.flaky().splitlines()[2:]],
            [
                ["2", "of", "3", "2026-12-03", "FooTests.Often  (failed with seeds 22, 20)"],
                ["1", "of", "4", "2026-12-04", "FooTests.Seldom  (failed with seed 13)"],
            ],
        )

    def test_a_fixture_that_sometimes_fails_outside_its_tests_is_flaky(self):
        self.save_dir.mkdir(parents=True)
        self.add_runs("A", "PSP")
        self.add_runs(None, "SFS", same_runs=True)
        self.assertEqual(
            [line.split(maxsplit=4)[4] for line in self.flaky().splitlines()[2:]],
            ["FooTests (outside its tests)  (failed with seed 2)"],
        )

    def test_tests_with_the_same_name_in_one_run_are_not_flaky(self):
        self.save_dir.mkdir(parents=True)
        for _ in range(2):
            self.add_runs("A", "PP")
            self.add_runs("A", "FF", same_runs=True)
        self.flaky(code=1)

    def test_a_failed_run_says_how_often_its_failed_tests_failed_before(self):
        def log(*outcomes):
            lines = "".join(f"--\t[{outcome}]    {name} (1 ms)\n" for name, outcome in outcomes)
            return (
                f"Starting tests with seed: 99\n\n[Failed]    FooTests (1 ms)\n{lines}\n"
                "Test runner finished. Result: Failed\n"
            )

        self.commit_all(self.mod)
        first = self.run_tests(log(("New", "Failed"), ("B", "Failed")), code=1)
        self.assertNotIn("Recorded runs", first)
        self.history.unlink()
        self.add_runs("Old", "F" * 5, code="broken")
        self.add_runs("Old", "P" * 18, code="fixed", first_seed=6)
        self.add_runs("Old", "F", code="broken again", first_seed=24)
        self.add_runs("SameCode", "PF", code=self.fingerprint())
        output = self.run_tests(log(("New", "Failed"), ("Old", "Failed"), ("SameCode", "Failed")), code=1)
        expected = (
            "Recorded runs of the failed tests on RimWorld 1.7, this one included:\n"
            "  FooTests.SameCode: failed 2 of the last 3 runs, with seeds 99, 2; "
            "flaky: it both passed and failed with the same code\n"
            "  FooTests.Old: failed 2 of the last 20 runs, with seeds 99, 24\n"
            "Passed: 0, Failed: 3\n"
        )
        self.assertIn(expected, output)
        # Waiting again for the run prints the same.
        self.assertIn(expected, self.run_script("wait_for_test_runner.sh", "1.7").stdout)
        # Results that aren't in the history aren't mixed up with those of the newest recorded run.
        self.write(self.save_dir / "Test.log", log(("Old", "Failed")))
        self.assertNotIn("Recorded runs", self.run_script("wait_for_test_runner.sh", "1.7").stdout)


if __name__ == "__main__":
    unittest.main()
