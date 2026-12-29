#!/usr/bin/env python3
"""Tests that release_mod.yml's steps that use the mod's folder take the mod's name literally,
whatever characters it has.

The steps' scripts run in a temporary folder. Needs PyYAML and zip.

Usage: scripts/release-workflow-tests/test_mod_path.py
"""

import os
import re
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = yaml.safe_load(
    (ROOT / ".github/workflows/release_mod.yml").read_text(encoding="utf-8")
)
STEPS = WORKFLOW["jobs"]["release"]["steps"]


class ModPath(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def run_step(self, name):
        """Runs a step's script as GitHub Actions does, and adds its outputs to self.values."""
        [step] = [step for step in STEPS if step.get("name") == name]

        def expand(text):
            return re.sub(
                r"\$\{\{\s*(.*?)\s*\}\}", lambda match: self.values[match[1]], text
            )

        output = self.folder / "output"
        output.write_text("")
        result = subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c"]
            + [expand(step["run"])],
            cwd=self.folder,
            env={
                **os.environ,
                **{key: expand(value) for key, value in step.get("env", {}).items()},
                "GITHUB_OUTPUT": str(output),
                "GITHUB_REF": "refs/tags/v1.2.0",
            },
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, f"{name}: {result.stderr}")
        for line in output.read_text().splitlines():
            key, value = line.split("=", 1)
            self.values[f"steps.{step['id']}.outputs.{key}"] = value

    def check(self, mod_name):
        self.values = {"inputs.mod_name": mod_name}
        self.run_step("Generate Variables")
        self.run_step("Create Mod Folder")
        mod = self.folder / mod_name
        self.assertTrue(mod.is_dir(), sorted(os.listdir(self.folder)))

        (mod / "About").mkdir()
        (mod / "About/PublishedFileId.txt").write_text("123\n")
        self.run_step("Zip Mod")
        with zipfile.ZipFile(self.folder / f"{mod_name}.zip") as archive:
            self.assertIn(f"{mod_name}/About/PublishedFileId.txt", archive.namelist())

        self.run_step("Check for Published File ID")
        self.assertEqual(
            self.values["steps.published_file_id_check.outputs.exists"], "true"
        )
        self.run_step("Get Mod Item ID")
        self.assertEqual(self.values["steps.mod_item_id.outputs.itemid"], "123")

    def test_plain_name(self):
        self.check("Mod")

    def test_name_with_spaces(self):
        self.check("My New Mod")

    def test_name_with_shell_syntax(self):
        self.check('My $(echo "New") Mod')


if __name__ == "__main__":
    unittest.main()
