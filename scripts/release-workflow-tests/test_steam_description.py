#!/usr/bin/env python3
"""Tests what the workflows that write to Steam run from rimworld-utils: that the files are checked out,
and what update_steam_description.yml passes to steam_workshop_update.py.

Usage: scripts/release-workflow-tests/test_steam_description.py
"""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


def steps(workflow):
    [job] = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))["jobs"].values()
    return job["steps"]


def with_imports(name):
    """The file and the modules next to it or in folders there that it imports, directly or not."""
    needed = {name}
    if name.endswith(".py"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for module in re.findall(r"^(?:from|import) ([\w.]+)", text, re.M):
            imported = str(Path(name).parent / f"{module.replace('.', '/')}.py")
            if (ROOT / imported).exists():
                needed |= with_imports(imported)
    return needed


class SparseCheckout(unittest.TestCase):
    def check(self, workflow):
        checked_out = set()
        needed = set()
        for step in steps(workflow):
            if step.get("with", {}).get("repository") == "ilyvion/rimworld-utils":
                checked_out |= set(step["with"]["sparse-checkout"].split())
            for name in re.findall(r"rimworld-utils/([\w./-]+\.(?:py|sh))", step.get("run", "")):
                needed |= with_imports(name)
        self.assertTrue(needed)
        self.assertEqual(needed - checked_out, set())
        self.assertEqual([name for name in sorted(checked_out) if not (ROOT / name).is_file()], [])

    def test_release(self):
        self.check("release_mod.yml")

    def test_update_steam_description(self):
        self.check("update_steam_description.yml")

    def test_withdraw_release(self):
        self.check("withdraw_release.yml")


class UpdateStep(unittest.TestCase):
    def arguments(self, check_only):
        """The arguments the step passes to steam_workshop_update.py."""
        [step] = [s for s in steps("update_steam_description.yml") if "pipx run" in s.get("run", "")]
        self.assertEqual(step["env"]["CHECK_ONLY"], "${{ inputs.check_only }}")
        with tempfile.TemporaryDirectory() as folder:
            mod = Path(folder)
            (mod / "About").mkdir()
            (mod / "About" / "PublishedFileId.txt").write_text("123\r\n", encoding="utf-8")
            pipx = mod / "pipx"
            pipx.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@"\n', encoding="utf-8")
            pipx.chmod(0o755)
            env = {
                **os.environ,
                "PATH": f"{mod}:{os.environ['PATH']}",
                "STEAM_SCRIPT_SESSION": "session.json",
                "CHECK_ONLY": check_only,
            }
            output = subprocess.run(
                ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]],
                cwd=mod,
                env=env,
                check=True,
                stdout=subprocess.PIPE,
                text=True,
            ).stdout.splitlines()
        self.assertEqual(output[:3], ["run", "rimworld-utils/scripts/steam_workshop_update.py", "123"])
        return output[3:]

    def test_updates_the_description(self):
        self.assertEqual(
            self.arguments("false"),
            ["--description-from", "SteamDescription.txt", "--session-file", "session.json"],
        )

    def test_check_only_logs_in_without_updating(self):
        arguments = self.arguments("true")
        self.assertIn("--check-login", arguments)
        self.assertEqual(arguments[arguments.index("--versions-from") + 1], "About/About.xml")
        self.assertEqual(arguments[arguments.index("--session-file") + 1], "session.json")


if __name__ == "__main__":
    unittest.main()
