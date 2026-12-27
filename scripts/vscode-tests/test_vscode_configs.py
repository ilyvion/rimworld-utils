#!/usr/bin/env python3
"""Tests tasks.json and launch.json, which every mod's .vscode/ links to.

Usage: scripts/vscode-tests/test_vscode_configs.py
"""

import json
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read_jsonc(name):
    """Reads a JSON file with // comments."""
    text = (ROOT / name).read_text(encoding="utf-8")
    # Strings are matched first, so a // inside one is kept.
    return json.loads(
        re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*', lambda match: match[1] or "", text)
    )


def expand(text, inputs):
    """Returns text once per option of the ${input:...} variable in it."""
    variable = re.search(r"\$\{input:(\w+)\}", text)
    if not variable:
        return [text]
    [options] = [entry["options"] for entry in inputs if entry["id"] == variable[1]]
    return [text.replace(variable[0], option) for option in options]


TASKS = read_jsonc("tasks.json")
LAUNCH = read_jsonc("launch.json")
LABELS = [task["label"] for task in TASKS["tasks"]]


class VsCodeConfigs(unittest.TestCase):
    def test_every_task_a_launch_config_can_start_exists(self):
        for config in LAUNCH["configurations"]:
            for label in expand(config["preLaunchTask"], LAUNCH["inputs"]):
                with self.subTest(config=config["name"], task=label):
                    self.assertIn(label, LABELS)

    def test_every_task_a_task_depends_on_exists(self):
        for task in TASKS["tasks"]:
            if "dependsOn" in task:
                with self.subTest(task=task["label"]):
                    self.assertIn(task["dependsOn"], LABELS)

    def test_labels_are_unique(self):
        self.assertEqual(sorted(LABELS), sorted(set(LABELS)))

    def test_every_command_is_an_executable_script(self):
        for task in TASKS["tasks"]:
            with self.subTest(task=task["label"]):
                self.assertTrue(os.access(ROOT / task["command"], os.X_OK))

    def test_a_versions_build_task_builds_that_version(self):
        for task in TASKS["tasks"]:
            if version := re.fullmatch(r"build (\d+\.\d+)", task["label"]):
                with self.subTest(task=task["label"]):
                    self.assertEqual(task["command"], "scripts/build.sh")
                    self.assertEqual(task["args"], [version[1]])

    def test_all_versions_can_be_built_with_one_task(self):
        commands = {task["label"]: task["command"] for task in TASKS["tasks"]}
        self.assertEqual(commands.get("build all versions"), "scripts/build_all.sh")


if __name__ == "__main__":
    unittest.main()
