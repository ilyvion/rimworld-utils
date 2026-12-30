#!/usr/bin/env python3
"""Tests that Common.targets makes a build repeat the warnings of a project it doesn't recompile, on a
throwaway project.

Usage: scripts/build-tests/test_warning_replay.py
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
    <PropertyGroup>
        <TargetFramework>net10.0</TargetFramework>
        <RimWorldVersion>1.7</RimWorldVersion>
        <T4Enabled>false</T4Enabled>
        <Nullable>enable</Nullable>
        <AnalysisLevel>preview-all</AnalysisLevel>
        <NoWarn>$(NoWarn);CS0169</NoWarn>
    </PropertyGroup>
</Project>
"""

# Warnings from the compiler and from an analyzer, one with a message of two lines, and one of each
# kind of suppression: NoWarn, a pragma and an attribute.
WARNINGS = """using System;
using System.Diagnostics.CodeAnalysis;

namespace Example;

public static class Code
{
    private static int notReported;

    [Obsolete("100% \\"old\\"; æøå\\nsecond line")]
    public static void Old() { }

    public static void Use()
    {
        Old();
#pragma warning disable CS0618
        Old();
#pragma warning restore CS0618
    }

    public static void Reported()
    {
        try { Use(); } catch (Exception) { }
    }

    [SuppressMessage("Design", "CA1031")]
    public static void Suppressed()
    {
        try { Use(); } catch (Exception) { }
    }
}
"""

NOT_REPEATED = "Example has warnings that this build doesn't show"

CLEAN = "namespace Example;\n\npublic static class Code { }\n"


