#!/usr/bin/env python3
"""Tests for blame_ignore.py, on throwaway repositories. Run this file directly."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "blame_ignore.py"
FILE_NAME = ".git-blame-ignore-revs"
CODE = "class Foo\n{\n    int number;\n}\n"
INDENTED = CODE.replace("    ", "\t")


class BlameIgnoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.mod = self.base / "mod"
        self.mod.mkdir()
        (self.mod / "scripts").symlink_to(SCRIPT.parent)
        self.git("init", "-q")
        self.write(".gitignore", "/scripts\n")
        self.commit("chore: start")

    def environment(self):
        return {
            **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
            "GIT_CONFIG_GLOBAL": os.devnull,
            "PYTHONDONTWRITEBYTECODE": "1",
            **{f"GIT_{role}_NAME": "test" for role in ("AUTHOR", "COMMITTER")},
            **{f"GIT_{role}_EMAIL": "test@example.invalid" for role in ("AUTHOR", "COMMITTER")},
        }

    def git(self, *args):
        result = subprocess.run(
            ["git", *args], cwd=self.mod, env=self.environment(), check=True, capture_output=True, text=True
        )
        return result.stdout.strip()

    def write(self, path, text):
        (self.mod / path).write_text(text, encoding="utf-8")

    def commit(self, subject, **files):
        """Commits the files, whose names are given without .cs, and returns the commit."""
        for name, text in files.items():
            self.write(f"{name}.cs", text)
        self.git("add", ".")
        self.git("commit", "-q", "--allow-empty", "-m", subject)
        return self.git("rev-parse", "HEAD")

    def run_script(self, *args, code=0):
        result = subprocess.run(
            [self.mod / "scripts/blame_ignore.py", *args],
            # The folder it is called from doesn't matter.
            cwd=self.base,
            env=self.environment(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(code, result.returncode, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def listed(self):
        return (self.mod / FILE_NAME).read_text(encoding="utf-8")

    def assert_suggested(self, revision, sign):
        output = self.run_script("check", code=1)
        self.assertIn(f"1 commit(s) that look mechanical and aren't in {FILE_NAME}", output)
        self.assertIn(revision[:12], output)
        self.assertIn(sign, output)

    def test_ordinary_commits_are_not_suggested(self):
        self.commit("feat: add Foo", Foo=CODE)
        self.commit("refactor: rename the number", Foo=CODE.replace("number", "count"))
        self.assertIn("No commit looks like it is missing", self.run_script("check"))
        self.assertEqual("", self.run_script("check", "--summary"))

    def test_changed_whitespace_is_suggested_whatever_the_message_says(self):
        self.commit("feat: add Foo", Foo=CODE)
        self.assert_suggested(self.commit("fix: tabs", Foo=INDENTED), "changes only whitespace")

    def test_rewrapped_lines_with_a_trailing_comma_are_suggested(self):
        self.commit("feat: add Foo", Foo="F(one, two);\n")
        self.assert_suggested(self.commit("update", Foo="F(\n    one,\n    two,\n);\n"), "line breaks")

    def test_whitespace_with_another_change_is_not_suggested(self):
        self.commit("feat: add Foo", Foo=CODE, Bar=CODE)
        self.commit("refactor: tidy", Foo=INDENTED, Bar=CODE.replace("number", "count"))
        self.run_script("check")

    def test_changed_header_lines_are_suggested(self):
        header = "// Foo.cs\n// Copyright (c) {} Alexander Krivács Schrøder\n\n"
        self.commit("feat: add Foo", Foo=header.format(2024) + CODE)
        revision = self.commit("correct the years", Foo=header.format("2024–2025") + CODE)
        self.assert_suggested(revision, "only filename and copyright lines")

    def test_messages_are_taken_at_their_word_only_for_changed_lines_and_mechanical_types(self):
        for subject in ("chore: run csharpier", "Reformat files", "style(ui)!: fix lints", "chore: update file headers"):
            with self.subTest(subject=subject):
                self.commit("feat: add Foo", Foo=CODE)
                revision = self.commit(subject, Foo=CODE.replace("int number", "private int number"))
                self.assert_suggested(revision, "says '")
                self.run_script("reject", revision, "Looked at.")
        self.commit("feat(ui): format numbers", Foo=CODE.replace("number", "count"))
        self.commit("docs: explain formatting", Foo=CODE.replace("number", "total"))
        self.commit("chore: silence lint", Bar=CODE)
        self.run_script("check")

    def test_changes_in_very_many_files_are_suggested(self):
        names = [f"File{number}" for number in range(25)]
        self.commit("feat: add files", **dict.fromkeys(names, CODE))
        changed = CODE.replace("int number", "private int number")
        self.commit("chore: one file fewer", **dict.fromkeys(names[1:], changed))
        self.run_script("check")
        revision = self.commit("chore: bring up to par", **dict.fromkeys(names, CODE.replace("int", "long")))
        self.assert_suggested(revision, "changes lines in 25 files")

    def test_listed_and_rejected_commits_are_not_suggested_again(self):
        self.commit("feat: add Foo", Foo=CODE)
        first = self.commit("style: tabs", Foo=INDENTED)
        second = self.commit("style: spaces", Foo=CODE)
        output = self.run_script("check", code=1)
        self.assertLess(output.index(first[:12]), output.index(second[:12]), "the oldest comes first")
        self.assertIn("2 commit(s)", self.run_script("check", "--summary", code=1))
        self.run_script("add", first[:10], "Tabs.")
        self.run_script("reject", second, "Not so mechanical.")
        self.run_script("check")

    def test_entries_are_in_the_order_of_the_history(self):
        revisions = [self.commit(f"chore: {number}") for number in range(4)]
        self.write(FILE_NAME, f"# About this file.\n\n# One.\n{revisions[1]}\n")
        self.run_script("add", revisions[3], "Three.")
        self.run_script("reject", revisions[2], "Two.")
        self.run_script("add", revisions[0], "Zero.")
        self.assertEqual(
            f"# About this file.\n\n# Zero.\n{revisions[0]}\n\n# One.\n{revisions[1]}\n\n"
            f"# Two.\n# {revisions[2]}\n\n# Three.\n{revisions[3]}\n",
            self.listed(),
        )

    def test_entries_fit_between_hashes_without_comments(self):
        revisions = [self.commit(f"chore: {number}") for number in range(3)]
        self.write(FILE_NAME, f"{revisions[0]}\n{revisions[2]}\n")
        self.run_script("add", revisions[1], "One.")
        self.assertEqual(f"{revisions[0]}\n\n# One.\n{revisions[1]}\n\n{revisions[2]}\n", self.listed())

    def test_a_new_entry_does_not_take_the_comment_of_a_rejected_one(self):
        revisions = [self.commit(f"chore: {number}") for number in range(3)]
        self.write(FILE_NAME, f"# Zero.\n# {revisions[0]}\n# Two.\n{revisions[2]}\n")
        self.run_script("add", revisions[1], "One.")
        self.assertEqual(
            f"# Zero.\n# {revisions[0]}\n\n# One.\n{revisions[1]}\n\n# Two.\n{revisions[2]}\n", self.listed()
        )

    def test_a_long_reason_is_wrapped_and_git_can_read_the_file(self):
        self.commit("feat: add Foo", Foo=CODE)
        revision = self.commit("style: tabs", Foo=INDENTED)
        self.run_script("add", "HEAD", "word " * 50)
        self.assertEqual(revision, self.listed().splitlines()[-1])
        self.assertLessEqual(max(map(len, self.listed().splitlines())), 100)
        self.assertGreater(len(self.listed().splitlines()), 3)
        blame = self.git("blame", "-s", "--abbrev=40", "--ignore-revs-file", FILE_NAME, "Foo.cs")
        self.assertNotIn(revision, blame)

    def test_a_commit_is_not_added_twice(self):
        revision = self.commit("chore: change")
        self.run_script("reject", revision, "No.")
        before = self.listed()
        for command in ("add", "reject"):
            self.assertIn("rejected already, in line 2", self.run_script(command, revision[:10], "Yes.", code=4))
        self.assertEqual(before, self.listed())

    def test_hashes_that_git_cannot_use_are_reported(self):
        revision = self.commit("chore: change")
        gone = "1234567890" * 4
        self.write(FILE_NAME, f"{revision[:10]}\n# Gone.\n# {gone}\n")
        output = self.run_script("check", code=1)
        self.assertIn(f"line 1: {revision[:10]} is abbreviated; its full hash is {revision}", output)
        self.assertIn(f"line 3: {gone} isn't in the current branch", output)
        self.assertIn("2 of its hashes are wrong", self.run_script("check", "--summary", code=1))

    def test_an_amended_commit_is_reported_and_cannot_be_added(self):
        old = self.commit("chore: change")
        self.run_script("add", old, "Change.")
        self.git("commit", "-q", "--amend", "--allow-empty", "-m", "chore: another")
        self.assertIn(f"{old} isn't in the current branch", self.run_script("check", code=1))
        (self.mod / FILE_NAME).unlink()
        self.assertIn("isn't in the current branch", self.run_script("add", old, "Change.", code=4))
        self.assertFalse((self.mod / FILE_NAME).exists())

    def test_wrong_usage(self):
        revision = self.commit("chore: change")
        for args in (
            (),
            ("list",),
            ("check", "--all"),
            ("add", revision),
            ("add", revision, " "),
            ("add", "nothing", "Why."),
            ("add", "--all", "Why."),
            ("add", revision, revision),
        ):
            with self.subTest(args=args):
                self.run_script(*args, code=4)
        self.assertFalse((self.mod / FILE_NAME).exists())

    def test_a_shallow_clone_is_refused(self):
        self.commit("chore: change")
        clone = self.base / "clone"
        self.git("clone", "-q", "--depth=1", f"file://{self.mod}", str(clone))
        (clone / "scripts").symlink_to(SCRIPT.parent)
        self.mod = clone
        self.assertIn("whole git history", self.run_script("check", code=4))


if __name__ == "__main__":
    sys.exit(unittest.main())
