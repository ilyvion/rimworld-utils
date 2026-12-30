#!/usr/bin/env python3
"""Tests for update_headers.py, on throwaway repositories. Run this file directly."""

import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "update_headers.py"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPT.parent))

from update_headers import AUTHOR_EMAIL, AUTHOR_NAME, format_years, update_header  # noqa: E402

THIS_YEAR = date.today().year
CODE = "namespace Mod;\n\ninternal class Foo\n{\n    private int number;\n}\n"


def copyright_line(years):
    return f"// Copyright (c) {years} {AUTHOR_NAME}\n"


def header(name, years):
    return f"// {name}\n{copyright_line(years)}\n"


class HeaderTests(unittest.TestCase):
    def update(self, text, years="2024", update_missing=True):
        return update_header(text, "Foo.cs", years, update_missing).text

    def test_years_are_grouped(self):
        self.assertEqual("2010–2013, 2016, 2018–2019", format_years({2016, 2010, 2011, 2012, 2013, 2019, 2018}))

    def test_a_wrong_name_and_wrong_years_are_corrected(self):
        self.assertEqual(
            header("Foo.cs", "2024–2025") + CODE,
            self.update(header("Bar.cs", "2023") + CODE, "2024–2025", update_missing=False),
        )

    def test_missing_lines_are_only_added_on_request(self):
        self.assertEqual(CODE, self.update(CODE, update_missing=False))
        self.assertEqual(header("Foo.cs", "2024") + CODE, self.update(CODE))

    def test_each_missing_line_is_added_to_the_other(self):
        complete = header("Foo.cs", "2024") + CODE
        self.assertEqual(complete, self.update("// Foo.cs\n\n" + CODE))
        self.assertEqual(complete, self.update(copyright_line("2024") + "\n" + CODE))

    def test_a_file_that_ends_with_its_name_gets_the_line_below_it(self):
        self.assertEqual("// Foo.cs\n" + copyright_line("2024"), self.update("// Foo.cs"))

    def test_lines_that_name_others_stay(self):
        others = "// Copyright Karel Kroeze, 2018-2020\n"
        self.assertEqual(header("Foo.cs", "2024") + others + CODE, self.update(others + CODE))
        self.assertEqual("// Foo.cs\n" + others + CODE, self.update(others + CODE, years=""))

    def test_a_comment_that_mentions_a_file_is_not_the_name(self):
        comment = "// Decompiled from Bar.cs\n"
        self.assertEqual(comment + CODE, self.update(comment + CODE, update_missing=False))

    def test_byte_order_mark_and_line_endings_stay(self):
        text = "\ufeff" + CODE.replace("\n", "\r\n")
        updated = self.update(text)
        self.assertEqual("\ufeff" + (header("Foo.cs", "2024") + CODE).replace("\n", "\r\n"), updated)


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.mod = self.base / "mod"
        self.mod.mkdir()
        (self.mod / "scripts").symlink_to(SCRIPT.parent)
        self.git("init", "-q")
        self.write(".gitignore", "/scripts\n/ignored/\n")
        self.commit(2020)

    def git(self, *args, **env):
        return subprocess.run(
            ["git", *args],
            cwd=self.mod,
            check=True,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": "commit.gpgsign",
                "GIT_CONFIG_VALUE_0": "false",
                **env,
            },
        ).stdout.strip()

    def write(self, path, text):
        path = self.mod / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def read(self, path):
        return (self.mod / path).read_bytes().decode()

    def commit(self, year, name=AUTHOR_NAME, email=AUTHOR_EMAIL):
        """Commits everything, and returns the commit's hash."""
        when = f"{year}-06-15T12:00:00"
        self.git("add", "-A")
        self.git(
            "commit",
            "-qm",
            "test",
            GIT_AUTHOR_NAME=name,
            GIT_AUTHOR_EMAIL=email,
            GIT_COMMITTER_NAME=name,
            GIT_COMMITTER_EMAIL=email,
            GIT_AUTHOR_DATE=when,
            GIT_COMMITTER_DATE=when,
        )
        return self.git("rev-parse", "HEAD")

    def commit_by_other(self, year):
        self.commit(year, "Someone Else", "else@example.invalid")

    def run_script(self, *args, code=0, mod=None):
        result = subprocess.run(
            [(mod or self.mod) / "scripts/update_headers.py", *args],
            cwd=self.base,
            capture_output=True,
            text=True,
        )
        output = result.stdout + result.stderr
        self.assertEqual(code, result.returncode, output)
        return output

    def apply(self):
        return self.run_script("--apply", "--update-missing")

    def assert_years(self, years, path="Foo.cs"):
        self.assertIn(copyright_line(years), self.read(path))

    def test_the_years_are_those_of_the_authors_commits(self):
        self.write("Foo.cs", CODE)
        self.commit(2021)
        self.write("Foo.cs", CODE + "// 2\n")
        self.commit_by_other(2022)
        self.write("Foo.cs", CODE + "// 3\n")
        self.commit(2023)
        self.apply()
        self.assertEqual(header("Foo.cs", "2021, 2023") + CODE + "// 3\n", self.read("Foo.cs"))

    def test_nothing_is_written_without_apply(self):
        self.write("Foo.cs", header("Bar.cs", "2020") + CODE)
        self.commit(2021)
        output = self.run_script("--update-missing")
        self.assertIn("Foo.cs: filename: Bar.cs -> Foo.cs", output)
        self.assertIn("Foo.cs: copyright: 2020 -> 2021", output)
        self.run_script("--check", code=1)
        self.assertEqual("", self.git("status", "--porcelain"))

    def test_adding_the_headers_does_not_change_the_years(self):
        self.write("Foo.cs", CODE)
        self.commit(2021)
        self.apply()
        self.assert_years("2021")
        self.assertIn("0 change(s)", self.apply())
        self.commit(2024)
        self.run_script("--check")

    def test_commits_in_git_blame_ignore_revs_do_not_count(self):
        self.write("Foo.cs", CODE)
        self.commit(2021)
        self.write("Foo.cs", CODE.replace("    ", "\t"))
        formatted = self.commit(2023)
        self.write(".git-blame-ignore-revs", f"# Formatting.\n{formatted} # tabs\n")
        self.apply()
        self.assert_years("2021")

    def test_a_commented_out_commit_in_git_blame_ignore_revs_counts(self):
        self.write("Foo.cs", CODE)
        self.commit(2021)
        self.write("Foo.cs", CODE + "// 2\n")
        changed = self.commit(2023)
        self.write(".git-blame-ignore-revs", f"# {changed}\n")
        self.apply()
        self.assert_years("2021, 2023")

    def test_a_file_with_only_ignored_commits_keeps_its_author(self):
        self.write("Foo.cs", CODE)
        moved = self.commit(2021)
        self.write(".git-blame-ignore-revs", moved + "\n")
        self.apply()
        self.assert_years("2021")

    def test_uncommitted_changes_count_as_made_this_year(self):
        for path in ("Foo.cs", "Staged.cs", "Same.cs"):
            self.write(path, f"// {path}\n{CODE}")
        self.commit(2021)
        self.write("Foo.cs", CODE + "// 2\n")
        self.write("Staged.cs", CODE + "// 2\n")
        self.git("add", "Staged.cs")
        self.write("New.cs", CODE)
        self.apply()
        self.assert_years(f"2021, {THIS_YEAR}")
        self.assert_years(f"2021, {THIS_YEAR}", "Staged.cs")
        self.assert_years("2021", "Same.cs")
        self.assert_years(THIS_YEAR, "New.cs")

    def test_a_renamed_file_keeps_its_years(self):
        for name in ("Committed", "Staged", "Moved"):
            self.write(f"{name}.cs", header(f"{name}.cs", "2021") + CODE.replace("Foo", name * 5))
        self.commit(2021)
        self.git("mv", "Committed.cs", "Committed2.cs")
        self.commit(2023)
        self.git("mv", "Staged.cs", "Staged2.cs")
        (self.mod / "Moved.cs").rename(self.mod / "Moved2.cs")
        index = (self.mod / ".git/index").read_bytes()
        self.apply()
        self.assert_years("2021, 2023", "Committed2.cs")
        self.assert_years(f"2021, {THIS_YEAR}", "Staged2.cs")
        self.assert_years(f"2021, {THIS_YEAR}", "Moved2.cs")
        self.assertEqual(index, (self.mod / ".git/index").read_bytes(), "the user's index stays as it is")

    def test_a_repository_without_commits_gets_this_year(self):
        self.git("update-ref", "-d", "HEAD")
        self.write("Foo.cs", CODE)
        self.apply()
        self.assert_years(THIS_YEAR)

    def test_files_that_others_changed_are_listed_until_the_header_names_someone(self):
        self.write("Theirs.cs", CODE)
        self.commit_by_other(2021)
        output = self.run_script()
        self.assertIn("  Theirs.cs: Someone Else (2021)", output)
        self.assertNotIn("copyright line (--update-missing", output)
        self.apply()
        self.assertEqual("// Theirs.cs\n\n" + CODE, self.read("Theirs.cs"))
        self.write("Theirs.cs", "// Theirs.cs\n// Copyright (c) 2021 Someone Else\n\n" + CODE)
        self.commit_by_other(2022)
        self.assertNotIn("Someone Else", self.run_script())
        self.run_script("--check")

    def test_ignored_vendored_and_linked_files_are_left_alone(self):
        self.write(".gitattributes", "Vendored/** linguist-vendored\n")
        self.write("Vendored/Foo.cs", CODE)
        self.write("ignored/Foo.cs", CODE)
        self.write("Mine é.cs", CODE)
        (self.base / "Outside.cs").write_text(CODE)
        (self.mod / "Link.cs").symlink_to("../Outside.cs")
        self.commit(2021)
        self.apply()
        self.assertEqual(CODE, self.read("Vendored/Foo.cs"))
        self.assertEqual(CODE, self.read("ignored/Foo.cs"))
        self.assertEqual(CODE, (self.base / "Outside.cs").read_text())
        self.assert_years("2021", "Mine é.cs")

    def test_a_read_only_file_is_reported_and_the_others_are_written(self):
        self.write("A.cs", CODE)
        self.write("B.cs", CODE)
        self.commit(2021)
        (self.mod / "A.cs").chmod(0o444)
        output = self.run_script("--apply", "--update-missing", code=1)
        self.assertIn("  A.cs: Permission denied", output)
        self.assertIn("1 change(s) made", output)
        self.assertEqual(CODE, self.read("A.cs"))
        self.assert_years("2021", "B.cs")

    def test_check_fails_for_a_wrong_and_for_a_missing_header(self):
        self.write("Foo.cs", header("Foo.cs", "2021") + CODE)
        self.commit(2021)
        self.assertIn("are right", self.run_script("--check"))
        self.write("Foo.cs", header("Foo.cs", "2020") + CODE)
        self.assertIn("Foo.cs: copyright: 2020 -> 2021", self.run_script("--check", code=1))
        self.write("Foo.cs", CODE)
        self.assertIn("Foo.cs: added header", self.run_script("--check", code=1))

    def test_if_used_needs_the_line_in_most_files(self):
        self.write("Foo.cs", header("Foo.cs", "2021") + CODE)
        self.write("Bar.cs", CODE)
        self.commit(2021)
        self.assertIn("not checking", self.run_script("--check", "--if-used"))
        self.run_script("--apply", "--update-missing", "--if-used")
        self.assertEqual(CODE, self.read("Bar.cs"))
        self.write("Third.cs", header("Third.cs", "2021") + CODE)
        self.commit(2021)
        self.assertIn("Bar.cs: added header", self.run_script("--check", "--if-used", code=1))

    def test_a_mod_without_source_files_passes(self):
        self.run_script("--check")
        self.run_script("--check", "--if-used")

    def test_an_incomplete_history_is_refused(self):
        self.write("Foo.cs", CODE)
        self.commit(2021)
        self.git("clone", "-q", "--depth=1", f"file://{self.mod}", str(self.base / "clone"))
        (self.base / "clone/scripts").symlink_to(SCRIPT.parent)
        output = self.run_script("--check", code=4, mod=self.base / "clone")
        self.assertIn("whole git history", output)

    def test_a_folder_inside_another_repository_is_refused(self):
        inner = self.mod / "inner"
        inner.mkdir()
        (inner / "scripts").symlink_to(SCRIPT.parent)
        self.assertIn("isn't the root", self.run_script("--apply", code=4, mod=inner))

    def test_usage_errors(self):
        self.run_script("--aply", code=4)
        self.run_script("--check", "--apply", code=4)
        self.assertIn("Usage:", self.run_script("--help"))


if __name__ == "__main__":
    unittest.main()
