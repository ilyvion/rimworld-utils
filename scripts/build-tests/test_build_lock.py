#!/usr/bin/env python3
"""Tests that build.sh, run_unit_tests.sh and commands run by with_build_lock.sh compile one at a time, on
throwaway mods with a fake dotnet command.

Usage: scripts/build-tests/test_build_lock.py
"""

import os
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

# Records when a build starts and ends. The build of a mod with a file named slow lasts until the file is
# gone, and that of a mod with a file named broken fails. Leaves a process running, like the real one's
# build servers.
FAKE_DOTNET = """#!/usr/bin/env bash
[[ "$1" == build ]] || exit 0
mod=$(basename "$PWD")
echo "$*" >>"$FAKE_BASE/arguments"
echo "$mod starts" >>"$FAKE_BASE/builds"
sleep 60 </dev/null >/dev/null 2>&1 &
echo $! >>"$FAKE_BASE/servers"
while [[ -e slow ]]; do sleep 0.05; done
echo "$mod ends" >>"$FAKE_BASE/builds"
[[ ! -e broken ]]
"""

BUILD = ("scripts/build.sh", "1.7")
RELEASE = ("scripts/build.sh", "--release", "1.7")
COMMAND = ("scripts/with_build_lock.sh", "dotnet", "build")
UNIT_TESTS = ("scripts/run_unit_tests.sh", "--standard-dotnet", "1.7")


class BuildLock(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.addCleanup(self.stop_servers)
        self.write("bin/dotnet", FAKE_DOTNET).chmod(0o755)
        for name in ("First", "Second"):
            self.write(f"{name}/About/About.xml", f"<packageId>test.{name}</packageId>")
            self.write(
                f"{name}/.vscode/build_config.sh", f"MOD_NAME={name}\nTARGET='{self.base}/Mods/{name}'\n"
            )
            self.write(f"{name}/1.7/Assemblies/{name}.dll", "")
            self.write(f"{name}/Source/{name}.UnitTests/{name}.UnitTests.csproj", 'Include="xunit"')
            (self.base / name / "scripts").symlink_to(SCRIPTS)

    def write(self, path, text):
        path = self.base / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def stop_servers(self):
        servers = self.base / "servers"
        for pid in servers.read_text().split() if servers.exists() else []:
            os.kill(int(pid), signal.SIGTERM)

    def start(self, mod, command):
        """Starts a script in a mod's folder, with its output in <mod>.log."""
        unset = ("OBJ_DIR", "REBUILD", "REFS_DIR", "INSTALL_LOCK_FD", "TEST_PLAN")
        with open(self.base / f"{mod}.log", "w", encoding="utf-8") as log:
            process = subprocess.Popen(
                command,
                cwd=self.base / mod,
                env={
                    **{key: value for key, value in os.environ.items() if key not in unset},
                    "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                    "HOME": str(self.base / "home"),
                    "FAKE_BASE": str(self.base),
                },
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def output(self, mod):
        return (self.base / f"{mod}.log").read_text(encoding="utf-8")

    def builds(self):
        builds = self.base / "builds"
        return builds.read_text().splitlines() if builds.exists() else []

    def wait_for_build(self, line):
        deadline = time.monotonic() + 15
        while line not in self.builds():
            self.assertLess(time.monotonic(), deadline, f"no '{line}' in {self.builds()}")
            time.sleep(0.05)

    def assert_waits(self, first, second):
        """Runs the second command while the first one's build is still going on."""
        slow = self.write("First/slow", "")
        one = self.start("First", first)
        self.wait_for_build("First starts")
        two = self.start("Second", second)
        time.sleep(1)
        self.assertEqual(self.builds(), ["First starts"], "the second build didn't wait")
        slow.unlink()
        self.assertEqual((one.wait(15), two.wait(15)), (0, 0), self.output("First") + self.output("Second"))
        self.assertEqual(self.builds(), ["First starts", "First ends", "Second starts", "Second ends"])
        self.assertRegex(self.output("Second"), r"(?m)^Waiting for another build to finish: .*/First\b")
        self.assertNotIn("Waiting", self.output("First"))

    def test_a_build_waits_for_another_mods_build(self):
        self.assert_waits(BUILD, BUILD)

    def test_a_build_waits_for_the_build_of_unit_tests(self):
        self.assert_waits(UNIT_TESTS, BUILD)

    def test_the_build_of_unit_tests_waits_for_a_build(self):
        self.assert_waits(BUILD, UNIT_TESTS)

    def test_a_release_build_waits_and_installs_nothing(self):
        self.assert_waits(BUILD, RELEASE)
        arguments = (self.base / "arguments").read_text().splitlines()
        self.assertIn("--configuration Debug", arguments[0])
        self.assertIn("--configuration Release", arguments[1])
        self.assertTrue((self.base / "Mods/First").exists())
        self.assertFalse((self.base / "Mods/Second").exists())

    def test_a_command_waits_for_a_build_and_the_other_way_round(self):
        self.assert_waits(BUILD, COMMAND)
        (self.base / "builds").unlink()
        self.assert_waits(COMMAND, BUILD)

    def test_a_command_gets_its_arguments_and_returns_its_exit_code(self):
        command = ("scripts/with_build_lock.sh", "bash", "-c", 'echo "<$1>"; exit 7', "bash", "two words")
        self.assertEqual(self.start("First", command).wait(15), 7)
        self.assertEqual(self.output("First"), "<two words>\n")

    def test_a_failed_build_fails_the_script_and_holds_nothing_back(self):
        self.write("First/broken", "")
        for command in (BUILD, RELEASE, COMMAND, UNIT_TESTS):
            with self.subTest(command[0]):
                self.assertEqual(self.start("First", command).wait(15), 1, self.output("First"))
                self.assertFalse((self.base / "Mods/First").exists())
                self.assertEqual(self.start("Second", command).wait(15), 0, self.output("Second"))
                self.assertNotIn("Waiting", self.output("Second"))


if __name__ == "__main__":
    unittest.main()
