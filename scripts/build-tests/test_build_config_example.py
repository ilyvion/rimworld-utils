#!/usr/bin/env python3
"""Tests that build_config.example.sh has every variable the scripts read from a mod's
.vscode/build_config.sh, and no others.

Usage: scripts/build-tests/test_build_config_example.py
"""

import re
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
EXAMPLE = SCRIPTS.parent / "build_config.example.sh"


def variables_read():
    """The variables that build.sh asks config_vars for, and the other scripts build_config_vars."""
    build = (SCRIPTS / "build.sh").read_text("utf-8")
    arguments = re.search(r'\$\(config_vars "\$CONFIG_FILE" ([^)]*)\)', build)[1]
    names = set(arguments.replace("\\\n", " ").split())
    for script in SCRIPTS.glob("*.sh"):
        for arguments in re.findall(r"\$\(build_config_vars ([^)]*)\)", script.read_text("utf-8")):
            names.update(arguments.split())
    return names


class Example(unittest.TestCase):
    def setUp(self):
        self.text = EXAMPLE.read_text("utf-8")

    def values(self, text):
        """The variables that are set after sourcing the text."""
        printed = subprocess.run(
            ["bash", "-c", 'eval "$1"; for name in "${@:2}"; do [[ -v $name || -v ${name}[@] ]] && echo "$name"; done; :',
             "bash", text, *variables_read()],
            env={"HOME": "/home/someone", "PATH": "/usr/bin:/bin"},
            check=True, capture_output=True, text=True,
        )
        self.assertEqual(printed.stderr, "")
        return set(printed.stdout.split())

    def test_it_has_exactly_the_variables_that_the_scripts_read(self):
        names = variables_read()
        self.assertLessEqual({"MOD_NAME", "EXTRA_FILES", "GABS_LAUNCH_ARGS", "GAMES_DIR"}, names)
        self.assertEqual(set(re.findall(r"^#?([A-Z][A-Z0-9_]*)=", self.text, re.M)), names)

    def test_a_copy_sets_only_the_required_variable(self):
        self.assertEqual(self.values(self.text), {"MOD_NAME"})

    def test_the_commented_out_lines_are_valid(self):
        active = re.sub(r"^#(?=[A-Z][A-Z0-9_]*=|    \"|\)$)", "", self.text, flags=re.M)
        # Bash doesn't count an empty array as set.
        empty = set(re.findall(r"^([A-Z0-9_]+)=\(\)$", active, re.M))
        self.assertEqual(self.values(active), variables_read() - empty)


if __name__ == "__main__":
    sys.exit(unittest.main())
