#!/usr/bin/env python3
"""Tests that Common.targets applies a mod's .editorconfig to a project without source files of its own,
such as a test project on a version without in-game tests, on throwaway projects.

Usage: scripts/build-tests/test_editorconfig.py
"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROPERTIES = """    <PropertyGroup>
        <TargetFramework>net10.0</TargetFramework>
        <RimWorldVersion>1.7</RimWorldVersion>
        <T4Enabled>false</T4Enabled>
    </PropertyGroup>
"""

MOD_PROJECT = f"""<Project Sdk="Microsoft.NET.Sdk">
{PROPERTIES}</Project>
"""

# Like Krafs.Publicizer, compiles an attribute that the mod's assembly also has from a file outside the
# mod, and uses it in the generated AssemblyInfo.cs, where the compiler reports CS0436.
TESTS_PROJECT = f"""<Project Sdk="Microsoft.NET.Sdk">
{PROPERTIES}    <ItemGroup>
        <Compile Include="../../package/MarkerAttribute.cs" />
        <AssemblyAttribute Include="Example.MarkerAttribute" />
        <ProjectReference Include="../Mod/Mod.csproj" />
    </ItemGroup>
</Project>
"""

ATTRIBUTE = """namespace Example;

[System.AttributeUsage(System.AttributeTargets.Assembly)]
public sealed class MarkerAttribute : System.Attribute { }
"""


class EditorConfig(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()
        # Without it, dotnet uses the newest installed SDK there.
        (self.dir / "a mod").mkdir()
        shutil.copy(ROOT / "global.json", self.dir / "a mod")
        (self.dir / "a mod/.editorconfig").symlink_to(ROOT / ".editorconfig")
        self.write(
            "a mod/Directory.Build.targets",
            f'<Project><Import Project="{ROOT}/Common.targets" /></Project>',
        )
        self.write("package/MarkerAttribute.cs", ATTRIBUTE)
        self.write("a mod/Mod/MarkerAttribute.cs", ATTRIBUTE)
        self.write("a mod/Mod/Mod.csproj", MOD_PROJECT)
        self.write("a mod/Tests/Tests.csproj", TESTS_PROJECT)

    def write(self, name, text):
        path = self.dir / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def warnings(self):
        result = subprocess.run(
            ["dotnet", "build", "--nologo", "Tests"],
            cwd=self.dir / "a mod",
            env={**os.environ, "DOTNET_CLI_UI_LANGUAGE": "en"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            timeout=300,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        return sorted(set(re.findall(r"(?m)^ *(.*: warning \w+: .*)$", result.stdout)))

    def test_a_project_without_source_files_uses_the_editorconfig(self):
        self.assertEqual(self.warnings(), [])

    def test_a_project_with_source_files_uses_the_editorconfig_once(self):
        # The compiler fails with CS8700 if it is given two .editorconfig files of the same folder.
        self.write("a mod/Tests/Code.cs", "namespace Example;\n\ninternal static class Code { }\n")
        self.assertEqual(self.warnings(), [])

    def test_the_same_warning_in_source_code_is_reported(self):
        self.write(
            "a mod/Tests/Code.cs",
            "namespace Example;\n\ninternal static class Code\n{\n"
            "    public static MarkerAttribute Marker() => new();\n}\n",
        )
        warnings = self.warnings()
        self.assertTrue(warnings)
        for warning in warnings:
            self.assertRegex(warning, r"Code\.cs\(5,\d+\): warning CS0436: ")


if __name__ == "__main__":
    unittest.main()
