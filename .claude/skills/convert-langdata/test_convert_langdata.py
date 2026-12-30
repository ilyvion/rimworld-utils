#!/usr/bin/env python3
"""Tests of convert_langdata.py, with the project build replaced by made-up generated source."""

import contextlib
import fcntl
import io
import os
import select
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.dont_write_bytecode = True
import convert_langdata  # noqa: E402

GENERATED = """namespace Sample
{{
    internal static partial class LanguageData
    {{
        internal static class Keys
        {{
{keys}
        }}
{members}
    }}
}}
"""

EMPTY = GENERATED.format(keys="", members="")
ONE_KEY = GENERATED.format(
    keys='internal const string A = "My.A";',
    members="internal static global::Verse.TaggedString A { get => "
            "global::Verse.Translator.Translate(global::Sample.LanguageData.Keys.A); }")

SOURCE = 'namespace Sample;\nclass C { string S => "My.A".Translate(); }\n'


class MainTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name, "C.cs")
        self.source.write_text(SOURCE, encoding="utf-8")

    def run_main(self, generated):
        argv = ["convert_langdata.py", "--version", "1.7", str(self.source.parent)]
        with mock.patch.object(convert_langdata, "generate", return_value=generated), \
                mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            convert_langdata.main()
        return output.getvalue()

    def test_key_literal_is_replaced(self):
        self.run_main(ONE_KEY)
        self.assertIn("S => LanguageData.A;", self.source.read_text(encoding="utf-8"))

    def test_each_left_out_group_is_printed_with_its_reason(self):
        messages = ["Key group 'My.{a: Gone}' is left out of this project: no type 'Gone' was found",
                    "Key group 'My.{b: C}' is left out of this project: 'Sample.C' is not an enum"]
        comments = "".join(f"// LanguageData left out: {message}\n" for message in messages)
        output = self.run_main(comments + ONE_KEY)
        self.assertIn("1 keys, 0 key groups", output)
        self.assertEqual([f"  left-out group: {message}" for message in messages],
                         output.splitlines()[1:])
        self.assertIn("S => LanguageData.A;", self.source.read_text(encoding="utf-8"))

    def test_generated_class_without_keys_is_an_error(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_main(EMPTY)
        self.assertIn("has no keys", str(raised.exception.code))
        self.assertEqual(SOURCE, self.source.read_text(encoding="utf-8"))


FAKE_DOTNET = """#!/usr/bin/env bash
echo "$*" >>"$CALLS"
for argument; do
    [[ "$argument" != -p:CompilerGeneratedFilesOutputPath=* ]] || folder=${argument#*=}
done
mkdir -p "$folder"
cp "$GENERATED" "$folder/LanguageData.g.cs"
"""


class BuildTests(unittest.TestCase):
    """Runs the script with a fake dotnet command that writes the generated source."""

    def test_the_build_waits_for_another_scripts_build(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        for name, text in (("bin/dotnet", FAKE_DOTNET), ("LanguageData.g.cs", ONE_KEY), ("calls", ""),
                           ("project/Sample.csproj", ""), ("project/C.cs", SOURCE),
                           ("home/.cache/rimworld-utils/build-lock", "/another/mod\n")):
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        (base / "bin/dotnet").chmod(0o755)

        with open(base / "home/.cache/rimworld-utils/build-lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            process = subprocess.Popen(
                [sys.executable, convert_langdata.__file__, "--version", "1.7", base / "project"],
                env={**os.environ, "PATH": f"{base}/bin:{os.environ['PATH']}", "HOME": f"{base}/home",
                     "CALLS": f"{base}/calls", "GENERATED": f"{base}/LanguageData.g.cs"},
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.addCleanup(process.communicate)
            self.addCleanup(process.kill)
            # Also ready when the script exits, and then without a line.
            ready, _, _ = select.select([process.stderr], [], [], 60)
            self.assertTrue(ready, "the script neither waited nor exited")
            self.assertEqual("Waiting for another build to finish: /another/mod\n", process.stderr.readline())
            time.sleep(0.5)  # Time for a build that doesn't wait after all.
            self.assertEqual("", (base / "calls").read_text())
        _, stderr = process.communicate()
        self.assertEqual(0, process.returncode, stderr)
        self.assertIn("S => LanguageData.A;", (base / "project/C.cs").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
