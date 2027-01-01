#!/usr/bin/env python3
"""Tests how release_mod.yml's "Upload to Steam Workshop" step logs in: with SteamCMD's stored session
if there is one, and with the credentials only if that login fails.

The step's script runs with stand-ins for SteamCMD and steam_guard.py. Needs PyYAML and ripgrep.

Usage: scripts/release-workflow-tests/test_steam_upload.py
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = yaml.safe_load(
    (ROOT / ".github/workflows/release_mod.yml").read_text(encoding="utf-8")
)
[STEP] = [
    step
    for step in WORKFLOW["jobs"]["release"]["steps"]
    if step.get("name") == "Upload to Steam Workshop"
]

SESSION = '"InstallConfigStore"\n{\n\t"ConnectCache"\n\t{\n\t\t"1a2b"\t\t"3c4d"\n\t}\n}\n'
NO_SESSION = '"InstallConfigStore"\n{\n}\n'
# SteamCMD's own output, with its color codes.
LOGIN = "\x1b[0mLogging in user 'user' [U:1:1] to Steam Public...\x1b[0m"
LOGGED_IN = f"\x1b[0m\x1b[1mLogging in using cached credentials.\n{LOGIN}OK\n"
NOT_LOGGED_IN = f"{LOGIN}FAILED (Invalid Password)\n"

WITH_SESSION = "+login user +workshop_build_item"
WITH_CREDENTIALS = "+login user password GUARD +workshop_build_item"


class SteamUpload(unittest.TestCase):
    def upload(self, config, *runs):
        """Runs the step with a config.vdf, or none, and an exit code and output for each run of SteamCMD.

        Returns the step's result and the arguments of each run.
        """
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for name in ["home/Steam/config", "Mod", "rimworld-utils/scripts", "steamcmd"]:
                (folder / name).mkdir(parents=True)
            if config is not None:
                (folder / "home/Steam/config/config.vdf").write_text(config)
            (folder / "rimworld-utils/scripts/steam_guard.py").write_text('print("GUARD")\n')
            for number, (status, output) in enumerate(runs, 1):
                (folder / f"steamcmd/status{number}").write_text(str(status))
                (folder / f"steamcmd/output{number}").write_text(output)
            steamcmd = folder / "steamcmd/steamcmd.sh"
            steamcmd.write_text(
                "#!/usr/bin/env bash\n"
                'cd "$(dirname "$0")"\n'
                'echo "$*" >>calls\n'
                "number=$(wc -l <calls)\n"
                'cat "output$number"\n'
                'exit "$(<"status$number")"\n'
            )
            steamcmd.chmod(0o755)
            result = subprocess.run(
                ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", STEP["run"]],
                cwd=folder,
                env={
                    **os.environ,
                    "HOME": str(folder / "home"),
                    "RUNNER_TEMP": str(folder),
                    "STEAMCMD_DIR": str(folder / "steamcmd"),
                    "STEAM_USERNAME": "user",
                    "STEAM_PASSWORD": "password",
                    "ITEM_ID": "123",
                    "MOD_PATH": "./Mod",
                    "CHANGENOTE": "Changes",
                    "PREVIEW_CHANGED": "false",
                },
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.stderr, "")
            return result, (folder / "steamcmd/calls").read_text().splitlines()

    def assert_logins(self, calls, *logins):
        self.assertEqual(len(calls), len(logins), calls)
        for call, login in zip(calls, logins):
            self.assertIn(login, call)

    def test_no_config_file_logs_in_with_the_credentials(self):
        result, calls = self.upload(None, (0, LOGGED_IN))
        self.assertEqual(result.returncode, 0)
        self.assert_logins(calls, WITH_CREDENTIALS)

    def test_config_file_without_a_session_logs_in_with_the_credentials(self):
        result, calls = self.upload(NO_SESSION, (0, LOGGED_IN))
        self.assertEqual(result.returncode, 0)
        self.assert_logins(calls, WITH_CREDENTIALS)

    def test_stored_session_is_used_without_the_password(self):
        result, calls = self.upload(SESSION, (0, LOGGED_IN))
        self.assertEqual(result.returncode, 0)
        self.assert_logins(calls, WITH_SESSION)

    def test_rejected_session_falls_back_to_the_credentials(self):
        result, calls = self.upload(SESSION, (5, NOT_LOGGED_IN), (0, LOGGED_IN))
        self.assertEqual(result.returncode, 0)
        self.assertIn("::warning title=Steam Session::", result.stdout)
        self.assert_logins(calls, WITH_SESSION, WITH_CREDENTIALS)

    def test_failed_upload_after_a_session_login_does_not_log_in_again(self):
        result, calls = self.upload(
            SESSION, (6, LOGGED_IN + "ERROR! Failed to update workshop item (Failure).\n")
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("but the upload failed", result.stdout)
        self.assert_logins(calls, WITH_SESSION)

    def test_failed_login_with_the_credentials_fails_the_step(self):
        result, calls = self.upload(None, (5, NOT_LOGGED_IN))
        self.assertEqual(result.returncode, 1)
        self.assert_logins(calls, WITH_CREDENTIALS)


if __name__ == "__main__":
    unittest.main()
