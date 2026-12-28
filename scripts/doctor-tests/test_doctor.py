#!/usr/bin/env python3
"""Tests for doctor.sh. Run this file directly.

They use a copy of the script in a made-up folder layout, with fake programs as the only ones it can find
apart from basic ones, so the result doesn't depend on what this computer has.
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
BASIC = "bash cat dirname env git readlink sed tr".split()
FAKES = (
    "csharpier curl docker flatpak flock gamescope gh jq magick node pkill podman refasmer rg "
    "ssh-keygen uv uvx"
).split()
ALWAYS = "Missing, and needed for every mod:"
SOMETIMES = "Missing, and needed only for some tasks:"
RUNTIMES = {
    "SteamLinuxRuntime_4": "_v2-entry-point",
    "SteamLinuxRuntime_soldier": "_v2-entry-point",
    "SteamLinuxRuntime": "scout-on-soldier-entry-point-v2",
}


class DoctorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.projects = self.base / "Projects/RimWorld"
        self.utils = self.projects / "rimworld-utils"
        self.common = self.base / "steamapps/common"
        self.harmony = self.base / "steamapps/workshop/content/294100/2009463077"
        self.harmony.mkdir(parents=True)

        for name in ("doctor.sh", "launch_lib.sh", "setup_games.py"):
            self.write(self.utils / "scripts" / name, "")
            shutil.copy(SCRIPTS / name, self.utils / "scripts")
        self.write(self.utils / "global.json", "{}")
        self.write(self.projects / "Third-Party/DevTools/DevTools/DevTools.csproj", "")
        self.write(
            self.projects / "ilyvion.Laboratory/Source/ilyvion.Laboratory/ilyvion.Laboratory.csproj", ""
        )
        self.write(self.base / ".claude/scripts/report/report.py", "")

        self.write(self.common / "RimWorld/RimWorld", "")
        self.write(self.common / "RimWorld/Version.txt", "\ufeff1.7.5041 rev1065\r\n")
        for version in ("1.3", "1.4", "1.5", "1.6"):
            self.write(self.utils / "Games" / version / "RimWorld/RimWorldLinux", "")
        for name, entry_point in RUNTIMES.items():
            self.write(self.common / name / entry_point, "")

        self.bin = self.base / "bin"
        self.bin.mkdir()
        for name in BASIC:
            (self.bin / name).symlink_to(shutil.which(name))
        for name in FAKES:
            self.program(name, "exit 0")
        self.program("pgrep", "exit 0")
        # Fails outside rimworld-utils, whose global.json decides which SDK is good enough.
        self.program("dotnet", '[[ -f global.json && "$1" == --version ]]')
        self.program("python3", '[[ "$2" != "import ${NO_MODULE:-none}" ]]')
        self.program("gpg", '[[ "${@: -1}" == GOODKEY ]]')
        self.program("flatpak-spawn", '[[ "$1" == --host ]] && shift && PATH="${HOST_PATH:-$PATH}" "$@"')

        self.git_config = self.base / "gitconfig"
        self.write(self.git_config, "[user]\n\tsigningkey = GOODKEY\n")
        self.steamdown = self.base / "Projects/steamdown"
        self.git("init", "-q", self.steamdown)
        tree = self.git("-C", self.steamdown, "hash-object", "-w", "-t", "tree", "/dev/null")
        commit = self.git(
            "-C", self.steamdown, "-c", "user.name=a", "-c", "user.email=a@example.com",
            "commit-tree", tree, "-m", "a",
        )  # fmt: skip
        self.git("-C", self.steamdown, "update-ref", "refs/remotes/origin/main", commit)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def program(self, name, code, folder=None):
        path = (folder or self.bin) / name
        self.write(path, f"#!{shutil.which('bash')}\n{code}\n")
        path.chmod(0o755)

    def env(self, **extra):
        return {
            "HOME": str(self.base),
            "PATH": str(self.bin),
            "STEAM_COMMON": str(self.common),
            "GIT_CONFIG_GLOBAL": str(self.git_config),
            "GIT_CONFIG_NOSYSTEM": "1",
            **extra,
        }

    def git(self, *args):
        result = subprocess.run(["git", *args], env=self.env(), check=True, capture_output=True, text=True)
        return result.stdout.strip()

    def doctor(self, *args, script=None, **env):
        result = subprocess.run(
            [script or self.utils / "scripts/doctor.sh", *args],
            cwd=self.base,
            env=self.env(**env),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.stderr if result.returncode != 2 else "", "")
        return result

    def missing(self, **env):
        """The names of what is missing for every mod, and of what is missing for some tasks."""
        result = self.doctor(**env)
        names = {ALWAYS: [], SOMETIMES: []}
        heading = None
        for line in result.stdout.splitlines():
            if line in names:
                heading = line
            elif line.startswith("  ") and line[2] != " ":
                names[heading].append(line.strip())
        self.assertEqual(result.returncode, 1 if names[ALWAYS] else 0)
        return names[ALWAYS], names[SOMETIMES]

    def assert_missing(self, always=(), sometimes=(), **env):
        self.assertEqual(self.missing(**env), (list(always), list(sometimes)))

    def test_nothing_missing(self):
        result = self.doctor()
        self.assertEqual(result.returncode, 0)
        self.assertRegex(result.stdout, r"^\d+ checked, 0 missing\.\n$")

    def test_everything_missing_is_listed_at_once(self):
        for name in ("csharpier", "jq", "refasmer"):
            (self.bin / name).unlink()
        self.assert_missing(["csharpier"], ["refasmer", "jq"])
        output = self.doctor().stdout
        self.assertIn(
            "  csharpier\n      Needed for: build_all.sh --format\n"
            "      To get it: dotnet tool install --global csharpier\n",
            output,
        )
        self.assertIn(" checked, 3 missing.\n", output)

    def test_every_program_is_checked(self):
        for name in ("dotnet", "python3", "gpg", "flatpak-spawn", *FAKES):
            if name in ("docker", "podman"):
                continue
            with self.subTest(program=name):
                (self.bin / name).rename(self.base / "away")
                always, sometimes = self.missing()
                self.assertTrue(always or sometimes)
                (self.base / "away").rename(self.bin / name)

    def test_an_sdk_that_does_not_suit_global_json_is_missing(self):
        self.program("dotnet", "exit 1")
        self.assert_missing([".NET SDK"])

    def test_one_container_engine_is_enough(self):
        (self.bin / "podman").unlink()
        self.assert_missing()
        self.assert_missing(sometimes=["podman or docker"], CONTAINER_ENGINE="podman")
        (self.bin / "docker").unlink()
        self.assert_missing(sometimes=["podman or docker"])

    def test_programs_that_run_on_the_host_are_looked_up_there(self):
        host = self.base / "host"
        for name in ("flatpak", "pgrep", "pkill"):
            self.program(name, "exit 0", host)
        (host / "bash").symlink_to(shutil.which("bash"))
        self.assert_missing(sometimes=["gamescope"], HOST_PATH=str(host))

    def test_games(self):
        shutil.rmtree(self.utils / "Games/1.4")
        self.assert_missing(sometimes=["RimWorld 1.4"])
        self.assertIn("setup_games.py 1.4 in a terminal", self.doctor().stdout)

        self.write(self.common / "RimWorld/Version.txt", "1.4.3901 rev1\r\n")
        self.write(self.common / "RimWorld/RimWorldLinux", "")
        self.assert_missing(["RimWorld 1.7"])

    def test_steam_runtimes(self):
        for name in RUNTIMES:
            with self.subTest(runtime=name):
                (self.common / name).rename(self.base / "away")
                if name == "SteamLinuxRuntime_4":
                    self.assert_missing(["Steam Linux Runtime 4.0"])
                else:
                    self.assert_missing(sometimes=["Steam Linux Runtime 1.0 and 2.0"])
                (self.base / "away").rename(self.common / name)

    def test_checkouts_and_the_harmony_mod(self):
        shutil.rmtree(self.projects / "Third-Party")
        shutil.rmtree(self.projects / "ilyvion.Laboratory")
        self.harmony.rmdir()
        self.git("-C", self.steamdown, "update-ref", "-d", "refs/remotes/origin/main")
        self.assert_missing(
            ["the Harmony mod", "the DevTools checkout"],
            ["the ilyvion.Laboratory checkout", "the steamdown checkout"],
        )
        self.assert_missing(
            ["the DevTools checkout"],
            ["the ilyvion.Laboratory checkout", "the steamdown checkout"],
            HARMONY_MOD_DIR=str(self.base),
        )

    def test_report_scripts(self):
        shutil.rmtree(self.base / ".claude")
        self.assert_missing(sometimes=["the report scripts in ~/.claude"])

    def test_python_packages(self):
        self.assert_missing(sometimes=["PyYAML for python3"], NO_MODULE="yaml")
        self.assert_missing(sometimes=["Beautiful Soup (bs4) for python3"], NO_MODULE="bs4")

    def test_signing_key(self):
        name = "a key that git can sign with"
        self.write(self.git_config, "[user]\n\tsigningkey = OTHER\n")
        self.assert_missing(sometimes=[name])
        self.write(self.git_config, "[user]\n\temail = GOODKEY\n")
        self.assert_missing()
        self.write(self.git_config, "[gpg]\n\tformat = ssh\n")
        self.assert_missing(sometimes=[name])
        self.write(self.git_config, "[gpg]\n\tformat = ssh\n[user]\n\tsigningkey = a.pub\n")
        self.assert_missing()

    def test_steam_not_running_is_a_note(self):
        self.program("pgrep", "exit 1")
        result = self.doctor()
        self.assertEqual(result.returncode, 0)
        self.assertIn("Steam isn't running.", result.stdout)

    def test_called_through_a_mod(self):
        mod = self.projects / "Mod"
        mod.mkdir()
        (mod / "scripts").symlink_to(self.utils / "scripts")
        result = self.doctor(script=mod / "scripts/doctor.sh")
        self.assertIn(" 0 missing.", result.stdout)

    def test_arguments(self):
        result = self.doctor("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Usage: scripts/doctor.sh", result.stdout)
        self.assertNotIn("set -uo", result.stdout)
        self.assertEqual(self.doctor("--unknown").returncode, 2)


if __name__ == "__main__":
    unittest.main()
