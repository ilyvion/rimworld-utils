#!/usr/bin/env python3
"""Tests smoke.sh and smoke_mods.py on a throwaway mod, with a fake Steam install, dotnet and game.

Usage: scripts/smoke-tests/test_smoke.py
"""

import fcntl
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

# Plays the part of the game: does what the FAKE_GAME environment variable says.
FAKE_GAME = """#!/usr/bin/env python3
import os, shutil, sys, time
from pathlib import Path

args = sys.argv[1:]
base = Path(os.environ["FAKE_BASE"])
save = Path(next(a for a in args if a.startswith("-savedatafolder=")).split("=", 1)[1])
version = save.name
with open(base / "launches", "a") as launches:
    launches.write(" ".join(args) + "\\n")
shutil.copytree(base / "Mods", base / f"mods-seen-{version}", dirs_exist_ok=True)
behavior = os.environ.get("FAKE_GAME", "pass")
if behavior == "hang-before-log":
    print("Waiting for something", flush=True)
    (base / "game-pid").write_text(str(os.getpid()))
    time.sleep(60)
player_log = open(save / "Player.log", "w")
player_log.write(os.environ.get("FAKE_PLAYER_LOG", ""))
player_log.close()
if behavior == f"crash-{version}":
    sys.exit(1)
if behavior == "hang":
    (base / "game-pid").write_text(str(os.getpid()))
    time.sleep(60)
with open(save / "SmokeTest.log", "w") as log:
    if behavior == "error":
        for i in range(int(os.environ.get("FAKE_ERRORS", 1))):
            log.write(f"Error: Problem {i}\\n" + "    at Somewhere\\n" * 30)
    log.write("Reached the main menu\\nMade a map\\nRan 2000 ticks\\n")
    result = "Failed (1 different errors)" if behavior == "error" else "Passed"
    log.write(f"Smoke test finished. Result: {result}\\n")
"""

FAKES = {
    "flatpak": FAKE_GAME,
    "flatpak-spawn": '#!/usr/bin/env bash\nshift\nexec "$@"\n',
    # Records that the display was hidden, then runs what comes after its own options.
    "gamescope": "#!/usr/bin/env bash\n"
    'echo "$*" >>"$FAKE_BASE/hidden"\n'
    'while [[ "$1" != -- ]]; do shift; done\nshift\n"$@"\n',
    # Builds the helper mod into its --output. Fails for a mod with a file named broken, and takes
    # as many seconds longer as a file named slow says.
    "dotnet": '#!/usr/bin/env bash\nif [[ "$*" == *Mod.sln* && -e broken ]]; then\n'
    "    echo 'error CS1002'\n    exit 1\nfi\n"
    '[[ "$*" != *Mod.sln* || ! -e slow ]] || sleep "$(cat slow)"\n'
    'while [[ $# -gt 0 ]]; do [[ "$1" != --output ]] || touch "$2/SmokeTest.dll"; shift; done\n',
    # Finds Steam, and no game or launcher unless GAME_RUNNING is set.
    "pgrep": '#!/usr/bin/env bash\nif [[ "$*" == *"-x steam" ]]; then\n'
    '    [[ -z "${NO_STEAM:-}" ]] && echo 4321\n'
    'elif [[ "$*" == *savedatafolder* ]]; then\n    [[ -n "${GAME_RUNNING:-}" ]] && echo 99\n'
    "else\n    exit 1\nfi\n",
    "pkill": '#!/usr/bin/env bash\nkill "$(cat "$FAKE_BASE/game-pid")"\n',
}


def about(package_id, extra=""):
    return f"<ModMetaData><packageId>{package_id}</packageId>{extra}</ModMetaData>"


def needs(*package_ids, tag="modDependencies"):
    items = "".join(f"<li><packageId>{name}</packageId></li>" for name in package_ids)
    return f"<{tag}>{items}</{tag}>"


def metadata_error(field, package_id, extra=""):
    return (
        f"XML error: <{field}>1</{field}> doesn't correspond to any field in type"
        f" ModMetaDataInternal. Context: <ModMetaData>{extra}<description>Two\nlines</description>"
        f"<packageId>{package_id}</packageId></ModMetaData> \n(Filename: x Line: 39)\n\n"
    )


