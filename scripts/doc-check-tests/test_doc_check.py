#!/usr/bin/env python3
"""Tests of scripts/doc_check.sh. Run this file directly. Needs rg."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
VERSION = "<modVersion>1.2.3</modVersion>"
OLD_VERSION = '<modVersion IgnoreIfNoMatchingField="True">1.2.3</modVersion>'


def about(after_versions=VERSION, versions=("1.6", "1.7"), before_versions=""):
    supported = "".join(f"\n        <li>{v}</li>" for v in versions)
    return (
        f"<ModMetaData>\n    <name>Test Mod</name>\n    {before_versions}\n"
        f"    <supportedVersions>{supported}\n    </supportedVersions>\n"
        f"    {after_versions}\n    <description>Frobnicates.</description>\n</ModMetaData>\n"
    )


class DocCheckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.mod = Path(folder.name) / "TestMod"
        self.mod.mkdir()
        (self.mod / "scripts").symlink_to(SCRIPTS)
        self.write("Directory.Build.props", "<VersionPrefix>1.2.3</VersionPrefix>\n")
        self.write("About/About.xml", about())

    def write(self, name, text):
        path = self.mod / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def run_script(self, *args):
        return subprocess.run(
            [self.mod / "scripts/doc_check.sh", *args], capture_output=True, text=True, check=False
        )

    def check_passes(self, *args):
        result = self.run_script(*args)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertNotIn("PROBLEM", result.stdout)
        return result.stdout

    def check_problem(self, text):
        result = self.run_script()
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        problems = [line for line in result.stdout.splitlines() if line.startswith("PROBLEM: ")]
        self.assertEqual(1, len(problems), result.stdout)
        self.assertIn(text, problems[0])

    # The description's size

    def test_a_description_is_measured_in_bytes(self):
        self.write("SteamDescription.txt", "é" * 10)
        self.assertIn("OK: 20 bytes (limit 7999)", self.check_passes())

    def test_a_description_can_have_7999_bytes(self):
        self.write("SteamDescription.txt", "é" * 3999 + "a")
        self.assertIn("OK: 7999 bytes", self.check_passes())

    def test_a_description_of_8000_bytes_is_too_long(self):
        self.write("SteamDescription.txt", "é" * 4000)
        self.check_problem("8000 bytes (limit 7999)")

    def test_a_description_is_measured_as_it_is_sent(self):
        # steam_workshop_update.py sends LF line endings and no trailing whitespace.
        self.write("SteamDescription.txt", "a\r\n" * 3999 + "a \r\n\r\n")
        self.assertIn("OK: 7999 bytes", self.check_passes())

    def test_a_description_that_cannot_be_measured_is_a_problem(self):
        (self.mod / "SteamDescription.txt").write_bytes(b"\xff\xfe")
        result = self.run_script()
        self.assertEqual(1, result.returncode)
        self.assertIn("PROBLEM: ", result.stdout)

    def test_a_mod_can_have_no_description(self):
        self.assertIn("(none)", self.check_passes())

    def test_a_description_can_have_double_quotes(self):
        self.write("SteamDescription.txt", 'A "quoted" word.\n')
        self.check_passes()

    def test_a_description_must_not_mention_a_rimworld_version(self):
        self.write("SteamDescription.txt", "Works on 1.6.\n")
        self.check_problem("mentions a RimWorld version")

    # <modVersion>

    def test_the_versions_must_match(self):
        self.write("About/About.xml", about("<modVersion>1.2.2</modVersion>"))
        self.check_problem("<modVersion> is 1.2.2, <VersionPrefix> is 1.2.3")

    def test_the_mod_version_must_exist(self):
        self.write("About/About.xml", about(""))
        self.check_problem("no <modVersion>")

    def test_the_mod_version_must_not_come_before_the_supported_versions(self):
        self.write("About/About.xml", about("", before_versions=VERSION))
        self.check_problem("<modVersion> doesn't come right after <supportedVersions>")

    def test_nothing_can_stand_between_the_supported_versions_and_the_mod_version(self):
        self.write("About/About.xml", about(f"<modIconPath>Icon</modIconPath>\n    {VERSION}"))
        self.check_problem("<modVersion> doesn't come right after <supportedVersions>")

    def test_comments_can_stand_between_the_supported_versions_and_the_mod_version(self):
        self.write("About/About.xml", about(f"<!-- One.\n -->\n    <!-- Two. -->\n    {VERSION}"))
        self.check_passes()

    def test_a_mod_for_versions_before_1_4_needs_the_attribute(self):
        self.write("About/About.xml", about(OLD_VERSION, ("1.3", "1.7")))
        self.check_passes()
        self.write("About/About.xml", about(VERSION, ("1.3", "1.7")))
        self.check_problem('lacks IgnoreIfNoMatchingField="True"')

    def test_a_mod_for_newer_versions_must_not_have_the_attribute(self):
        self.write("About/About.xml", about(OLD_VERSION))
        self.check_problem("no supported version is older than 1.4")

    # Keywords

    def test_keywords_are_found_in_the_documents_and_the_wiki(self):
        self.write("README.md", "It FROBNICATES.\n")
        self.write("../TestMod.wiki/Home.md", "How to frobnicate.\n")
        out = self.check_passes("frobnicate")
        for hit in ("README.md:1:", "About/About.xml:9:", "../TestMod.wiki/Home.md:1:"):
            self.assertIn(hit, out)

    def test_the_help_is_the_whole_header(self):
        lines = self.run_script("--help").stdout.splitlines()
        self.assertTrue(lines[0].startswith("Checks a mod's"), lines[0])
        self.assertEqual("  4  usage error, or ripgrep is missing", lines[-1])

    def test_an_unknown_option_is_a_usage_error(self):
        self.assertEqual(4, self.run_script("--unknown").returncode)


if __name__ == "__main__":
    unittest.main()
