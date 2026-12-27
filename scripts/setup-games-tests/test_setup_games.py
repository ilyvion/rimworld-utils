#!/usr/bin/env python3
"""Tests setup_games.py with a stand-in for SteamCMD.

Usage: scripts/setup-games-tests/test_setup_games.py
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "setup_games.py"
sys.path.insert(0, str(SCRIPT.parent))
import setup_games  # noqa: E402

APP_INFO = """
Loading Steam API...OK
"294100"
{
	"common"
	{
		"name"		"RimWorld"
	}
	"depots"
	{
		"294103"
		{
			"config" { "oslist" "linux" }
			"manifests"
			{
				"public" { "gid" "10" }
				"version-1.4.3542" { "gid" "11" }
				"version-1.4.10000" { "gid" "12" }
				"version-1.5" { "gid" "13" }
			}
		}
		"294104"
		{
			"config" { "oslist" "windows" "osarch" "64" }
			"manifests" { "version-1.5" { "gid" "20" } }
		}
		"294112"
		{
			"config" { "oslist" "linux" }
			"dlcappid"		"2380740"
			"manifests" { "public" { "gid" "30" } "version-1.5" { "gid" "31" } }
		}
		"294117"
		{
			"config" { "oslist" "linux" "oscpu" "arm64" }
			"manifests" { "version-1.5" { "gid" "40" } }
		}
		"367680" { "dlcappid" "367680" }
		"branches"
		{
			"public" { "buildid" "1" }
			"version-1.4.3542" { "buildid" "2" }
			"version-1.4.10000" { "buildid" "3" }
			"version-1.5" { "buildid" "4" }
		}
	}
}
Unloading Steam API...OK
"""

# Records its arguments. A depot holds its manifest ID, and the game's also what the script checks.
STEAMCMD = r"""#!/usr/bin/env python3
import os, sys
from pathlib import Path

here = Path(__file__).parent
args = sys.argv[1:]
with open(here / "calls", "a") as calls:
    print(os.environ["HOME"], *args, file=calls)
if "+app_info_print" in args:
    print((here / "app_info").read_text())
for i, arg in enumerate(args):
    if arg != "+download_depot":
        continue
    depot, manifest = args[i + 2], args[i + 3]
    if depot == os.environ.get("FAIL_DEPOT"):
        print("Depot download failed")
        continue
    folder = here / f"linux32/steamapps/content/app_294100/depot_{depot}"
    dlc = "Core" if depot == "294103" else "Anomaly"
    (folder / "Data" / dlc).mkdir(parents=True)
    (folder / "Data" / dlc / "manifest").write_text(manifest)
    if depot == "294103":
        version = {"11": "1.4.3542", "12": "1.4.10000", "13": "1.5.4409"}[manifest]
        (folder / "Version.txt").write_text(os.environ.get("BUILD", version) + " rev1\n")
        (folder / "RimWorldLinux").touch()
        (folder / "Mods").mkdir()
        (folder / "Mods/Place mods here.txt").touch()
    print(f'Depot download complete : "C:\\content\\depot_{depot}" (manifest {manifest})')
