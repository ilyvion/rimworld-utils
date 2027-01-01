#!/usr/bin/env python3
"""Tests the files new_mod.sh creates, and that it refuses unsuitable folders, without building a mod.

Usage: scripts/new-mod-tests/test_new_mod.py
"""

import json
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

UTILS = Path(__file__).resolve().parents[2]
NAME = "Some.NewHTTPMod"


class NewMod(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="new-mod.")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        (self.base / "rimworld-utils").symlink_to(UTILS)
        about = self.base / "ilyvion.Laboratory/About/About.xml"
        about.parent.mkdir(parents=True)
        about.write_text(
            '<ModMetaData>\n    <modVersion IgnoreIfNoMatchingField="True">2.13.4</modVersion>\n</ModMetaData>\n',
            "utf-8",
        )
        self.mod = self.base / "folder"
        self.mod.mkdir()
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.mod, check=True, capture_output=True, text=True
        ).stdout

    def run_script(self, *args, status=0, answer=None):
        """Runs new_mod.sh with --yes, or with an answer to its question."""
        options = ["--yes"] if answer is None else []
        result = subprocess.run(
            ["../rimworld-utils/scripts/new_mod.sh", *options, *args],
            cwd=self.mod,
            input=answer or "",
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def read(self, path):
        return (self.mod / path).read_text("utf-8")

    def files(self):
        return {
            path
            for path in self.mod.rglob("*")
            if ".git" not in path.relative_to(self.mod).parts and not path.is_dir()
        }

    def test_the_shared_files_are_links_that_work(self):
        self.run_script(NAME)
        links = {
            str(path.relative_to(self.mod)): path.resolve()
            for path in self.mod.rglob("*")
            if path.is_symlink()
        }
        self.assertEqual(
            links,
            {
                ".claude/skills": UTILS / ".claude/skills",
                ".editorconfig": UTILS / ".editorconfig",
                ".mcp.json": UTILS / ".mcp.json",
                ".vscode/launch.json": UTILS / "launch.json",
                ".vscode/tasks.json": UTILS / "tasks.json",
                "CLAUDE.md": UTILS / "CLAUDE.shared.md",
                f"{NAME}.code-workspace": UTILS / "mod.code-workspace",
                "scripts": UTILS / "scripts",
            },
        )
        for link in links:
            self.assertFalse((self.mod / link).readlink().is_absolute(), link)

    def test_all_xml_can_be_parsed_and_all_names_are_filled_in(self):
        self.run_script(NAME)
        for path in self.files():
            if path.is_symlink():
                continue
            with self.subTest(file=str(path.relative_to(self.mod))):
                text = path.read_text("utf-8")
                self.assertNotIn("RealisticOrbitalTrade", text)
                if path.suffix in (".xml", ".csproj", ".props", ".slnx", ".targets"):
                    ET.fromstring(text.encode("utf-8"))
        about = ET.fromstring(self.read("About/About.xml").encode("utf-8"))
        self.assertEqual(about.findtext("packageId"), f"ilyvion.{NAME}")
        self.assertEqual(about.findtext("name"), "Some New HTTP Mod")

    def test_a_name_with_spaces_is_the_display_name_as_typed(self):
        output = self.run_script("Chain of 2nd Command")
        about = ET.fromstring(self.read("About/About.xml").encode("utf-8"))
        self.assertEqual(about.findtext("packageId"), "ilyvion.ChainOf2ndCommand")
        self.assertEqual(about.findtext("name"), "Chain of 2nd Command")
        check = ET.fromstring(self.read("Common/Defs/VersionCheck.xml").encode("utf-8"))[0]
        self.assertEqual(check.findtext("modName"), "Chain of 2nd Command")
        self.assertTrue(self.read("README.md").startswith("# Chain of 2nd Command\n"))
        self.assertTrue((self.mod / "ChainOf2ndCommand.slnx").is_file())
        self.assertIn("https://github.com/ilyvion/chain-of-2nd-command", output)
        self.assertEqual([path for path in self.mod.rglob("* *") if not path.is_symlink()], [])

    def test_the_version_check_asks_for_the_laboratory_next_to_the_mod(self):
        # Without the def, the first build has a warning.
        self.run_script(NAME)
        check = ET.fromstring(self.read("Common/Defs/VersionCheck.xml").encode("utf-8"))[0]
        self.assertEqual(check.findtext("defName"), "SomeNewHTTPMod_VersionCheck")
        self.assertEqual(
            (check.findtext("majorVersion"), check.findtext("minorVersion")), ("2", "13")
        )

    def test_the_projects_that_the_solution_names_exist(self):
        self.run_script(NAME)
        projects = [project.get("Path") for project in ET.fromstring(self.read(f"{NAME}.slnx"))]
        self.assertEqual(len(set(projects)), 2)
        for project in projects:
            self.assertTrue((self.mod / project).is_file(), project)

    def built_projects(self, configuration):
        """The projects that MSBuild runs a target in for a configuration of the solution."""
        names = self.base / f"built-{configuration}"
        targets = self.base / "report.targets"
        targets.write_text(
            '<Project><Target Name="Report"><WriteLinesToFile '
            f'File="{names}" Lines="$(MSBuildProjectName)" /></Target></Project>',
            "utf-8",
        )
        result = subprocess.run(
            [
                "dotnet", "msbuild", f"{NAME}.slnx", "-target:Report", f"-p:Configuration={configuration}",
                f"-p:CustomAfterMicrosoftCommonTargets={targets}", "-p:RimWorldVersion=1.7",
            ],
            cwd=self.mod,
            capture_output=True,
            text=True,
        )  # fmt: skip
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return set(names.read_text("utf-8").split())

    def test_a_release_build_skips_the_tests(self):
        self.run_script(NAME)
        self.assertEqual(self.built_projects("Debug"), {NAME, f"{NAME}.Tests"})
        self.assertEqual(self.built_projects("Release"), {NAME})

    def test_paths_in_the_test_project_are_complete(self):
        self.run_script(NAME)
        project = ET.fromstring(self.read(f"Source/{NAME}.Tests/{NAME}.Tests.csproj"))
        mod, devtools = project.iter("ProjectReference")
        self.assertEqual(mod.get("Include"), f"..\\{NAME}\\{NAME}.csproj")
        self.assertEqual(
            devtools.get("Include"),
            r"$(ProjectDependenciesBasePath)\Third-Party\DevTools\DevTools\DevTools.csproj",
        )

    def devtools_properties(self, project):
        """The properties that a test project builds DevTools with, as MSBuild evaluates them."""
        result = subprocess.run(
            ["dotnet", "msbuild", "-getItem:ProjectReference", "-p:RimWorldVersion=1.7", project],
            cwd=self.mod,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        references = json.loads(result.stdout)["Items"]["ProjectReference"]
        [devtools] = [item for item in references if item["Filename"] == "DevTools"]
        return devtools["AdditionalProperties"]

    def test_all_test_projects_build_devtools_with_the_same_properties(self):
        # MSBuild builds DevTools once for each distinct text of its properties, in parallel and into the
        # same obj folder, which can fail with CS2012.
        self.run_script(NAME)
        first = f"Source/{NAME}.Tests/{NAME}.Tests.csproj"
        second = f"Source/{NAME}.Other.Tests/{NAME}.Other.Tests.csproj"
        (self.mod / second).parent.mkdir()
        (self.mod / second).write_text(self.read(first), "utf-8")
        expected = f"RimWorldVersion=1.7;OutDir={self.mod.resolve()}/1.7/Assemblies/"
        for project in (first, second):
            with self.subTest(project=project):
                self.assertEqual(self.devtools_properties(project), expected)

    def test_the_source_files_have_filename_and_copyright_headers(self):
        self.run_script(NAME)
        sources = [path for path in self.files() if path.suffix == ".cs"]
        self.assertEqual(
            {path.name for path in sources}, {"Constants.cs", "Settings.cs", "SomeNewHTTPModMod.cs"}
        )
        for path in sources:
            with self.subTest(file=path.name):
                lines = path.read_text("utf-8").splitlines()
                self.assertEqual(lines[0], f"// {path.name}")
                self.assertRegex(lines[1], r"^// Copyright \(c\) \d{4} Alexander Krivács Schrøder$")
                self.assertEqual(lines[2], "")
                self.assertNotEqual(lines[3], "")
        # Fails unless most files have the copyright line, which is when builds and releases look after it.
        check = subprocess.run(
            ["scripts/update_headers.py", "--check", "--if-used"],
            cwd=self.mod,
            capture_output=True,
            text=True,
        )
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertIn("The headers of all 3 .cs files are right.", check.stdout)

    def test_the_source_files_have_no_hot_swap_attribute(self):
        self.run_script(NAME)
        for path in self.files():
            if path.suffix == ".cs":
                with self.subTest(file=path.name):
                    self.assertNotIn("HotSwappable", path.read_text("utf-8"))

    def test_the_mod_is_complete_even_if_the_headers_cannot_be_added(self):
        # The years come from the history, so update_headers.py refuses a shallow clone.
        self.git("-c", "user.name=A", "-c", "user.email=a@b.c", "commit", "-q", "--allow-empty", "-m", "First")
        (self.mod / ".git/shallow").write_text(self.git("rev-parse", "HEAD"), "utf-8")
        output = self.run_script(NAME)
        self.assertIn("doesn't have its whole git history", output)
        self.assertIn("scripts/update_headers.py --apply --update-missing", output)
        self.assertIn(f"Created {NAME}", output)

    def test_the_workflows_pass_inputs_that_the_shared_ones_have(self):
        self.run_script(NAME)
        called = set()
        for path in (self.mod / ".github/workflows").iterdir():
            for job in yaml.safe_load(path.read_text("utf-8"))["jobs"].values():
                name = re.fullmatch(
                    r"ilyvion/rimworld-utils/\.github/workflows/(.+)@main", job["uses"]
                )[1]
                called.add(name)
                shared = yaml.safe_load((UTILS / ".github/workflows" / name).read_text("utf-8"))
                # YAML reads the key 'on' as true.
                inputs = shared[True]["workflow_call"]["inputs"]
                with self.subTest(workflow=path.name, calls=name):
                    self.assertLessEqual(set(job["with"]), set(inputs))
                    required = {key for key, value in inputs.items() if value.get("required")}
                    self.assertLessEqual(required, set(job["with"]))
        self.assertEqual(
            called, {"build_mod.yml", "release_mod.yml", "update_steam_description.yml", "withdraw_release.yml"}
        )

    def test_the_changelog_can_be_released(self):
        self.git("remote", "add", "origin", "git@github.com:someone/some-repo.git")
        output = self.run_script(NAME)
        self.assertIn(
            "[Unreleased]: https://github.com/someone/some-repo/compare/v0.1.0...HEAD",
            self.read("CHANGELOG.md"),
        )
        self.assertNotIn("guess", output)
        subprocess.run(["scripts/changelog_add.sh", "Added", "A thing"], cwd=self.mod, check=True, capture_output=True)
        lint = subprocess.run(["scripts/changelog_lint.py"], cwd=self.mod, capture_output=True, text=True)
        self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)

    def test_without_a_remote_the_url_is_a_guess(self):
        output = self.run_script(NAME)
        self.assertIn("https://github.com/ilyvion/some-new-http-mod", output)
        self.assertIn("guess", output)

    def test_each_version_gets_a_save_folder_that_git_keeps(self):
        self.run_script(NAME)
        visible = self.git("status", "--porcelain", "-uall", ".savedatafolder").split()[1::2]
        self.assertEqual(
            set(visible),
            {".savedatafolder/.gitignore"}
            | {
                f".savedatafolder/{version}/Config/{file}.xml"
                for version in ("1.6", "1.7")
                for file in ("ModsConfig", "Prefs")
            },
        )
        for version in ("1.6", "1.7"):
            config = ET.fromstring(
                self.read(f".savedatafolder/{version}/Config/ModsConfig.xml").encode("utf-8")
            )
            self.assertTrue(config.findtext("version").startswith(version))
            self.assertIn("ilyvion.some.newhttpmod", [mod.text for mod in config.find("activeMods")])

    def test_transpiler_explorer_is_only_active_on_the_version_it_supports(self):
        # Its 1.6 assembly logs an error on every start of 1.7.
        self.run_script(NAME)
        entry = "<li>ilyvion.transpilerexplorer</li>"
        for version, active in (("1.6", True), ("1.7", False)):
            with self.subTest(version=version):
                text = self.read(f".savedatafolder/{version}/Config/ModsConfig.xml")
                mods = [mod.text for mod in ET.fromstring(text.encode("utf-8")).find("activeMods")]
                self.assertEqual("ilyvion.transpilerexplorer" in mods, active)
                self.assertIn(entry, text)
                self.assertEqual(f"<!-- {entry} -->" in text, not active)

    def test_existing_files_stop_it_before_it_writes_anything(self):
        for existing in ("README.md", ".mcp.json", "LICENSE.MIT"):
            with self.subTest(existing=existing):
                path = self.mod / existing
                # A broken link counts too.
                path.symlink_to("nowhere")
                self.assertIn(existing, self.run_script(NAME, status=1))
                self.assertEqual(self.files(), {path})
                path.unlink()

    def test_an_unsuitable_folder_stops_it_before_it_writes_anything(self):
        laboratory = self.base / "ilyvion.Laboratory"
        laboratory.rename(self.base / "elsewhere")
        self.assertIn("ilyvion.Laboratory", self.run_script(NAME, status=1))
        (self.base / "elsewhere").rename(laboratory)
        (self.mod / ".git").rename(self.base / "git")
        self.assertIn("git init", self.run_script(NAME, status=1))
        self.assertEqual(self.files(), set())

    def test_it_writes_nothing_until_the_folder_is_confirmed(self):
        for answer in ("", "n\n"):
            with self.subTest(answer=answer):
                output = self.run_script(NAME, status=1, answer=answer)
                self.assertIn(str(self.mod), output)
                self.assertIn("--yes", output)
                self.assertEqual(self.files(), set())
        self.run_script(NAME, answer="y\n")
        self.assertTrue((self.mod / "About/About.xml").is_file())

    def test_usage_errors(self):
        for args in (
            (),
            ("lowerCase",),
            ("Trailing.",),
            ("One", "Two"),
            ("Trailing ",),
            ("Two  Spaces",),
            ("2 Digits First",),
            ("Dot.And Space",),
            ("Slash /tmp",),
        ):
            with self.subTest(args=args):
                self.assertIn("Usage", self.run_script(*args, status=4))
        self.assertEqual(self.files(), set())


if __name__ == "__main__":
    sys.exit(unittest.main())
