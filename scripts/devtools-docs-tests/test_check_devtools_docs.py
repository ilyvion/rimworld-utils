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


EXPECT = """public static class Expect
{
  public static void AreEqual<T>(T expected, T actual, string message = null)
  public static T Throws<T>([InstantHandle] Action action) where T : Exception
  private static void Signal(bool result)
}
"""

# Each has a version for 1.6 that must not be compared with the one for 1.7.
COMMON_PROPS = """<Project>
  <Choose>
    <When Condition="'$(RimWorldVersion)' == '1.7'">
      <ItemGroup><PackageReference Include="Lib.Harmony" Version="[3.0.0]"><ExcludeAssets>runtime</ExcludeAssets></PackageReference></ItemGroup>
    </When>
    <When Condition="'$(RimWorldVersion)' == '1.6'">
      <ItemGroup><PackageReference Include="Lib.Harmony" Version="[2.4.2]" /></ItemGroup>
    </When>
  </Choose>
</Project>
"""
DEVTOOLS_PROJECT = """\ufeff<?xml version="1.0" encoding="utf-8"?>
<Project>
  <ItemGroup Condition=" '$(RimWorldVersion)' == '1.6' "><PackageReference Include="Lib.Harmony.Ref" Version="2.4.3" /></ItemGroup>
  <ItemGroup Condition=" '$(RimWorldVersion)' == '1.7' "><PackageReference Include="Lib.Harmony" Version="[3.0.0]" /></ItemGroup>
</Project>
"""
TESTS_PROJECT = """<Project>
  <ItemGroup><PackageReference Include="Lib.Harmony" Version="[3.0.0]" /></ItemGroup>
</Project>
"""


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
        self.common_props = self.base / "rimworld-utils" / "Common.props"
        self.common_props.write_text(COMMON_PROPS, encoding="utf-8")
        self.write("DevTools/DevTools.csproj", DEVTOOLS_PROJECT)
        self.write("Test_DevTools/Test_DevTools.csproj", TESTS_PROJECT)
        self.checked = self.commit("DevTools/Testing/Expect.cs", EXPECT)
        self.document("assertions.md", "`AreEqual<T>(T expected, T actual)`, `Throws`\n")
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

    def document(self, name, text):
        (self.overview.parent / name).write_text(text, encoding="utf-8")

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
        head = self.commit("DevTools/Testing/Expect.cs", EXPECT + "// two")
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
        head = self.commit("DevTools/Testing/Expect.cs", EXPECT + "// two")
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
        self.commit("DevTools/Testing/Expect.cs", EXPECT + "// two")
        self.assert_result(1, "Expect.cs", self.run_check(scripts="mod/scripts"))

    def test_name_that_devtools_lacks_is_reported_with_its_first_line(self):
        self.document("gotchas.md", "Prose Words\n\n`Gone.Method` and `new Gone()`\n")
        result = self.run_check()
        self.assert_result(1, "devtools/gotchas.md:3: Gone\n", result)
        self.assertIn("devtools/gotchas.md:3: Method\n", result.stdout)
        self.assertEqual(1, result.stdout.count("Gone"))
        self.assertNotIn("Prose", result.stdout)

    def test_name_in_a_code_block_is_checked(self):
        self.document("gotchas.md", "1. Step:\n   ```csharp\n   new Gone();\n   ```\n   Prose\n")
        result = self.run_check()
        self.assert_result(1, "devtools/gotchas.md:3: Gone\n", result)
        self.assertNotIn("Prose", result.stdout)

    def test_known_names_are_not_reported(self):
        self.commit("DevTools/Attributes.cs", "class RetryAttribute;")
        self.commit("Test_DevTools/Test_Labels.cs", "class HiddenThere;")
        self.record(self.git("rev-parse", "HEAD"))
        for name in ("TestKit/TestScene.cs", "scripts/run.sh", "scripts/run-tests/test_run.py"):
            path = self.base / "rimworld-utils" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"In_{path.stem}", encoding="utf-8")
        names = "`[Retry(2)]` `Test_Labels.cs` `TestScene` `In_TestScene` `In_run` `JobDefOf`"
        self.document("gotchas.md", names)
        self.assert_result(0, "no committed changes", self.run_check())
        self.document("gotchas.md", names + " `HiddenThere` `In_test_run`")
        result = self.run_check()
        self.assert_result(1, "gotchas.md:1: HiddenThere", result)
        self.assertIn("gotchas.md:1: In_test_run", result.stdout)

    def test_only_committed_names_count(self):
        self.write("DevTools/New.cs", "class Uncommitted;")
        self.document("gotchas.md", "`Uncommitted`")
        self.assert_result(1, "gotchas.md:1: Uncommitted", self.run_check())

    def test_unknown_names_are_reported_next_to_changes(self):
        self.document("gotchas.md", "`Gone`")
        self.commit("DevTools/Other.cs", "two")
        result = self.run_check()
        self.assert_result(1, "gotchas.md:1: Gone", result)
        self.assertIn("DevTools has changed", result.stdout)

    def test_expect_method_that_assertions_lacks(self):
        self.document("assertions.md", "`AreEqual`, but Throws only in prose\n")
        result = self.run_check()
        self.assert_result(1, "lacks methods of Expect:\n  Throws\n", result)
        self.assertNotIn("Signal", result.stdout)

    def test_expect_without_methods_is_an_error(self):
        self.record(self.commit("DevTools/Testing/Expect.cs", "moved"))
        self.document("assertions.md", "")
        self.assert_result(2, "found no public methods", self.run_check())

    def test_other_harmony_version_than_common_props(self):
        self.common_props.write_text(COMMON_PROPS.replace("3.0.0", "3.0.1"), encoding="utf-8")
        result = self.run_check()
        self.assert_result(1, "Lib.Harmony [3.0.1]", result)
        self.assertIn("  DevTools/DevTools.csproj: Lib.Harmony [3.0.0]\n", result.stdout)
        self.assertIn("  Test_DevTools/Test_DevTools.csproj: Lib.Harmony [3.0.0]\n", result.stdout)
        self.assertNotIn("2.4", result.stdout)

    def test_other_harmony_package_in_one_project(self):
        project = TESTS_PROJECT.replace('"Lib.Harmony" Version="[3.0.0]"', '"Lib.Harmony.Ref" Version="2.4.3"')
        self.record(self.commit("Test_DevTools/Test_DevTools.csproj", project))
        result = self.run_check()
        self.assert_result(1, "  Test_DevTools/Test_DevTools.csproj: Lib.Harmony.Ref 2.4.3\n", result)
        self.assertNotIn("DevTools/DevTools.csproj", result.stdout)

    def test_harmony_version_for_1_6_is_not_compared(self):
        self.common_props.write_text(COMMON_PROPS.replace("2.4.2", "2.5.0"), encoding="utf-8")
        self.assert_result(0, "no committed changes", self.run_check())

    def test_project_without_harmony_is_an_error(self):
        self.record(self.commit("DevTools/DevTools.csproj", "<Project />"))
        self.assert_result(2, "found no Harmony version for 1.7 in DevTools/DevTools.csproj", self.run_check())

    def test_unknown_argument(self):
        self.assert_result(2, "Usage:", self.run_check("--unknown"))


if __name__ == "__main__":
    unittest.main()
