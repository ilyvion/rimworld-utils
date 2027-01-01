#!/usr/bin/env python3
"""Tests the list of references that Common.targets writes for scripts/check_patches.sh, on a throwaway
project.

Usage: scripts/build-tests/test_reference_list.py
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
    <PropertyGroup>
        <TargetFramework>net10.0</TargetFramework>
        <RimWorldVersion Condition="'$(RimWorldVersion)'==''">1.7</RimWorldVersion>
        <T4Enabled>false</T4Enabled>
        <AssemblyName>0Named</AssemblyName>
        <AppendTargetFrameworkToOutputPath>false</AppendTargetFrameworkToOutputPath>
        <OutputPath>../../$(RimWorldVersion)/Assemblies</OutputPath>
        <DefaultItemExcludes>$(DefaultItemExcludes);obj/**</DefaultItemExcludes>
        <SupportedRimWorldVersions>1.6;1.7</SupportedRimWorldVersions>
    </PropertyGroup>
    <ItemGroup>
        <ProjectReference Include="../../Other/Other.csproj" />
    </ItemGroup>
</Project>
"""

OTHER_PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
    <PropertyGroup>
        <TargetFramework>net10.0</TargetFramework>
        <T4Enabled>false</T4Enabled>
        <DefaultItemExcludes>$(DefaultItemExcludes);obj/**</DefaultItemExcludes>
    </PropertyGroup>
</Project>
"""


class ReferenceList(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.mod = Path(temp.name).resolve() / "a mod"
        self.project = self.mod / "Source/Mod"
        self.project.mkdir(parents=True)
        (self.mod / "Other").mkdir()
        # Without it, dotnet uses the newest installed SDK there.
        shutil.copy(ROOT / "global.json", self.mod)
        (self.mod / "Directory.Build.targets").write_text(
            f'<Project><Import Project="{ROOT}/Common.targets" /></Project>', encoding="utf-8"
        )
        (self.project / "Mod.csproj").write_text(PROJECT, encoding="utf-8")
        (self.mod / "Other/Other.csproj").write_text(OTHER_PROJECT, encoding="utf-8")

    def build(self, version, *options):
        result = subprocess.run(
            ["dotnet", "build", "--nologo", f"-property:RimWorldVersion={version}", *options],
            cwd=self.project,
            env={**os.environ, "DOTNET_CLI_UI_LANGUAGE": "en"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            timeout=300,
        )
        self.assertEqual(result.returncode, 0, result.stdout)

    def list_of(self, version):
        return self.project / f"obj/references/{version}/0Named.txt"

    def check_list(self, version):
        lines = self.list_of(version).read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], str(self.mod / version / "Assemblies/0Named.dll"))
        names = [Path(line).name for line in lines[1:]]
        self.assertIn("Other.dll", names)
        self.assertIn("System.Runtime.dll", names)
        self.assertEqual([line for line in lines if not Path(line).is_file()], [])

    def test_each_version_gets_a_list_in_the_same_place_for_any_intermediate_folder(self):
        self.build("1.7")
        self.check_list("1.7")
        self.list_of("1.7").unlink()
        self.build("1.7", "-property:BaseIntermediateOutputPath=obj/agent/1.7/")
        self.check_list("1.7")
        self.assertFalse(self.list_of("1.6").exists())

    def test_a_build_that_compiles_nothing_writes_a_missing_list(self):
        self.build("1.7")
        self.list_of("1.7").unlink()
        self.build("1.7")
        self.check_list("1.7")

    def test_a_version_that_the_project_does_not_support_gets_no_list(self):
        self.build("1.5")
        self.assertFalse(self.list_of("1.5").exists())


if __name__ == "__main__":
    unittest.main()