class WarningReplay(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve() / "a mod"
        self.dir.mkdir()
        # Without it, dotnet uses the newest installed SDK there. .NET 11's has no CA rules for preview-all.
        shutil.copy(ROOT / "global.json", self.dir)
        self.write("Example.csproj", PROJECT)
        self.write(
            "Directory.Build.targets",
            f'<Project><Import Project="{ROOT}/Common.targets" /></Project>',
        )
        self.write("The code.cs", WARNINGS)

    def write(self, name, text):
        (self.dir / name).write_text(text, encoding="utf-8")

    def build(self, *args, code=0, path=os.environ["PATH"]):
        """Builds the project and returns its distinct warnings and errors."""
        result = subprocess.run(
            ["dotnet", "build", "--nologo", *args],
            cwd=self.dir,
            env={**os.environ, "DOTNET_CLI_UI_LANGUAGE": "en", "PATH": path},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            timeout=300,
        )
        self.assertEqual(result.returncode, code, result.stdout)
        self.output = result.stdout
        pattern = r"(?m)^ *(.*: (?:warning|error) \w+: .*)$"
        return sorted(set(re.findall(pattern, result.stdout)))

    def assembly_time(self):
        return (self.dir / "obj/Debug/net10.0/Example.dll").stat().st_mtime_ns

    def test_a_project_that_is_not_recompiled_repeats_its_warnings(self):
        first = self.build()
        codes = [re.search(r"warning (\w+)", line)[1] for line in first]
        self.assertEqual(codes.count("CS0618"), 1, first)
        self.assertEqual(codes.count("CA1031"), 1, first)
        compiled = self.assembly_time()
        self.assertEqual(self.build(), first)
        self.assertEqual(self.build(), first)
        self.assertEqual(self.assembly_time(), compiled, "the project was recompiled")

    def test_a_fixed_warning_is_not_repeated(self):
        self.build()
        self.write("The code.cs", CLEAN)
        self.assertEqual(self.build(), [])
        self.assertEqual(self.build(), [])

    def test_a_project_without_saved_warnings_is_recompiled(self):
        first = self.build()
        (saved,) = self.dir.glob("obj/**/*.sarif")
        saved.unlink()
        self.assertEqual(self.build(), first)
        self.assertTrue(saved.exists())

    def test_damaged_saved_warnings_fail_one_build_that_says_what_to_do(self):
        first = self.build()
        (saved,) = self.dir.glob("obj/**/*.sarif")
        # As two compilers leave it that write it at the same time.
        saved.write_bytes(saved.read_bytes() + b'2.1.0"\n    }\n  ]\n}')
        errors = self.build(code=1)
        self.assertTrue(any(str(saved) in line and "Build again" in line for line in errors), errors)
        self.assertNotIn("Traceback", self.output)
        self.assertEqual(self.build(), first)
        self.assertEqual(self.build(), first)

    def test_saved_warnings_that_are_cut_off_before_the_first_one_fail_one_build(self):
        first = self.build()
        (saved,) = self.dir.glob("obj/**/*.sarif")
        cut_off = saved.read_bytes()[: saved.read_bytes().index(b'"level"')]
        for content in (b"", cut_off, cut_off + b'"level": "note"\n        }'):
            with self.subTest(content=content):
                saved.write_bytes(content)
                errors = self.build(code=1)
                self.assertTrue(any(str(saved) in line and "Build again" in line for line in errors), errors)
                self.assertEqual(self.build(), first)

    def test_a_repeated_warning_fails_a_build_with_warnings_as_errors(self):
        first = self.build()
        errors = [line.replace(": warning ", ": error ") for line in first]
        self.assertEqual(self.build("-warnaserror", code=1), errors)

    def test_a_compile_error_is_reported_until_it_is_fixed(self):
        self.build()
        self.write("The code.cs", CLEAN + "broken\n")
        first = self.build(code=1)
        self.assertTrue(any(": error CS" in line for line in first), first)
        self.assertEqual(self.build(code=1), first)
        self.write("The code.cs", CLEAN)
        self.assertEqual(self.build(), [])

    def test_a_build_without_a_working_python3_says_that_warnings_are_missing(self):
        first = self.build()
        commands = self.dir.parent / "commands"
        commands.mkdir()
        for command in ("dotnet", "sh"):
            (commands / command).symlink_to(Path(shutil.which(command)).resolve())
        with self.subTest("missing"):
            self.assertEqual(self.build("-warnaserror", path=str(commands)), [])
            self.assertIn(NOT_REPEATED, self.output)
        # Like the Microsoft Store's placeholder on Windows.
        python = commands / "python3"
        python.write_text("#!/bin/sh\necho 'error: Python was not found' >&2\nexit 49\n")
        python.chmod(0o755)
        with self.subTest("placeholder"):
            self.assertEqual(self.build("-warnaserror", path=str(commands)), [])
            self.assertIn(NOT_REPEATED, self.output)
        self.assertEqual(self.build(), first)
        self.assertNotIn(NOT_REPEATED, self.output)


class Paths(unittest.TestCase):
    def test_a_files_path_is_printed_as_its_system_writes_it(self):
        for uri, path in (
            ("file:///home/me/a%20mod/Code.cs", "/home/me/a mod/Code.cs"),
            ("file:///C:/a%20mod/Code.cs", r"C:\a mod\Code.cs"),
            ("file://server/share/Code.cs", r"\\server\share\Code.cs"),
        ):
            with self.subTest(uri), tempfile.TemporaryDirectory() as folder:
                location = {
                    "artifactLocation": {"uri": uri},
                    "region": {"startLine": 3, "startColumn": 5},
                }
                result = {
                    "ruleId": "CS0001",
                    "ruleIndex": 0,
                    "level": "warning",
                    "message": {"text": "text"},
                    "locations": [{"physicalLocation": location}],
                }
                run = {"tool": {"driver": {"rules": [{"id": "CS0001"}]}}, "results": [result]}
                log = Path(folder) / "log.sarif"
                log.write_text(json.dumps({"runs": [run]}), encoding="utf-8")
                output = subprocess.check_output(
                    [ROOT / "scripts/replay_warnings.py", log], text=True, encoding="utf-8"
                )
                self.assertEqual(output, f"{path}(3,5): warning CS0001: text\n")


if __name__ == "__main__":
    unittest.main()
