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


if __name__ == "__main__":
    unittest.main()
