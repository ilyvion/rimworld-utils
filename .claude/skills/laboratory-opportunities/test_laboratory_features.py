#!/usr/bin/env python3
"""Tests of laboratory_features.py, on a made-up library and mod."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("laboratory_features.py")

CHANGELOG = """# Changelog

## [Unreleased]

### Added

- Not out yet.

## [0.3.0] - 2026-03-01

### Added

- Things have Extra.

## [0.2.0] - 2026-02-01

### Added

- There is a Thing.

## [0.1.0] - 2026-01-01

### Added

- First.
"""

THING = """namespace ilyvion.Laboratory;

/// <summary>A thing.</summary>
[SinceVersion(0, 2, 0)]
[method: SinceVersion(0, 2, 0)]
public sealed class Thing<TOwner, TValue>(
    Func<TOwner, TValue> updater,
    int interval = 1
)
{
    private readonly int _x = 3;

    [SinceVersion(0, 2, 0)]
    public void Clear() => _x.Clear();

    [SinceVersion(0, 3, 0)]
    public string? Extra { get; set; }

    [SinceVersion(0, 4, 0)]
    public bool Later;
}

public static class Old
{
    [SinceVersion(0, 3, 0)]
    [Obsolete(
        "Use another."
    )]
    public static Dictionary<int, List<int>> Make(
        [NotNull] string[] names,
        int count = 0
    )
    {
        return null;
    }
}
"""

CHECK = """<Defs>
  <ilyvion.Laboratory.VersionCheckDef>
    <modName>Mod</modName><majorVersion>0</majorVersion><minorVersion>{}</minorVersion>
  </ilyvion.Laboratory.VersionCheckDef>
</Defs>
"""


class Features(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write("lab/CHANGELOG.md", CHANGELOG)
        self.write("lab/Source/ilyvion.Laboratory/Thing.cs", THING)
        self.write("mod/Directory.Build.props", "<Project><UseLaboratory>true</UseLaboratory></Project>")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_script(self, code, *args):
        result = subprocess.run(
            [sys.executable, SCRIPT, "--laboratory", self.root / "lab", *args, self.root / "mod"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def test_lists_released_features_after_the_declared_version(self):
        self.write("mod/Common/Defs/V.xml", CHECK.format(1))
        out = self.run_script(0)
        self.assertIn("Declared: 0.1.0 (Common/Defs/V.xml)", out)
        self.assertIn("- Things have Extra.", out)
        self.assertIn(
            "- Thing.cs:6: `public sealed class Thing<TOwner, TValue>(Func<TOwner, TValue> updater, int interval = 1)`",
            out,
        )
        self.assertIn("(+1 members)", out)
        self.assertIn("- Thing.cs:17: Thing: `public string? Extra`", out)
        self.assertIn("Old: `public static Dictionary<int, List<int>> Make(string[] names, int count = 0)`", out)
        self.assertNotIn("- First.", out)
        self.assertNotIn("Not out yet", out)
        self.assertNotIn("Later", out)

    def test_since_looks_further_back_or_less_far(self):
        self.write("mod/Common/Defs/V.xml", CHECK.format(3))
        self.assertIn("Nothing newer than 0.3.0", self.run_script(0))
        self.assertIn("There is a Thing", self.run_script(0, "--since", "0.1"))

    def test_missing_def(self):
        self.write("mod/Common/Defs/Other.xml", CHECK.format(1).replace("<modName>", "<modId>other.mod</modId><modName>"))
        self.assertIn("LAB0002", self.run_script(1))

    def test_xml_that_needs_a_newer_version(self):
        self.write("mod/Common/Defs/V.xml", CHECK.format(2))
        self.write("mod/1.7/Defs/T.xml", '<Defs><X Class="ilyvion.Laboratory.Thing"><Extra>a</Extra></X></Defs>')
        self.assertIn("1.7/Defs/T.xml uses Thing.Extra, which needs 0.3.0", self.run_script(1))

    def test_mod_that_does_not_use_the_library(self):
        self.write("mod/Directory.Build.props", "<Project><!-- <UseLaboratory>true</UseLaboratory> --></Project>")
        self.write("mod/Source/A.Tests/A.Tests.csproj", "<Project><UseLaboratory>true</UseLaboratory></Project>")
        self.run_script(2)


if __name__ == "__main__":
    unittest.main()
