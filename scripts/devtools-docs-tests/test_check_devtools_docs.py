#!/usr/bin/env python3
"""Tests for check_devtools_docs.py, with a stand-in for the DevTools repository. Run this file directly."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check_devtools_docs.py"


class CheckDevToolsDocsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.devtools = self.base / "Third-Party" / "DevTools"
        self.overview = self.base / "rimworld-utils" / "devtools" / "overview.md"
        self.overview.parent.mkdir(parents=True)
        (self.base / "rimworld-utils" / "scripts").mkdir()
        shutil.copy(SCRIPT, self.base / "rimworld-utils" / "scripts")

        self.devtools.mkdir(parents=True)
        self.git("init", "-q", "-b", "develop")
        self.checked = self.commit("DevTools/Testing/Expect.cs", "one")
        self.record(self.checked)

    def git(self, *args):
        environment = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgSign=false"]
        return subprocess.run(
            ["git", "-C", self.devtools, *identity, *args],
            check=True,
            stdout=subprocess.PIPE,
            encoding="utf-8",
            env=environment,
        ).stdout.strip()

    def write(self, name, text):
        path = self.devtools / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, name, text):
        self.write(name, text)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"change {name}")
        return self.git("rev-parse", "HEAD")

    def record(self, commit):
        self.overview.write_text(f"# Overview\n\n<!-- devtools checked: {commit} -->\n\nText é\n", encoding="utf-8")

    def run_check(self, *args, scripts="rimworld-utils/scripts"):
        return subprocess.run(
            [sys.executable, self.base / scripts / "check_devtools_docs.py", *args],
            capture_output=True,
            encoding="utf-8",
        )

    def assert_result(self, code, text, result):
        self.assertEqual(code, result.returncode, result.stdout + result.stderr)
        self.assertIn(text, result.stdout + result.stderr)

    def test_unchanged(self):
        self.assert_result(0, "no committed changes", self.run_check())

    def test_change_is_reported_with_the_command_that_shows_it(self):
        head = self.commit("DevTools/Testing/Expect.cs", "two")
        result = self.run_check()
        self.assert_result(1, "DevTools/Testing/Expect.cs", result)
        self.assertIn(f"git -C {self.devtools} diff {self.checked} {head} -- DevTools ", result.stdout)

    def test_changes_that_the_docs_dont_describe_are_left_out(self):
        self.commit("CLAUDE.md", "instructions")
        self.commit("Test_DevTools/Test_Labels.cs", "test")
        self.assert_result(0, "no committed changes", self.run_check())

    def test_rebase_without_code_changes_is_not_reported(self):
        self.git("commit", "-q", "--amend", "-m", "another message")
        self.assertNotEqual(self.checked, self.git("rev-parse", "HEAD"))
        self.assert_result(0, "no committed changes", self.run_check())

    def test_uncommitted_changes_are_listed_but_do_not_count(self):
        self.write("DevTools/Testing/Expect.cs", "two")
        self.write("TODO.md", "notes")
        result = self.run_check()
        self.assert_result(0, "M DevTools/Testing/Expect.cs", result)
        self.assertNotIn("TODO.md", result.stdout)

    def test_recorded_commit_that_is_gone(self):
        self.record("0" * 40)
        self.assert_result(1, "no longer has the commit", self.run_check())

    def test_mark_checked_records_the_commit_that_is_checked_out(self):
        head = self.commit("DevTools/Testing/Expect.cs", "two")
        expected = self.overview.read_text(encoding="utf-8").replace(self.checked, head)
        self.assert_result(0, head, self.run_check("--mark-checked"))
        self.assertEqual(expected, self.overview.read_text(encoding="utf-8"))
        self.assert_result(0, "no committed changes", self.run_check())

    def test_without_devtools(self):
        shutil.rmtree(self.devtools)
        self.assert_result(0, "Skipped", self.run_check())

    def test_missing_or_shortened_commit_is_an_error(self):
        for commit in ("", self.checked[:7]):
            with self.subTest(commit):
                self.record(commit)
                self.assert_result(2, "devtools checked", self.run_check())

    def test_called_through_a_mods_symlink(self):
        (self.base / "mod").mkdir()
        (self.base / "mod" / "scripts").symlink_to("../rimworld-utils/scripts")
        self.commit("DevTools/Testing/Expect.cs", "two")
        self.assert_result(1, "Expect.cs", self.run_check(scripts="mod/scripts"))

    def test_unknown_argument(self):
        self.assert_result(2, "Usage:", self.run_check("--unknown"))


if __name__ == "__main__":
    unittest.main()
