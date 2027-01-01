#!/usr/bin/env python3
"""Tests how steam_session.sh refuses wrong arguments and a missing environment variable.

Usage: scripts/release-workflow-tests/test_steam_session.py
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "steam_session.sh"
VARIABLES = (
    "STEAM_SESSION_REPO",
    "GH_TOKEN",
    "STEAM_USERNAME",
    "STEAM_PASSWORD",
    "STEAM_TFASEED",
    "STEAM_SCRIPT_SESSION",
    "STEAM_SESSION_STATE",
)


class SteamSession(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        # Stands in for GitHub's program, so that nothing is ever sent.
        self.gh = self.folder / "gh"
        self.gh.write_text('#!/usr/bin/env bash\ntouch "$0.called"\nexit 1\n', encoding="utf-8")
        self.gh.chmod(0o755)

    def check_refused(self, message, *args, without=None):
        env = {key: value for key, value in os.environ.items() if key not in VARIABLES}
        env |= {name: str(self.folder / name) for name in VARIABLES if name != without}
        env |= {"HOME": str(self.folder), "PATH": f"{self.folder}:{env['PATH']}"}
        result = subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        self.assertIn(message, result.stderr)
        self.assertFalse(Path(f"{self.gh}.called").exists())

    def test_the_command_has_to_be_known(self):
        for args in ((), ("delete",)):
            with self.subTest(args=args):
                self.check_refused("restore|save", *args)

    def test_every_variable_is_required(self):
        for name in VARIABLES:
            with self.subTest(name=name):
                self.check_refused(f"{name} must be set.", "restore", without=name)


if __name__ == "__main__":
    unittest.main()
