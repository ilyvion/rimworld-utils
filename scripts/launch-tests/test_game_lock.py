#!/usr/bin/env python3
"""Tests that only one game started by gabs-launch.sh, run_tests.sh or smoke.sh runs at a time.

Runs them on two throwaway mods with a fake Steam install, game and dotnet.

Usage: scripts/launch-tests/test_game_lock.py
"""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

# Plays the part of the game: writes the logs of a passed run, and stays open while its mod has a file
# named hold. Notes when it starts and exits.
FAKE_GAME = """#!/usr/bin/env python3
import os, sys, time
from pathlib import Path

args = sys.argv[1:]
base = Path(os.environ["FAKE_BASE"])
save = next((a.split("=", 1)[1] for a in args if a.startswith("-savedatafolder=")), None)
mod = Path(save[: save.index("/.savedatafolder")]) if save else base / "NoMod"


def note(what):
    with open(base / "events", "a") as events:
        events.write(f"{mod.name} {what}\\n")


note("started")
if save:
    if "-logfile" in args:
        Path(save, "Player.log").write_text("")
    time.sleep(0.05)
    if "--test" in args:
        Path(save, "Test.log").write_text("Test runner finished. Result: Passed\\n")
    Path(save, "SmokeTest.log").write_text(
        "Reached the main menu\\nSmoke test finished. Result: Passed\\n"
    )
while (mod / "hold").exists():
    time.sleep(0.05)
note("exited")
"""

FAKES = {
    "flatpak": FAKE_GAME,
    "flatpak-spawn": '#!/usr/bin/env bash\nshift\nexec "$@"\n',
    "gamescope": '#!/usr/bin/env bash\nwhile [[ "$1" != -- ]]; do shift; done\nshift\n"$@"\n',
    # Leaves a process running, like the real one's build servers, for longer than any test waits, so that one
    # that holds a lock makes a test fail.
    "dotnet": "#!/usr/bin/env bash\n"
    'echo "$PWD" >>"$FAKE_BASE/builds"\n'
    "sleep 600 </dev/null >/dev/null 2>&1 &\n"
    'echo $! >>"$FAKE_BASE/servers"\n'
    'while [[ $# -gt 0 ]]; do [[ "$1" != --output ]] || touch "$2/SmokeTest.dll"; shift; done\n',
    "pgrep": '#!/usr/bin/env bash\nif [[ "$*" == *"-x steam" ]]; then echo 4321; else exec '
    f'{shutil.which("pgrep")} "$@"; fi\n',
}


# How long a script or game may take, in seconds, on a slow or busy computer.
PATIENCE = 60