"""


class SetupGames(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.games = Path(temp.name, "Games")
        self.common = Path(temp.name, "common")
        for folder in (
            "RimWorld/Mods",
            "SteamLinuxRuntime",
            "SteamLinuxRuntime_soldier",
        ):
            (self.common / folder).mkdir(parents=True)
        self.steamcmd = self.games / "steamcmd"
        config = self.steamcmd / "home/Steam/config/config.vdf"
        config.parent.mkdir(parents=True)
        config.write_text('"Software" { "Accounts"\n{\n\t"someone"\n\t{\n\t}\n} }')
        (self.steamcmd / "app_info").write_text(APP_INFO)
        script = self.steamcmd / "steamcmd.sh"
        script.write_text(STEAMCMD)
        script.chmod(0o755)

    def run_script(self, *args, **env):
        return subprocess.run(
            [SCRIPT, "--games-dir", self.games, *args],
            env={**os.environ, "STEAM_COMMON": str(self.common), **env},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    def calls(self):
        calls = self.steamcmd / "calls"
        return calls.read_text().splitlines() if calls.exists() else []

    def test_installs_the_game_with_the_dlcs_of_its_version(self):
        result = self.run_script("1.5")
        self.assertEqual(result.returncode, 0, result.stderr)
        game = self.games / "1.5/RimWorld"
        self.assertEqual((game / "Data/Core/manifest").read_text(), "13")
        self.assertEqual((game / "Data/Anomaly/manifest").read_text(), "31")
        self.assertTrue(os.access(game / "RimWorldLinux", os.X_OK))
        self.assertEqual((game / "Mods").readlink(), self.common / "RimWorld/Mods")
        self.assertEqual(result.stdout.count("steam://"), 0)

    def test_leaves_out_dlcs_released_after_the_version(self):
        result = self.run_script("1.5", "1.4")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = self.games / "1.4/RimWorld/Data"
        self.assertEqual([folder.name for folder in data.iterdir()], ["Core"])
        self.assertEqual((data / "Core/manifest").read_text(), "12")

    def test_uses_the_saved_login_and_steamcmds_own_home(self):
        self.run_script("1.5")
        home = str((self.steamcmd / "home").resolve())
        self.assertTrue(self.calls())
        for call in self.calls():
            self.assertTrue(call.startswith(f"{home} +login "), call)
        self.assertIn("+login someone ", self.calls()[-1])

    def test_leaves_installed_versions_alone(self):
        save = self.games / "1.5/RimWorld/file"
        save.parent.mkdir(parents=True)
        save.touch()
        result = self.run_script("1.5")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(save.parent.iterdir()), [save])
        self.assertEqual(self.calls(), [])

    def test_a_failed_download_installs_nothing(self):
        for env in ({"FAIL_DEPOT": "294112"}, {"BUILD": "1.7.1"}):
            with self.subTest(env=env):
                result = self.run_script("1.5", **env)
                self.assertEqual(result.returncode, 1)
                self.assertIn("Error: ", result.stderr)
                self.assertFalse((self.games / "1.5").exists())
                self.assertFalse((self.games / ".1.5.partial").exists())

    def test_names_what_steam_has_to_install(self):
        (self.common / "SteamLinuxRuntime_soldier").rmdir()
        result = self.run_script("1.5")
        self.assertIn("steam://install/1391110", result.stdout)

    def test_without_a_login_or_terminal_it_fails(self):
        (self.steamcmd / "home/Steam/config/config.vdf").unlink()
        result = self.run_script("1.5")
        self.assertEqual(result.returncode, 1)
        self.assertIn("run this in a terminal", result.stderr)

    def test_rejects_what_is_not_a_version(self):
        self.assertEqual(self.run_script("latest").returncode, 2)
        self.assertEqual(self.calls(), [])


class GameAssemblies(unittest.TestCase):
    def test_link_to_every_installed_versions_assemblies(self):
        folder = SCRIPT.parents[1] / "Game Assemblies"
        links = {link.name: str(link.readlink()) for link in folder.iterdir()}
        self.assertEqual(
            links,
            {
                version: f"../Games/{version}/RimWorld/RimWorldLinux_Data/Managed"
                for version in setup_games.VERSIONS
            },
        )


class BranchFor(unittest.TestCase):
    def test_picks_the_last_build_of_the_version(self):
        for branches, expected in [
            (["version-1.6", "version-1.6.4633"], "version-1.6"),
            (["version-1.3-latest", "version-1.3.3287"], "version-1.3-latest"),
            (["version-1.4.999", "version-1.4.3901"], "version-1.4.3901"),
        ]:
            version = expected[len("version-") :][:3]
            self.assertEqual(setup_games.branch_for(version, branches), expected)

    def test_fails_without_a_branch(self):
        with self.assertRaises(setup_games.SetupError):
            setup_games.branch_for("1.7", ["public", "version-1.6"])


if __name__ == "__main__":
    unittest.main()