class Smoke(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        steamapps = (
            self.base
            / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps"
        )
        self.workshop = steamapps / "workshop/content/294100"
        self.mods = self.base / "Mods"
        self.mods.mkdir()
        (steamapps / "common/RimWorld").mkdir(parents=True)
        (steamapps / "common/RimWorld/Mods").symlink_to(self.mods)
        self.mod = self.base / "Mod"
        for name, text in FAKES.items():
            self.write(self.base / "bin" / name, text).chmod(0o755)
        for version in ("1.3", "1.4", "1.5", "1.6"):
            game = self.base / "Games" / version / "RimWorld"
            self.write(game / "RimWorldLinux", "")
            self.write(game / "Version.txt", f"\ufeff{version}.1 rev2\r\n")
            self.write(game / "Data/Core/About/About.xml", about("Ludeon.RimWorld"))
            self.write(
                game / "Data/Royalty/About/About.xml", about("Ludeon.RimWorld.Royalty")
            )
            self.write(
                game / "Data/Ideology/About/About.xml",
                about("Ludeon.RimWorld.Ideology"),
            )
            self.write(self.mod / version / "Assemblies/Mod.dll", "")
            self.write(self.mod / version / "Assemblies/Mod.Tests.dll", "")
        self.write(
            self.mod / ".vscode/build_config.sh",
            f"MOD_NAME=Mod\nGAMES_DIR='{self.base}/Games'\n",
        )
        self.describe(needs("Test.Library"))
        (self.mod / "scripts").symlink_to(SCRIPTS)
        self.install(
            self.workshop / "1",
            "Test.Harmony",
            "<loadBefore><li>Ludeon.RimWorld</li></loadBefore>",
        )
        self.install(self.workshop / "2", "test.library", needs("test.harmony"))

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def install(self, folder, package_id, extra=""):
        self.write(folder / "About/About.xml", about(package_id, extra))

    def describe(self, extra="", versions=("1.3", "1.4", "1.5", "1.6", "1.7")):
        supported = "".join(f"\n<li>{version}</li>" for version in versions)
        self.write(
            self.mod / "About/About.xml",
            about(
                "Test.Mod",
                f"\n<supportedVersions>{supported}\n</supportedVersions>\n{extra}\n",
            ),
        )

    def smoke(self, *args, **env):
        unset = (
            "OBJ_DIR",
            "GABP_SERVER_PORT",
            "TEST_RAND_SEED",
            "STEAM_COMMON",
            "GAMES_DIR",
        )
        return subprocess.run(
            [self.mod / "scripts/smoke.sh", *args],
            env={
                **{key: value for key, value in os.environ.items() if key not in unset},
                "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "FAKE_BASE": str(self.base),
                **env,
            },
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=240,
        )

    def assert_exits(self, result, code):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)

    def launches(self):
        file = self.base / "launches"
        return file.read_text().splitlines() if file.exists() else []

    def active_mods(self, version):
        config = self.mod / f".savedatafolder/smoke/{version}/Config/ModsConfig.xml"
        return [li.text for li in ET.parse(config).iterfind("activeMods/li")]

    def test_a_clean_run_passes_on_a_hidden_display_and_leaves_no_helper_mod(self):
        result = self.smoke("1.5")
        self.assert_exits(result, 0)
        self.assertIn("1.5: passed", result.stdout)
        [launch] = self.launches()
        self.assertIn(f"-savedatafolder={self.mod}/.savedatafolder/smoke/1.5", launch)
        self.assertIn("-smoketestmod=test.mod", launch)
        self.assertTrue((self.base / "hidden").exists())
        seen = self.base / "mods-seen-1.5"
        self.assertTrue((seen / "Mod.SmokeTest/Assemblies/SmokeTest.dll").exists())
        self.assertEqual([path.name for path in self.mods.glob("*.SmokeTest")], [])

    def test_the_mod_runs_without_its_test_assemblies(self):
        self.assert_exits(self.smoke("1.5"), 0)
        assemblies = self.base / "mods-seen-1.5/Mod/1.5/Assemblies"
        self.assertTrue((assemblies / "Mod.dll").exists())
        self.assertFalse((assemblies / "Mod.Tests.dll").exists())

    def test_by_default_it_runs_the_versions_the_in_game_tests_do_not(self):
        result = self.smoke()
        self.assert_exits(result, 0)
        self.assertEqual(
            [line for line in result.stdout.splitlines() if line.endswith("passed")],
            ["1.3: passed", "1.4: passed", "1.5: passed"],
        )
        self.describe(versions=("1.6", "1.7"))
        self.assert_exits(self.smoke(), 0)
        self.assertEqual(len(self.launches()), 3)

    def test_only_the_mod_and_what_it_needs_are_active_in_load_order(self):
        self.install(self.mods / "Other", "test.other")
        self.assert_exits(self.smoke("1.4"), 0)
        self.assertEqual(
            self.active_mods("1.4"),
            [
                "test.harmony",
                "ilyvion.smoketest.test.mod",
                "ludeon.rimworld",
                "ludeon.rimworld.royalty",
                "ludeon.rimworld.ideology",
                "test.library",
                "test.mod",
            ],
        )

    def test_the_mod_list_is_written_for_the_games_exact_version(self):
        self.assert_exits(self.smoke("1.3"), 0)
        config = self.mod / ".savedatafolder/smoke/1.3/Config/ModsConfig.xml"
        self.assertEqual(ET.parse(config).findtext("version"), "1.3.1 rev2")

    def test_dependencies_of_one_version_replace_the_general_ones(self):
        by_version = f"<modDependenciesByVersion>{needs('test.harmony', tag='v1.3')}</modDependenciesByVersion>"
        self.describe(needs("Test.Library") + by_version)
        self.assert_exits(self.smoke("1.3", "1.4"), 0)
        self.assertNotIn("test.library", self.active_mods("1.3"))
        self.assertIn("test.library", self.active_mods("1.4"))

    def test_a_dependency_that_cannot_be_used_starts_nothing(self):
        self.describe(needs("test.missing"))
        result = self.smoke("1.5")
        self.assert_exits(result, 3)
        self.assertIn("test.missing, which isn't installed", result.stderr)

        self.describe(needs("Test.Library"))
        self.install(self.mods / "Library", "Test.Library")
        load_folders = "<loadFolders><v1.5><li>/</li><li>1.5</li></v1.5></loadFolders>"
        self.write(self.mods / "Library/LoadFolders.xml", load_folders)
        result = self.smoke("1.5")
        self.assert_exits(result, 3)
        self.assertIn("without its files for RimWorld 1.5", result.stderr)

        self.describe(needs("Ludeon.RimWorld.Biotech"))
        self.assert_exits(self.smoke("1.5"), 3)
        self.assertEqual(self.launches(), [])

    def test_errors_fail_the_run_and_are_printed(self):
        result = self.smoke("1.5", FAKE_GAME="error")
        self.assert_exits(result, 1)
        self.assertIn("Error: Problem 0\n    at Somewhere\n", result.stdout)

    def test_many_errors_do_not_hide_the_result(self):
        result = self.smoke("1.5", FAKE_GAME="error", FAKE_ERRORS="60")
        self.assert_exits(result, 1)
        self.assertLess(len(result.stdout.splitlines()), 150)
        self.assertIn("40 more errors are in SmokeTest.log", result.stdout)
        self.assertIn("Result: Failed", result.stdout)

    def test_only_errors_about_the_mods_own_metadata_count(self):
        others = metadata_error("modVersion", "test.other", needs("Test.Mod"))
        result = self.smoke("1.3", FAKE_PLAYER_LOG=others)
        self.assert_exits(result, 0)
        self.assertNotIn("modVersion", result.stdout)

        own = metadata_error("modIconPath", "Test.Mod", needs("test.other"))
        result = self.smoke("1.3", FAKE_PLAYER_LOG=others + own + own + others)
        self.assert_exits(result, 1)
        self.assertEqual(result.stdout.count("<modIconPath>"), 1)
        self.assertNotIn("<modVersion>", result.stdout)

    def test_a_version_that_crashes_does_not_stop_the_others(self):
        result = self.smoke("1.3", "1.4", FAKE_GAME="crash-1.3")
        self.assert_exits(result, 2)
        self.assertIn("1.3: failed: the game exited early", result.stdout)
        self.assertIn("1.4: passed", result.stdout)

    def smoke_hanging(self, behavior):
        for timeout in ("3", "15", "60"):
            result = self.smoke("--timeout", timeout, "1.5", FAKE_GAME=behavior)
            # On a slow computer, the timeout can end before the game writes the file.
            if (self.base / "game-pid").exists():
                break
        return result

    def assert_game_was_stopped(self):
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.base / "game-pid").read_text()), 0)

    def test_a_game_that_hangs_is_stopped(self):
        self.assert_exits(self.smoke_hanging("hang"), 124)
        self.assert_game_was_stopped()

    def test_a_game_that_hangs_before_it_writes_its_log_is_a_timeout(self):
        result = self.smoke_hanging("hang-before-log")
        self.assert_exits(result, 124)
        self.assertIn("Timed out after", result.stdout)
        self.assertIn("1.5: failed: timed out", result.stdout)
        self.assertIn("Waiting for something", result.stdout)
        self.assertNotIn("never started", result.stdout)
        self.assert_game_was_stopped()

    def test_the_build_does_not_count_towards_the_timeout(self):
        # The build takes longer than the timeout. A game that is too slow for it passes with a longer one.
        for timeout in (3, 15, 60):
            self.write(self.mod / "slow", str(timeout + 2))
            result = self.smoke("--timeout", str(timeout), "1.5")
            if result.returncode == 0:
                break
        self.assert_exits(result, 0)

    def test_the_helper_mods_build_waits_for_another_build_and_says_so(self):
        lock_file = self.write(self.base / "home/.cache/rimworld-utils/build-lock", "/another/mod\n")
        log = self.mod / ".savedatafolder/smoke/1.5/helper-build.log"
        helper = self.mods / "Mod.SmokeTest/Assemblies"
        built_early = []

        def release_later(lock):
            deadline = time.monotonic() + 60
            while not helper.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            time.sleep(1)  # Time for a build that doesn't wait.
            built_early.append((helper / "SmokeTest.dll").exists())
            lock.close()

        lock = open(lock_file, "a")
        fcntl.flock(lock, fcntl.LOCK_EX)
        releaser = threading.Thread(target=release_later, args=(lock,))
        releaser.start()
        result = self.smoke("1.5")
        releaser.join()
        self.assert_exits(result, 0)
        self.assertEqual(built_early, [False])
        self.assertIn("Waiting for another build to finish: /another/mod\n", result.stderr)
        self.assertEqual(log.read_text(), "")

    def test_nothing_starts_when_something_is_missing(self):
        self.write(self.mod / "broken", "")
        result = self.smoke("1.5")
        self.assert_exits(result, 3)
        self.assertIn("error CS1002", result.stdout)
        (self.mod / "broken").unlink()

        result = self.smoke("1.5", NO_STEAM="1")
        self.assert_exits(result, 3)
        self.assertIn("Steam is not running", result.stdout)

        (self.base / "Games/1.5/RimWorld/RimWorldLinux").unlink()
        result = self.smoke("1.5")
        self.assert_exits(result, 3)
        self.assertIn("RimWorld 1.5 is not installed", result.stderr)

        self.assert_exits(self.smoke("1.4", GAME_RUNNING="1"), 6)
        self.assertEqual(self.launches(), [])

    def test_usage_errors(self):
        for args in (["1.7"], ["1.2"], ["--timeout", "soon"], ["--nonsense"]):
            with self.subTest(args=args):
                self.assert_exits(self.smoke(*args), 4)


if __name__ == "__main__":
    sys.exit(unittest.main())
