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

    def test_table_rows_and_long_titles(self):
        text = f"| ID | Title |\n| --- | --- |\n| BUG-1 | Open |\n| ✅ BUG-2 | Done |\n\n- [ ] {'x' * 200}\n"
        self.assertEqual(self.run_script(text=text), ["BUG-1 | Open", "x" * 139 + "…", "2 open tasks"])

    def test_boxes_in_code_blocks_are_no_tasks(self):
        self.assertEqual(self.run_script(text="- [ ] A\n\n```\n- [ ] B\n```\n"), ["A", "1 open task"])

    def test_without_a_file_it_reads_the_task_files_of_the_project_it_is_called_through(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "scripts").symlink_to(SCRIPT.parent)
            for name in ("TODO.md", "README.md", "CHANGELOG.md"):
                (root / name).write_text(f"\n- [ ] In {name}\n")
            (root / "REPORT.md").write_text("# Report\n\n### OPP-001 [dx] In a report\n")
            result = subprocess.run(
                [sys.executable, "scripts/list_tasks.py"], cwd=root, capture_output=True, text=True, check=False
            )
        self.assertEqual((0, ""), (result.returncode, result.stderr))
        self.assertEqual(
            result.stdout.splitlines(),
            ["REPORT.md (1)", "  3: OPP-001 [dx] In a report", "TODO.md (1)", "  2: In TODO.md", "2 open tasks"],
        )

    def test_missing_file_is_an_error(self):
        result = subprocess.run(
            [sys.executable, SCRIPT, "/nonexistent/TODO.md"], capture_output=True, text=True, check=False
        )
        self.assertEqual((2, ""), (result.returncode, result.stdout))
        self.assertIn("error: /nonexistent/TODO.md", result.stderr)


if __name__ == "__main__":
    unittest.main()
