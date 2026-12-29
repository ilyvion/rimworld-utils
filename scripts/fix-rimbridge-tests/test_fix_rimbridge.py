#!/usr/bin/env python3
"""Tests fix_rimbridge.py on a throwaway Steam folder with made-up library files, and that gabs-launch.sh runs it.

Nothing is downloaded: the package that nuget.org would send is made up too.

Usage: scripts/fix-rimbridge-tests/test_fix_rimbridge.py
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "launch-tests")]
import fix_rimbridge  # noqa: E402
import test_launch_commands  # noqa: E402

BROKEN = b"broken library"
FIXED = b"fixed library"
WORKSHOP = "steamapps/workshop/content/294100/3727949765/1.6/Assemblies/Lib.GAB.dll"
LOCAL = "steamapps/common/RimWorld/Mods/RimBridgeServer/1.6/Assemblies/Lib.GAB.dll"


def package(library):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr(fix_rimbridge.FIXED_FILE, library)
    return data.getvalue()


class FixRimBridge(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        (self.base / "steamapps/common").mkdir(parents=True)
        self.download = mock.Mock(side_effect=lambda *_, **__: io.BytesIO(package(FIXED)))
        for patch in (
            mock.patch.object(fix_rimbridge, "BROKEN", fix_rimbridge.sha256(BROKEN)),
            mock.patch.object(fix_rimbridge, "FIXED", fix_rimbridge.sha256(FIXED)),
            mock.patch.object(fix_rimbridge.urllib.request, "urlopen", self.download),
            mock.patch.dict(os.environ, NUGET_PACKAGES=str(self.base / "packages")),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, path, data):
        path = self.base / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def cache(self, data):
        return self.write(f"packages/lib.gab/1.0.7/{fix_rimbridge.FIXED_FILE}", data)

    def run_script(self):
        """Returns the exit code and the output."""
        output = io.StringIO()
        arguments = ["fix_rimbridge.py", str(self.base / "steamapps/common")]
        with (
            mock.patch.object(sys, "argv", arguments),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            return fix_rimbridge.main(), output.getvalue()

    def test_both_copies_get_the_library_of_the_nuget_folder(self):
        self.cache(FIXED)
        copies = [self.write(path, BROKEN) for path in (WORKSHOP, LOCAL)]
        copies[0].chmod(0o755)
        code, output = self.run_script()
        self.assertEqual(code, 0)
        for copy in copies:
            self.assertEqual(copy.read_bytes(), FIXED)
            self.assertIn(str(copy), output)
            self.assertEqual(list(copy.parent.iterdir()), [copy])
        self.assertEqual(copies[0].stat().st_mode & 0o777, 0o755)
        self.download.assert_not_called()

    def test_a_fixed_copy_is_left_alone_until_an_update_breaks_it_again(self):
        self.cache(FIXED)
        copy = self.write(WORKSHOP, BROKEN)
        self.run_script()
        self.assertEqual(self.run_script(), (0, ""))
        copy.write_bytes(BROKEN)
        self.run_script()
        self.assertEqual(copy.read_bytes(), FIXED)

    def test_the_library_is_downloaded_if_the_nuget_folder_does_not_have_it(self):
        for name, cached in {"missing": None, "changed": b"something else"}.items():
            with self.subTest(cached=name):
                if cached:
                    self.cache(cached)
                copy = self.write(LOCAL, BROKEN)
                self.assertEqual(self.run_script()[0], 0)
                self.assertEqual(copy.read_bytes(), FIXED)

    def test_an_unknown_library_is_not_replaced(self):
        copy = self.write(WORKSHOP, b"a later version")
        code, output = self.run_script()
        self.assertEqual(code, 0)
        self.assertIn("unknown version", output)
        self.assertEqual(copy.read_bytes(), b"a later version")

    def test_nothing_happens_without_rimbridgeserver(self):
        self.assertEqual(self.run_script(), (0, ""))
        self.download.assert_not_called()

    def test_a_bad_download_changes_nothing(self):
        copy = self.write(WORKSHOP, BROKEN)
        for name, response in {
            "offline": OSError("no network"),
            "another library": lambda *_, **__: io.BytesIO(package(b"tampered")),
            "not a package": lambda *_, **__: io.BytesIO(b"<html>"),
        }.items():
            with self.subTest(response=name):
                self.download.side_effect = response
                code, output = self.run_script()
                self.assertEqual(code, 1)
                self.assertIn("only ASCII", output)
                self.assertEqual(copy.read_bytes(), BROKEN)


class Launch(test_launch_commands.LaunchCommands):
    """Uses the fake game of LaunchCommands, without its tests."""

    GABS = {"GABP_SERVER_PORT": "1234", "GABP_TOKEN": "token"}

    def launch_log(self, version, **env):
        _, args = self.gabs(version, **env)
        self.assertTrue(args, "The game wasn't started")
        return (self.mod / f".savedatafolder/{version}/launch-build.log").read_text()

    def test_live_sessions_on_1_6_run_the_script(self):
        library = self.common / "RimWorld/Mods/RimBridgeServer/1.6/Assemblies/Lib.GAB.dll"
        self.write(library, "a later version")
        self.assertIn(str(library), self.launch_log("1.6", **self.GABS))
        self.assertNotIn(str(library), self.launch_log("1.6"))
        self.assertNotIn(str(library), self.launch_log("1.7", **self.GABS))

    def test_the_game_starts_even_if_the_script_fails(self):
        library = self.common / "RimWorld/Mods/RimBridgeServer/1.6/Assemblies/Lib.GAB.dll"
        self.write(library, "")
        library.chmod(0)
        self.assertIn("Could not fix", self.launch_log("1.6", **self.GABS))


def load_tests(loader, _tests, _pattern):
    suite = loader.loadTestsFromTestCase(FixRimBridge)
    suite.addTests(Launch(name) for name in vars(Launch) if name.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
