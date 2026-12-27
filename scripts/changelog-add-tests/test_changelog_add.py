#!/usr/bin/env python3
"""Tests of scripts/changelog_add.sh. Run this file directly."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "changelog_add.sh"
LAB = "ilyvion's Laboratory"
HEAD = "# Changelog\n\n## [Unreleased]\n"
RELEASED = (
    "\n## [1.0.0] - 2026-01-01\n\n### Dependencies\n\n- ilyvion's Laboratory: v0.30.0\n\n"
    "> [!IMPORTANT]  \n> This release requires an update to ilyvion's Laboratory!\n\n"
    "[Unreleased]: https://example.com\n"
)


def note(name):
    return f"\n> [!IMPORTANT]  \n> This release requires an update to {name}!\n"


def dependency(version, name=LAB):
    return f"\n### Dependencies\n\n- {name}: {version}\n{note(name)}"


FIXED = "\n### Fixed\n\n- A bug.\n"


class ChangelogAddTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "CHANGELOG.md"

    def run_script(self, before, *args):
        self.path.write_text(before, encoding="utf-8")
        return subprocess.run(
            [SCRIPT, "-f", self.path, *args], capture_output=True, text=True, check=False
        )

    def check(self, before, args, after):
        result = self.run_script(before, *args)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(after, self.path.read_text(encoding="utf-8"))

    def check_refused(self, before, args, code):
        result = self.run_script(before, *args)
        self.assertEqual(code, result.returncode, result.stderr)
        self.assertEqual(before, self.path.read_text(encoding="utf-8"))
        self.assertNotEqual("", result.stderr)

    def test_adds_a_dependency_with_its_note_before_the_other_sections(self):
        self.check(
            HEAD + FIXED + RELEASED,
            ["Dependencies", f"{LAB}: v0.35.0"],
            HEAD + dependency("v0.35.0") + FIXED + RELEASED,
        )

    def test_adds_a_dependency_to_an_empty_unreleased_section(self):
        self.check(
            HEAD + RELEASED,
            ["Dependencies", f"{LAB}: v0.35.0"],
            HEAD + dependency("v0.35.0") + RELEASED,
        )

    def test_adds_a_dependency_when_nothing_follows_the_unreleased_heading(self):
        self.check(HEAD, ["Dependencies", f"{LAB}: 0.35.0"], HEAD + dependency("v0.35.0"))

    def test_replaces_the_version_of_a_listed_dependency(self):
        self.check(
            HEAD + dependency("v0.33.0") + FIXED + RELEASED,
            ["dependencies", f"- {LAB}: v0.35.0"],
            HEAD + dependency("v0.35.0") + FIXED + RELEASED,
        )

    def test_adds_a_missing_note_to_a_listed_dependency(self):
        self.check(
            HEAD + f"\n### Dependencies\n\n- {LAB}: v0.35.0\n" + RELEASED,
            ["Dependencies", f"{LAB}: v0.35.0"],
            HEAD + dependency("v0.35.0") + RELEASED,
        )

    def test_adds_a_second_dependency_and_a_plain_entry_to_the_list(self):
        self.check(
            HEAD + dependency("v0.35.0") + FIXED + RELEASED,
            ["Dependencies", "Harmony: v2.4", "Core is no longer optional."],
            HEAD
            + f"\n### Dependencies\n\n- {LAB}: v0.35.0\n- Harmony: v2.4\n"
            + "- Core is no longer optional.\n"
            + note(LAB)
            + note("Harmony")
            + FIXED
            + RELEASED,
        )

    def test_removes_a_dependency_and_the_section_it_leaves_empty(self):
        self.check(
            HEAD + dependency("v0.35.0") + FIXED + RELEASED,
            ["--remove-dependency", LAB],
            HEAD + FIXED + RELEASED,
        )
        self.check(
            HEAD + dependency("v0.35.0") + RELEASED, ["--remove-dependency", LAB], HEAD + RELEASED
        )

    def test_removes_only_the_named_dependency(self):
        self.check(
            HEAD
            + f"\n### Dependencies\n\n- {LAB}: v0.35.0\n- Harmony: v2.4\n"
            + note(LAB)
            + note("Harmony")
            + RELEASED,
            ["--remove-dependency", LAB],
            HEAD + dependency("v2.4", "Harmony") + RELEASED,
        )

    def test_refuses_to_remove_a_dependency_only_a_release_lists(self):
        self.check_refused(HEAD + FIXED + RELEASED, ["--remove-dependency", LAB], 1)

    def test_refuses_a_changelog_without_an_unreleased_section(self):
        for args in (["Dependencies", f"{LAB}: v0.35.0"], ["Fixed", "A bug."]):
            with self.subTest(args):
                self.check_refused("# Changelog\n" + RELEASED, args, 1)

    def test_refuses_usage_errors_and_changes_nothing(self):
        for args in (
            ["--remove-dependency"],
            ["--remove-dependency", LAB, "extra"],
            ["--unknown"],
            ["Removed", "A feature."],
            ["Dependencies", f"{LAB}: v0.35.0", 'A "quoted" entry'],
        ):
            with self.subTest(args):
                self.check_refused(HEAD + FIXED + RELEASED, args, 4)

    def test_an_entry_that_looks_like_a_dependency_is_a_plain_entry_elsewhere(self):
        self.check(
            HEAD + FIXED + RELEASED,
            ["Fixed", "Works with: v2"],
            HEAD + FIXED + "- Works with: v2\n" + RELEASED,
        )


if __name__ == "__main__":
    unittest.main()
