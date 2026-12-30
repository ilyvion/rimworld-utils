#!/usr/bin/env python3
"""Tests that fetch-description.sh replaces a mod's SteamDescription.txt only when that is confirmed.

A stand-in for curl answers in place of Steam.

Usage: scripts/steam-tools-tests/test_fetch_description.py
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "fetch-description.sh"
ANSWER = {
    "response": {
        "publishedfiledetails": [{"result": 1, "title": "Mod", "description": "New\r\ntext\r\n"}]
    }
}


class FetchDescription(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="fetch-description.")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        curl = self.base / "bin/curl"
        curl.parent.mkdir()
        curl.write_text(f"#!/usr/bin/env bash\necho '{json.dumps(ANSWER)}'\n", "utf-8")
        curl.chmod(0o755)
        self.mod = self.base / "Mod"
        (self.mod / "About").mkdir(parents=True)
        (self.mod / "About/PublishedFileId.txt").write_text("123\n", "utf-8")
        self.description = self.mod / "SteamDescription.txt"
        self.description.write_text("Old\n", "utf-8")

    def run_script(self, *args, answer=""):
        return subprocess.run(
            [SCRIPT, *args],
            cwd=self.mod,
            env={**os.environ, "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}"},
            input=answer,
            capture_output=True,
            text=True,
        )

    def test_it_replaces_nothing_without_a_yes(self):
        for answer in ("", "n\n", "\n"):
            with self.subTest(answer=answer):
                result = self.run_script(answer=answer)
                self.assertEqual(result.returncode, 1)
                self.assertIn(str(self.mod), result.stdout)
                self.assertIn("--yes", result.stderr)
                self.assertEqual(self.description.read_text("utf-8"), "Old\n")

    def test_it_saves_the_description_once_confirmed(self):
        for args, answer in (((), "y\n"), (("--yes",), "")):
            with self.subTest(args=args):
                self.description.write_text("Old\n", "utf-8")
                result = self.run_script(*args, answer=answer)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.description.read_text("utf-8"), "New\ntext\n")

    def test_unknown_arguments_are_a_usage_error(self):
        self.assertEqual(self.run_script("--no").returncode, 4)
        self.assertEqual(self.description.read_text("utf-8"), "Old\n")


if __name__ == "__main__":
    unittest.main()
