#!/usr/bin/env python3
"""Tests run_devtools_tests.sh with a copy of the scripts, a fake Steam install, game and dotnet, and a
DevTools checkout that has only file names.

Usage: scripts/devtools-tests-tests/test_run_devtools_tests.py
"""

import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

UTILS = Path(__file__).resolve().parents[2]
MOD = "DevToolsOwnTests"
TEST_FILES = ("RequireAssertions.cs", "Test_Retry.cs", "Test_TcpBridge.cs")

# Plays the part of the game: notes its arguments and mod list, writes the logs of a run, and stays open while
# there is a file named hold. A file named fail makes a test fail on the version that is in it.
FAKE_GAME = """#!/usr/bin/env python3
import os, sys, time
from pathlib import Path

args = sys.argv[1:]
base = Path(os.environ["FAKE_BASE"])
save = Path(next(a.split("=", 1)[1] for a in args if a.startswith("-savedatafolder=")))
(base / f"args-{save.name}").write_text("\\n".join(args))
(base / f"mods-{save.name}").write_text((save / "Config/ModsConfig.xml").read_text())
if "-logfile" in args:
    (save / "Player.log").write_text("the game's log\\n")
time.sleep(0.05)
with open(base / "events", "a") as events:
    events.write(f"started {save.name}\\n")
while (base / "hold").exists():
    time.sleep(0.05)
fail = base / "fail"
failed = fail.exists() and fail.read_text() == save.name
(save / "Test.log").write_text(
    ("[Failed]    Test_Retry (1 ms)  broken on purpose\\n" if failed else "")
    + f"Test runner finished. Result: {'Failed' if failed else 'Passed'}\\n"
)
with open(base / "events", "a") as events:
    events.write(f"exited {save.name}\\n")
"""

# Keeps a copy of the mod as it is built, and waits while there is a file named hold-build.
FAKE_DOTNET = """#!/usr/bin/env bash
version="$(sed -E 's/.*RimWorldVersion=([0-9.]+).*/\\1/' <<<"$*")"
cp -R "$PWD" "$FAKE_BASE/built-$version"
echo "building $version" >>"$FAKE_BASE/events"
while [[ -e "$FAKE_BASE/hold-build" ]]; do sleep 0.05; done
mkdir -p "$version/Assemblies"
touch "$version/Assemblies/Test_DevTools.dll" "$version/Assemblies/DevTools.dll"
"""

FAKES = {
    "flatpak": FAKE_GAME,
    "flatpak-spawn": '#!/usr/bin/env bash\nshift\nexec "$@"\n',
    "gamescope": '#!/usr/bin/env bash\nwhile [[ "$1" != -- ]]; do shift; done\nshift\n"$@"\n',
    "dotnet": FAKE_DOTNET,
    "pgrep": '#!/usr/bin/env bash\nif [[ "$*" == *"-x steam" ]]; then echo 4321; else exec '
    f'{shutil.which("pgrep")} "$@"; fi\n',
}


class RunDevToolsTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="devtools-tests-tests.")).resolve()
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.utils = self.base / "rimworld-utils"
        shutil.copytree(
            UTILS / "scripts", self.utils / "scripts", ignore=shutil.ignore_patterns("*-tests", "__pycache__")
        )
        for name in ("Common.props", "Common.targets", "globalusings.cs", "GlobalSuppressions.cs"):
            shutil.copy(UTILS / name, self.utils / name)
        for name, text in FAKES.items():
            self.write(self.base / "bin" / name, text)
        common = self.base / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
        self.mods = common / "RimWorld/Mods"
        self.mods.mkdir(parents=True)
        for game, version, executable in (
            (common / "RimWorld", "1.7.1 rev1", "RimWorld"),
            (self.utils / "Games/1.6/RimWorld", "1.6.1 rev1", "RimWorldLinux"),
        ):
            self.write(game / "Version.txt", f"{version}\n")
            self.write(game / executable, "")
            for folder, package in (("Core", "Ludeon.RimWorld"), ("Royalty", "Ludeon.RimWorld.Royalty")):
                self.about(game / "Data" / folder, package)
        self.about(self.mods / "Harmony", "brrainz.harmony")
        self.devtools = self.base / "Third-Party/DevTools"
        self.write(self.devtools / "DevTools/DevTools.csproj", "<Project />")
        for name in TEST_FILES:
            self.write(self.devtools / "Test_DevTools" / name, "")
        self.mod = self.base / ".devtools-own-tests"
        self.logs = self.base / "tmp"
        self.logs.mkdir()
        self.processes = []
        self.addCleanup(self.stop_everything)

    def stop_everything(self):
        for name in ("hold", "hold-build"):
            (self.base / name).unlink(missing_ok=True)
        for process in self.processes:
            process.communicate(timeout=60)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def about(self, folder, package):
        self.write(folder / "About/About.xml", f"<ModMetaData><packageId>{package}</packageId></ModMetaData>")

    def environment(self):
        unset = ("OBJ_DIR", "GABP_SERVER_PORT", "TEST_RAND_SEED", "STEAM_COMMON", "GAMES_DIR", "GAME_LOCK_FD")
        return {
            **{key: value for key, value in os.environ.items() if key not in unset},
            "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.base / "home"),
            "TMPDIR": str(self.logs),
            "FAKE_BASE": str(self.base),
        }

    def start(self, *args):
        process = subprocess.Popen(
            [self.utils / "scripts/run_devtools_tests.sh", *args],
            cwd=self.base,
            env=self.environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.processes.append(process)
        return process

    def run_script(self, *args, code=0):
        process = self.start(*args)
        output, _ = process.communicate(timeout=90)
        self.assertEqual(process.returncode, code, output)
        return output

    def events(self):
        file = self.base / "events"
        return file.read_text().splitlines() if file.exists() else []

    def wait_for(self, event):
        deadline = time.monotonic() + 30
        while event not in self.events():
            self.assertLess(time.monotonic(), deadline, f"no '{event}'")
            time.sleep(0.05)

    def assert_nothing_left(self):
        self.assertFalse(self.mod.exists(), "the temporary mod is still there")
        self.assertFalse((self.mods / MOD).exists(), "the mod is still installed")

    def test_both_versions_run_and_nothing_is_left(self):
        output = self.run_script("--filter", "class == Test_Retry", "--seed", "7")
        self.assertIn("RimWorld 1.7: passed\nRimWorld 1.6: passed\n", output)
        self.assertNotIn("getcwd", output)
        self.assertEqual([event for event in self.events() if event.startswith("exited")], ["exited 1.7", "exited 1.6"])
        for version in ("1.6", "1.7"):
            args = (self.base / f"args-{version}").read_text().split("\n")
            self.assertEqual(args[args.index("--where") + 1], "class == Test_Retry")
            self.assertEqual(args[args.index("--pid") + 1], "ilyvion.devtoolsowntests")
            mods = re.findall("<li>(.*?)</li>", (self.base / f"mods-{version}").read_text().split("</activeMods>")[0])
            self.assertEqual(
                mods, ["brrainz.harmony", "ludeon.rimworld", "ludeon.rimworld.royalty", "ilyvion.devtoolsowntests"]
            )
        self.assert_nothing_left()
        self.assertEqual(list(self.logs.glob("devtools-tests-*")), [])

    def test_only_the_named_version_runs(self):
        self.run_script("1.6")
        self.assertEqual(self.events(), ["building 1.6", "started 1.6", "exited 1.6"])

    def test_the_solution_has_the_test_project(self):
        self.run_script("1.7")
        solution = self.base / f"built-1.7/{MOD}.slnx"
        [project] = ET.fromstring(solution.read_text("utf-8"))
        self.assertTrue((solution.parent / project.get("Path")).is_file())

    def test_the_project_compiles_the_tests_with_what_they_need(self):
        self.run_script()
        for version in ("1.6", "1.7"):
            with self.subTest(version=version):
                # Named like the original, since the paths in it are relative to its place.
                project = self.base / f"built-{version}/Source/DevTools.Tests/DevTools.Tests.csproj"
                result = subprocess.run(
                    [
                        "dotnet", "msbuild", project, f"-p:RimWorldVersion={version}", "-getItem:Compile",
                        "-getProperty:AssemblyName", "-getProperty:DefineConstants",
                    ],
                    capture_output=True,
                    text=True,
                )  # fmt: skip
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                evaluated = json.loads(result.stdout)
                self.assertEqual(evaluated["Properties"]["AssemblyName"], "Test_DevTools")
                self.assertIn("UNITY_ASSERTIONS", evaluated["Properties"]["DefineConstants"].split(";"))
                compiled = {
                    Path(item["FullPath"]).name
                    for item in evaluated["Items"]["Compile"]
                    if "Test_DevTools" in item["FullPath"]
                }
                expected = set(TEST_FILES) - ({"Test_TcpBridge.cs"} if version == "1.6" else set())
                self.assertEqual(compiled, expected)

    def test_a_failure_keeps_the_logs_and_the_other_version_still_runs(self):
        (self.base / "fail").write_text("1.7")
        output = self.run_script(code=1)
        self.assertIn("broken on purpose", output)
        self.assertIn("RimWorld 1.6: passed", output)
        [logs] = self.logs.glob("devtools-tests-1.7.*")
        self.assertIn(str(logs), output)
        self.assertIn("broken on purpose", (logs / "Test.log").read_text())
        self.assert_nothing_left()

    def test_a_killed_script_stops_its_game_and_leaves_nothing(self):
        (self.base / "hold").touch()
        process = self.start("1.7")
        self.wait_for("started 1.7")
        process.send_signal(signal.SIGTERM)
        process.communicate(timeout=60)
        self.assertNotIn("exited 1.7", self.events(), "the game went on")
        self.assert_nothing_left()

    def test_a_script_killed_during_the_build_starts_no_game(self):
        (self.base / "hold-build").touch()
        process = self.start("1.7")
        self.wait_for("building 1.7")
        process.send_signal(signal.SIGTERM)
        process.communicate(timeout=60)
        (self.base / "hold-build").unlink()
        time.sleep(1)
        self.assertEqual(self.events(), ["building 1.7"])
        self.assert_nothing_left()

    def test_what_a_run_left_behind_is_replaced(self):
        self.write(self.mod / "old", "")
        self.write(self.mods / MOD / "old", "")
        self.run_script("1.7")
        self.assertFalse((self.base / "built-1.7/old").exists())
        self.assert_nothing_left()

    def test_a_second_one_is_refused_and_leaves_the_first_alone(self):
        (self.base / "hold").touch()
        first = self.start("1.7")
        self.wait_for("started 1.7")
        self.assertIn("another run_devtools_tests.sh", self.run_script("1.7", code=2))
        self.assertTrue((self.mods / MOD).exists())
        (self.base / "hold").unlink()
        output, _ = first.communicate(timeout=60)
        self.assertEqual(first.returncode, 0, output)

    def test_another_mods_game_is_not_stopped(self):
        lock = self.mods / ".game-lock"
        lock.write_text("ModA on RimWorld 1.7\n")
        with open(lock, "a") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX)
            output = self.run_script("--wait", "0", "1.7", code=2)
        self.assertIn("ModA on RimWorld 1.7", output)
        self.assertEqual(self.events(), [])
        self.assert_nothing_left()

    def test_what_is_missing_is_reported_before_anything_is_made(self):
        (self.utils / "Games").rename(self.base / "elsewhere")
        self.assertIn("RimWorld 1.6 is not installed", self.run_script(code=2))
        self.devtools.rename(self.base / "devtools")
        self.assertIn(f"Missing checkout: {self.devtools}", self.run_script("1.7", code=2))
        self.assertEqual(self.events(), [])

    def test_usage_errors(self):
        for args in (("1.5",), ("--plan", "Some"), ("--filter",), ("--wait", "")):
            with self.subTest(args=args):
                self.run_script(*args, code=4)
        self.assertEqual(self.events(), [])


if __name__ == "__main__":
    unittest.main()