class GameLock(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="game-lock.")).resolve()
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.processes = []
        self.logs = {}
        self.addCleanup(self.stop_everything)
        common = (
            self.base
            / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
        )
        for name, text in FAKES.items():
            self.write(self.base / "bin" / name, text)
        self.write(common / "RimWorld/Version.txt", "1.7.1 rev1\n")
        self.write(common / "RimWorld/RimWorld", "")
        for version in ("1.4", "1.5"):
            game = self.base / "Games" / version / "RimWorld"
            self.write(game / "Version.txt", f"{version}.1 rev1\n")
            self.write(game / "RimWorldLinux", "")
            self.write(
                game / "Data/Core/About/About.xml",
                "<ModMetaData><packageId>Ludeon.RimWorld</packageId></ModMetaData>",
            )
        for name in ("ModA", "ModB"):
            mod = self.base / name
            self.write(
                mod / ".vscode/build_config.sh",
                f"MOD_NAME={name}\nGAMES_DIR='{self.base}/Games'\n",
            )
            self.write(
                mod / "About/About.xml",
                f"<ModMetaData>\n<packageId>test.{name}</packageId>\n<supportedVersions>\n"
                "<li>1.4</li>\n<li>1.5</li>\n<li>1.7</li>\n</supportedVersions>\n</ModMetaData>\n",
            )
            self.write(mod / f"Source/{name}.Tests/{name}.Tests.csproj", "DevTools.csproj")
            for version in ("1.4", "1.5", "1.7"):
                self.write(mod / version / f"Assemblies/{name}.dll", "")
            self.write(mod / ".savedatafolder/1.7/Config/ModsConfig.xml", f"<li>test.{name}</li>")
            (mod / "scripts").symlink_to(SCRIPTS)

    def stop_everything(self):
        for name in ("ModA", "ModB"):
            self.release(name)
        for process in self.processes:
            try:
                process.wait(PATIENCE)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        # A run that timed out leaves its launcher behind.
        self.eventually(lambda: self.events().count("started") == self.events().count("exited"))
        servers = self.base / "servers"
        for pid in servers.read_text().split() if servers.exists() else []:
            subprocess.run(["kill", pid], stderr=subprocess.DEVNULL, check=False)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def hold(self, name):
        (self.base / name / "hold").touch()

    def release(self, name):
        (self.base / name / "hold").unlink(missing_ok=True)

    def events(self):
        file = self.base / "events"
        return file.read_text() if file.exists() else ""

    def builds(self):
        file = self.base / "builds"
        return file.read_text() if file.exists() else ""

    def eventually(self, condition):
        deadline = time.monotonic() + PATIENCE
        while not condition():
            if time.monotonic() > deadline:
                return False
            time.sleep(0.05)
        return True

    def start(self, name, script, *args):
        """Starts a script in a mod's folder, without waiting for it."""
        unset = ("OBJ_DIR", "GABP_SERVER_PORT", "TEST_RAND_SEED", "STEAM_COMMON", "GAMES_DIR", "GAME_LOCK_FD")
        log = self.base / f"output-{len(self.processes)}"
        with open(log, "w", encoding="utf-8") as output:
            process = subprocess.Popen(
                [f"scripts/{script}", *args],
                cwd=self.base / name,
                env={
                    **{key: value for key, value in os.environ.items() if key not in unset},
                    "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                    "HOME": str(self.base / "home"),
                    "FAKE_BASE": str(self.base),
                },
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
            )
        self.processes.append(process)
        self.logs[process] = log
        return process

    def output(self, process):
        return self.logs[process].read_text(encoding="utf-8")

    def finish(self, process):
        process.wait(2 * PATIENCE)
        return process.returncode, self.output(process)

    def start_waiting(self, name, script, *args):
        """Starts a script while another mod's game runs, and returns once it waits for that game."""
        process = self.start(name, script, *args)
        self.eventually(lambda: "Waiting up to" in self.output(process) or process.poll() is not None)
        self.assertIn("Waiting up to", self.output(process))
        return process

    def run_script(self, name, script, *args):
        return self.finish(self.start(name, script, *args))

    def open_game(self, name="ModA", script="gabs-launch.sh", args=("--rimworld-version", "1.7")):
        """Starts a game that stays open, and returns once it runs."""
        self.hold(name)
        process = self.start(name, script, *args)
        self.assertTrue(self.eventually(lambda: f"{name} started" in self.events()))
        return process

    def assert_refused(self, result, holder="ModA"):
        code, output = result
        self.assertEqual(code, 7, output)
        self.assertIn(f"{holder} on RimWorld", output)

    def test_a_live_session_is_refused_at_once_while_another_mods_game_runs(self):
        self.open_game()
        builds = self.builds()
        self.assert_refused(self.run_script("ModB", "gabs-launch.sh"))
        self.assertEqual(self.builds(), builds, "a refused launch was built")
        self.assertNotIn("ModB", self.events())
        save_dir = self.base / "ModB/.savedatafolder/1.7"
        self.assertEqual((save_dir / "launch-failed").read_text(), "7\n")
        self.assertIn("ModA on RimWorld 1.7", (save_dir / "launch-build.log").read_text())

    def test_the_next_game_can_start_once_the_first_has_exited(self):
        first = self.open_game()
        self.release("ModA")
        self.finish(first)
        # The first build's servers are still running.
        code, output = self.run_script("ModB", "gabs-launch.sh")
        self.assertEqual(code, 0, output)
        self.assertIn("ModB exited", self.events())

    def check_waits(self, script, version):
        """Starts a script while ModA's game runs, and checks that it starts its own after that."""
        # The wait is as long as the timeout, so it would use it up if it counted. A run that times out on a slow
        # computer although the wait doesn't count passes with a longer one.
        for timeout in (4, 20, 60):
            (self.base / "events").unlink(missing_ok=True)
            first = self.open_game()
            waiting = self.start_waiting("ModB", script, "--timeout", str(timeout), version)
            time.sleep(timeout)
            self.assertIsNone(waiting.poll(), "it didn't wait")
            self.assertNotIn("ModB", self.events())
            self.release("ModA")
            code, output = self.finish(waiting)
            self.finish(first)
            if code == 0:
                break
            # Its game can still be running.
            self.assertEqual(self.run_script("ModA", "wait_for_game.sh")[0], 0)
        self.assertEqual(code, 0, output)
        self.assertIn("ModA on RimWorld 1.7", output)
        events = self.events().splitlines()
        self.assertLess(events.index("ModA exited"), events.index("ModB started"))

    def test_a_test_run_waits_and_the_wait_is_not_part_of_its_timeout(self):
        self.check_waits("run_tests.sh", "1.7")

    def test_a_smoke_run_waits_and_the_wait_is_not_part_of_its_timeout(self):
        self.check_waits("smoke.sh", "1.5")

    def test_a_run_gives_up_after_the_wait_it_was_given(self):
        self.open_game()
        for script in ("run_tests.sh", "smoke.sh"):
            for wait in ("0", "1"):
                with self.subTest(script=script, wait=wait):
                    self.assert_refused(self.run_script("ModB", script, "--wait", wait))
        self.assertNotIn("ModB", self.events())

    def test_the_wait_has_to_be_a_number(self):
        for script in ("run_tests.sh", "smoke.sh", "wait_for_game.sh"):
            with self.subTest(script=script):
                self.assertEqual(self.run_script("ModB", script, "--wait", "soon")[0], 4)

    def test_a_test_run_and_a_smoke_run_hold_others_back(self):
        for script, version in (("run_tests.sh", "1.7"), ("smoke.sh", "1.5")):
            with self.subTest(script=script):
                (self.base / "events").unlink(missing_ok=True)
                first = self.open_game("ModA", script, (version,))
                self.assert_refused(self.run_script("ModB", "gabs-launch.sh"))
                self.release("ModA")
                code, output = self.finish(first)
                self.assertEqual(code, 0, output)

    def test_a_run_that_timed_out_still_holds_others_back(self):
        self.hold("ModA")
        # A fake game that never finishes its tests.
        self.write(self.base / "bin/flatpak", FAKE_GAME.replace('"--test" in args', "False"))
        code, output = self.run_script("ModA", "run_tests.sh", "--timeout", "3", "1.7")
        self.assertEqual(code, 124, output)
        self.assert_refused(self.run_script("ModB", "run_tests.sh", "--wait", "0"))

    def test_a_smoke_run_keeps_its_turn_between_versions(self):
        first = self.open_game("ModA", "smoke.sh", ("1.4", "1.5"))
        waiting = self.start_waiting("ModB", "run_tests.sh", "1.7")
        self.release("ModA")
        for process in (first, waiting):
            code, output = self.finish(process)
            self.assertEqual(code, 0, output)
        self.assertEqual(
            self.events().splitlines(),
            ["ModA started", "ModA exited"] * 2 + ["ModB started", "ModB exited"],
        )

    def test_the_same_projects_game_is_not_waited_for(self):
        self.open_game()
        for script in ("run_tests.sh", "smoke.sh"):
            with self.subTest(script=script):
                self.assertEqual(self.run_script("ModA", script)[0], 6)

    def test_the_users_own_launches_neither_wait_nor_hold_others_back(self):
        self.open_game()
        self.hold("ModB")
        own = self.start("ModB", "debug-launch.sh", "1.7")
        self.assertTrue(self.eventually(lambda: "ModB started" in self.events()))
        self.release("ModA")
        self.assertTrue(self.eventually(lambda: "ModA exited" in self.events()))
        code, output = self.finish(self.processes[0])
        self.assertEqual(code, 0, output)
        code, output = self.run_script("ModA", "run_tests.sh", "--wait", "0", "1.7")
        self.assertEqual(code, 0, output)
        self.assertIsNone(own.poll())

    def test_waiting_for_a_turn_to_start_a_live_session(self):
        self.assertEqual(self.run_script("ModB", "wait_for_game.sh")[0], 0)
        self.open_game()
        self.assert_refused(self.run_script("ModB", "wait_for_game.sh", "--wait", "1"))
        waiting = self.start_waiting("ModB", "wait_for_game.sh")
        self.assertIsNone(waiting.poll())
        self.release("ModA")
        code, output = self.finish(waiting)
        self.assertEqual(code, 0, output)
        self.finish(self.processes[1])
        self.assertEqual(self.run_script("ModB", "gabs-launch.sh")[0], 0)


if __name__ == "__main__":
    unittest.main()
