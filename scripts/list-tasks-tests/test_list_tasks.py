#!/usr/bin/env python3
"""Tests of scripts/list_tasks.py. Skipped without ~/.claude/scripts/report, such as in CI."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "list_tasks.py"
REPORT_LIB = Path("~/.claude/scripts/report/reportlib.py").expanduser()

TASKS = """# Tasks

### OPP-001 [dx] Open one

### ⌚ OPP-002 [dx] Deferred one

### ✅ OPP-003 [dx] Finished one

### ❌ OPP-004 [dx] Declined one

- [ ] An open box
- [x] A ticked box
"""


@unittest.skipUnless(REPORT_LIB.exists(), "needs ~/.claude/scripts/report")
class ListTasks(unittest.TestCase):
    def run_script(self, *args, text=TASKS):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "TODO.md"
            path.write_text(text)
            result = subprocess.run(
                [sys.executable, SCRIPT, *args, path], capture_output=True, text=True, check=False
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        # Without the line that names the file
        return [line.partition(": ")[2] or line for line in result.stdout.splitlines()[1:]]

    def test_open(self):
        self.assertEqual(
            self.run_script(),
            ["OPP-001 [dx] Open one", "An open box", "2 open tasks, 1 deferred (--deferred lists them)"],
        )

    def test_open_without_deferred_ones(self):
        self.assertEqual(self.run_script(text="- [ ] An open box\n"), ["An open box", "1 open task"])

    def test_deferred(self):
        self.assertEqual(self.run_script("--deferred"), ["OPP-002 [dx] Deferred one", "1 deferred task"])

    def test_completed(self):
        self.assertEqual(
            self.run_script("--completed"), ["OPP-003 [dx] Finished one", "A ticked box", "2 completed tasks"]
        )


if __name__ == "__main__":
    unittest.main()
