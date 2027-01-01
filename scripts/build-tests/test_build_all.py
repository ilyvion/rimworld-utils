#!/usr/bin/env python3
"""Tests when build_all.sh deletes its folder of build logs, and how it corrects headers and formats, on a
throwaway mod with fake build.sh, check_refs.sh, update_headers.py, dotnet and csharpier commands.

Usage: scripts/build-tests/test_build_all.py
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "build_all.sh"

# Fails for the version in FAIL_VERSION.
FAKE_BUILD = """#!/usr/bin/env bash
echo "Code.cs(1,1): warning CS0001: from $1"
[[ "$1" != "${FAIL_VERSION:-}" ]] || { echo "the reason"; exit 1; }
"""

# Ends well after the fake builds do.
FAKE_CHECK_REFS = """#!/usr/bin/env bash
sleep 1
echo "Stale: refs/Other.dll"
exit 1
"""

PINNED = re.search(r"(?m)^CSHARPIER=csharpier@([0-9.]+)$", SCRIPT.read_text("utf-8"))

FAKE_CSHARPIER = """#!/usr/bin/env bash
[[ "$1" != --version ]] || { echo "$INSTALLED_CSHARPIER"; exit; }
echo "installed: $*"
exit "${FORMAT_STATUS:-0}"
"""

FAKE_UPDATE_HEADERS = """#!/usr/bin/env bash
echo "headers: $*"
exit "${HEADERS_STATUS:-0}"
"""

# Changes the file in REFORMATTED, as the formatter does with one that isn't formatted yet.
FAKE_DOTNET = """#!/usr/bin/env bash
echo "dotnet: $*"
[[ -z "${REFORMATTED:-}" ]] || echo "// formatted" >> "$REFORMATTED"
exit "${FORMAT_STATUS:-0}"
"""


class BuildLogs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.temp = self.base / "temp"
        self.temp.mkdir()
        self.write(
            "mod/About/About.xml",
            "<ModMetaData><supportedVersions>\n<li>1.6</li>\n<li>1.7</li>\n"
            "</supportedVersions></ModMetaData>",
        )
        self.write("mod/scripts/build_all.sh", SCRIPT.read_text("utf-8"))
        self.write("mod/scripts/lib.sh", SCRIPT.with_name("lib.sh").read_text("utf-8"))
        self.write("mod/scripts/build.sh", FAKE_BUILD)
        self.write("mod/scripts/check_refs.sh", FAKE_CHECK_REFS)
        self.write("mod/scripts/update_headers.py", FAKE_UPDATE_HEADERS)
        self.write("bin/csharpier", FAKE_CSHARPIER)
        self.write("bin/dotnet", FAKE_DOTNET)
        subprocess.run(["git", "init", "-q", self.base / "mod"], check=True)

    def write(self, path, text):
        path = self.base / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def build_all(self, *args, code=0, folder="mod", **env):
        """Runs build_all.sh by its relative path from the folder, and returns its output and the folders it
        left in the temp directory."""
        inherited = {key: value for key, value in os.environ.items() if key != "REFS_DIR"}
        cwd = self.base / folder
        result = subprocess.run(
            [os.path.relpath(self.base / "mod/scripts/build_all.sh", cwd), *args],
            cwd=cwd,
            env={
                **inherited,
                "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                "TMPDIR": str(self.temp),
                "INSTALLED_CSHARPIER": "0.0.1",
                **env,
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, code, result.stdout)
        return result.stdout, list(self.temp.iterdir())

    def test_the_logs_are_deleted_when_every_version_builds(self):
        output, left = self.build_all()
        self.assertEqual(left, [])
        self.assertIn("warning CS0001: from 1.6", output)
        self.assertIn("warning CS0001: from 1.7", output)

    def test_the_logs_stay_when_a_version_fails(self):
        output, left = self.build_all(code=1, FAIL_VERSION="1.6")
        self.assertEqual(len(left), 1)
        self.assertIn("the reason", (left[0] / "1.6.log").read_text("utf-8"))
        self.assertTrue((left[0] / "1.7.log").exists())
        summary = output.split("=== Summary ===")[1]
        self.assertRegex(summary, rf"(?m)^Build logs: {re.escape(str(left[0]))}$")

    def test_it_builds_its_own_mod_when_called_from_another_folder(self):
        (self.base / "other").mkdir()
        for folder in (".", "other"):
            with self.subTest(folder=folder):
                output, _ = self.build_all(folder=folder)
                self.assertIn("warning CS0001: from 1.7", output)

    def test_an_unknown_option_is_a_usage_error(self):
        output, left = self.build_all("--unknown", code=4)
        self.assertEqual(output, "Unknown option: --unknown\n")
        self.assertEqual(left, [])

    def test_the_logs_are_deleted_when_only_the_formatter_fails(self):
        output, left = self.build_all("--format", code=1, FORMAT_STATUS="1")
        self.assertEqual(left, [])
        self.assertIn("csharpier format: FAILED", output)

    def test_another_version_of_csharpier_is_not_used(self):
        output, _ = self.build_all("--format")
        self.assertNotIn("installed: ", output)
        self.assertRegex(output, r"(?m)^dotnet: tool exec --yes csharpier@[0-9.]+ -- format \.$")

    def test_the_installed_csharpier_is_used_if_it_has_the_pinned_version(self):
        self.assertIsNotNone(PINNED)
        output, _ = self.build_all("--format", INSTALLED_CSHARPIER=PINNED[1])
        self.assertIn("installed: format .\n", output)
        self.assertNotIn("dotnet: ", output)

    def test_headers_are_corrected_before_formatting(self):
        output, _ = self.build_all("--format")
        headers = output.index("headers: --apply --update-missing --if-used\n")
        self.assertLess(headers, output.index("dotnet: tool exec"))

    def commit_in_2020(self, text):
        """Commits Foo.cs as the author whose years update_headers.py keeps, and uses the real script."""
        self.write("mod/scripts/update_headers.py", SCRIPT.with_name("update_headers.py").read_text("utf-8"))
        self.write("mod/Foo.cs", text)
        identity = {
            f"GIT_{role}_{key}": value
            for role in ("AUTHOR", "COMMITTER")
            for key, value in (
                ("NAME", "Alexander Krivács Schrøder"),
                ("EMAIL", "alexschrod@gmail.com"),
                ("DATE", "2020-06-01T12:00:00Z"),
            )
        }
        for args in (["add", "Foo.cs"], ["-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "x"]):
            subprocess.run(["git", *args], cwd=self.base / "mod", env={**os.environ, **identity}, check=True)

    def test_a_file_that_only_the_formatter_changes_gets_the_current_year(self):
        self.commit_in_2020(
            "// Foo.cs\n// Copyright (c) 2020 Alexander Krivács Schrøder\n\nclass Foo { }\n"
        )
        self.build_all("--format", REFORMATTED="Foo.cs")
        text = (self.base / "mod/Foo.cs").read_text("utf-8")
        self.assertRegex(text, r"(?m)^// Copyright \(c\) 2020[–,] ?\d{4} Alexander")

    def test_a_file_whose_header_was_corrected_before_the_formatter_changed_it_gets_the_current_year(self):
        self.commit_in_2020(
            "// Foo.cs\n// Copyright (c) 2019 Alexander Krivács Schrøder\n\nclass Foo { }\n"
        )
        self.build_all("--format", REFORMATTED="Foo.cs")
        text = (self.base / "mod/Foo.cs").read_text("utf-8")
        self.assertRegex(text, r"(?m)^// Copyright \(c\) 2020[–,] ?\d{4} Alexander")

    def test_headers_are_corrected_once_if_the_formatter_changes_nothing(self):
        self.commit_in_2020("class Foo { }\n")
        self.write("mod/scripts/update_headers.py", FAKE_UPDATE_HEADERS)
        output, _ = self.build_all("--format")
        self.assertEqual(output.count("headers: "), 1)

    def test_a_failure_to_correct_headers_after_formatting_fails_after_the_builds(self):
        self.commit_in_2020("class Foo { }\n")
        self.write(
            "mod/scripts/update_headers.py",
            "#!/usr/bin/env bash\n! rg -q formatted Foo.cs\n",
        )
        output, _ = self.build_all("--format", code=1, REFORMATTED="Foo.cs")
        self.assertIn("update_headers.py: FAILED", output.split("=== Summary ===")[1])

    def test_headers_are_left_alone_without_format(self):
        output, _ = self.build_all()
        self.assertNotIn("headers: ", output)

    def test_a_failure_to_correct_headers_fails_after_the_builds(self):
        output, left = self.build_all("--format", code=1, HEADERS_STATUS="4")
        self.assertEqual(left, [])
        self.assertIn("warning CS0001: from 1.7", output)
        self.assertIn("update_headers.py: FAILED", output.split("=== Summary ===")[1])

    def test_the_reference_check_is_printed_before_its_log_is_deleted(self):
        self.write("mod/.deps/originals_config.sh", "")
        output, left = self.build_all()
        self.assertEqual(left, [])
        self.assertIn("Stale: refs/Other.dll", output)


if __name__ == "__main__":
    sys.exit(unittest.main())
