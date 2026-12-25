#!/usr/bin/env python3
"""Tests for changelog_lint.py. Run this file directly."""

import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
sys.path.insert(0, SCRIPTS)

from changelog_lint import lint  # noqa: E402

VALID = """# Changelog

Text about the changelog.

## [Unreleased]

## [1.1.0] - 2024-02-29

### Added

- An entry.
    > [!IMPORTANT]
    > More about it.

### Fixed

* Another entry.

## [1.0.0] 2023-01-01

- No subsection.

[1.0.0]: https://example.com
"""


class LintTests(unittest.TestCase):
    def assert_problem(self, text, line, message):
        problems = lint(text)
        self.assertEqual([line], [number for number, _ in problems], problems)
        self.assertIn(message, problems[0][1])

    def test_accepts_a_valid_changelog(self):
        self.assertEqual([], lint(VALID))

    def test_accepts_any_line_ending(self):
        self.assertEqual([], lint(VALID.replace("\n", "\r\n")))
        self.assertEqual([], lint(VALID.replace("\n", "\r")))

    def test_accepts_the_version_headers_that_the_game_reads(self):
        for header in (
            "## 1.1.0 - 2025-01-01",
            "## 1.1.0 2025-01-01",
            "## v1.1.0-beta.1 - 2025-01-01",
            "## [1.1.0] - 2025-01-01 [YANKED]",
            "## 1.1.0 - 2025-01-01 [yanked]",
            "##[1.1.0] - 2025-01-01",
        ):
            with self.subTest(header):
                self.assertEqual([], lint(f"{header}\n\n- Entry.\n"))

    def test_reports_headers_that_the_game_does_not_show(self):
        for header in (
            "## 1.1.0",
            "## [1.1.0]",
            "## Older versions",
            "## [1.1.0] - January 2025",
            "## [1.1.0] - 20201-03-26",
            "## [1.1.0] - 2025-1-1",
            "##1.1.0 - 2025-01-01",
            " ## [1.1.0] - 2025-01-01",
            "## [Unreleased] soon",
        ):
            with self.subTest(header):
                self.assert_problem(f"# Changelog\n\n{header}\n\n- Entry.\n", 3, "neither")

    def test_reports_dates_that_do_not_exist(self):
        for date in ("2025-02-30", "2025-13-01", "2023-02-29"):
            with self.subTest(date):
                self.assert_problem(f"## [1.0.0] - {date}\n\n- Entry.\n", 1, date)

    def test_reports_a_repeated_version(self):
        section = "## [1.0.0] - 2025-01-01\n\n- Entry.\n\n"
        self.assert_problem(section + section, 5, "already on line 1")

    def test_reports_a_released_version_without_entries(self):
        newer = "## [1.1.0] - 2025-01-02\n\n"
        older = "## [1.0.0] - 2025-01-01\n\n"
        self.assert_problem(f"{newer}{older}- Entry.\n", 1, "1.1.0 has no entries")
        self.assert_problem(f"{newer}- Entry.\n\n{older}", 5, "1.0.0 has no entries")

    def test_reports_a_subsection_without_entries(self):
        text = "## [1.0.0] - 2025-01-01\n\n### Added\n\n### Fixed\n\n- Entry.\n"
        self.assert_problem(text, 3, "'Added' has no entries")

    def test_reports_a_subsection_header_without_a_space(self):
        text = "## [1.0.0] - 2025-01-01\n\n###Added\n\n- Entry.\n"
        self.assert_problem(text, 3, "isn't a subsection header")

    def test_reports_a_file_without_versions(self):
        self.assert_problem("# Changelog\n", 1, "no version")


class CommandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        subprocess.run(["git", "init", "-q", self.root], check=True)
        os.symlink(SCRIPTS, os.path.join(self.root, "scripts"))
        self.write("CHANGELOG.md", VALID)

    def write(self, name, text, encoding="utf-8"):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding=encoding) as stream:
            stream.write(text)

    def run_lint(self, *args, **env):
        environment = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
        return subprocess.run(
            ["scripts/changelog_lint.py", *args],
            cwd=self.root,
            env={**environment, "PYTHONDONTWRITEBYTECODE": "1", **env},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
        )

    def test_passes_a_valid_project(self):
        result = self.run_lint()
        self.assertEqual(0, result.returncode, result.stderr)

    def test_accepts_a_byte_order_mark(self):
        self.write("CHANGELOG.md", "## [1.0.0] - 2025-01-01\n\n- Entry.\n", "utf-8-sig")
        self.assertEqual(0, self.run_lint().returncode)

    def test_checks_translated_changelogs_in_every_load_folder(self):
        names = (
            "Languages/German/ChangeLogs/Update.md",
            "Common/Languages/French (Français)/ChangeLogs/Update.md",
        )
        for name in names:
            self.write(name, "## [1.0.0] - 2025-02-30\n\n- Entry.\n")
        result = self.run_lint()
        self.assertEqual(1, result.returncode)
        for name in names:
            self.assertIn(f"{name}:1: ", result.stdout)

    def test_annotates_the_line_in_a_workflow(self):
        self.write("CHANGELOG.md", "# Changelog\n\n## 1.0.0\n")
        result = self.run_lint(GITHUB_ACTIONS="true")
        self.assertEqual(1, result.returncode)
        self.assertIn("::error file=CHANGELOG.md,line=3,", result.stdout)

    def test_fails_when_there_is_no_changelog(self):
        os.remove(os.path.join(self.root, "CHANGELOG.md"))
        self.assertEqual(2, self.run_lint().returncode)

    def test_rejects_unknown_options(self):
        self.assertEqual(2, self.run_lint("--unknown").returncode)


if __name__ == "__main__":
    unittest.main()
