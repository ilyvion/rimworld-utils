#!/usr/bin/env python3
"""Tests which folders test_folder_lib.sh deletes when a script asks it for a new one.

Usage: scripts/test-folder-tests/test_new_test_folder.py
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "test_folder_lib.sh"


class NewTestFolder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        # A process that has ended, and whose ID nothing else has got yet.
        ended = subprocess.Popen(["true"])
        ended.wait()
        self.ended = ended.pid

    def make(self, name):
        folder = self.temp / name
        folder.mkdir()
        (folder / "log").touch()
        return folder

    def new_folder(self, name="some-tests"):
        """Asks for a folder as a script does; returns its path and the script's process ID."""
        result = subprocess.run(
            ["bash", "-c", f'source "{LIBRARY}"; folder=$(new_test_folder "$1") || exit; echo "$$ $folder"', "-", name],
            env={**os.environ, "TMPDIR": str(self.temp)},
            stdout=subprocess.PIPE,
            text=True,
            check=True,
        )
        pid, folder = result.stdout.rstrip("\n").split(" ", 1)
        return Path(folder), pid

    def test_the_new_folder_is_empty_and_names_the_script_and_its_process(self):
        folder, pid = self.new_folder()
        self.assertEqual(folder.parent, self.temp)
        self.assertTrue(folder.name.startswith(f"some-tests.{pid}."), folder.name)
        self.assertEqual(list(folder.iterdir()), [])

    def test_folders_of_earlier_runs_are_deleted(self):
        earlier = self.make(f"some-tests.{self.ended}.abc123")
        folder, _ = self.new_folder()
        self.assertFalse(earlier.exists())
        self.assertTrue(folder.exists())

    def test_the_folder_of_a_run_that_is_still_going_is_kept(self):
        going = self.make(f"some-tests.{os.getpid()}.abc123")
        self.new_folder()
        self.assertTrue((going / "log").exists())

    def test_folders_of_other_scripts_and_programs_are_kept(self):
        names = (
            f"some-tests-too.{self.ended}.abc123",
            f"some-tests.other.{self.ended}.abc123",
            f"other-tests.{self.ended}.abc123",
            "some-tests.abc123",
            "some-tests.word.abc123",
        )
        for name in names:
            self.make(name)
        self.new_folder()
        for name in names:
            with self.subTest(name):
                self.assertTrue((self.temp / name / "log").exists())

    def test_what_a_link_points_to_is_kept(self):
        target = self.make("target")
        (self.temp / f"some-tests.{self.ended}.abc123").symlink_to(target)
        self.new_folder()
        self.assertTrue((target / "log").exists())


if __name__ == "__main__":
    unittest.main()
