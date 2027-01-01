#!/usr/bin/env python3
"""Tests build_mod.yml: which checks its inputs turn on, that its scripts take inputs literally, and which
About/ files its artifact has.

The steps' scripts run with a stand-in for dotnet that records its arguments. Needs PyYAML.

Usage: scripts/build-workflow-tests/test_build_mod.py
"""

import os
import re
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
# BaseLoader keeps the "on" key a string.
WORKFLOW = yaml.load(
    (ROOT / ".github/workflows/build_mod.yml").read_text(encoding="utf-8"),
    Loader=yaml.BaseLoader,
)
INPUTS = WORKFLOW["on"]["workflow_call"]["inputs"]
STEPS = WORKFLOW["jobs"]["build"]["steps"]
JOB_ENV = WORKFLOW["jobs"]["build"].get("env", {})
VERSIONS = "1.6\n1.7"


def step(name):
    [found] = [step for step in STEPS if step.get("name") == name]
    return found


def run_step(name, dotnet_status=0, files=None, **inputs):
    """Runs a step's script, in a mod with only the given files if there are any; returns its exit code and
    the arguments of each dotnet call."""
    values = {f"inputs.{key}": spec.get("default", "") for key, spec in INPUTS.items()}
    values["inputs.mod_name"] = "Mod"
    values["steps.supported_versions.outputs.versions"] = VERSIONS
    values.update({f"inputs.{key}": value for key, value in inputs.items()})

    def expand(text):
        return re.sub(r"\$\{\{\s*(.*?)\s*\}\}", lambda match: values[match[1]], text)

    with tempfile.TemporaryDirectory() as folder:
        calls = Path(folder, "calls")
        calls.touch()
        dotnet = Path(folder, "dotnet")
        dotnet.write_text(
            "#!/usr/bin/env bash\n"
            f'(IFS=$\'\\t\'; echo "$*") >>"{calls}"\n'
            f"exit {dotnet_status}\n"
        )
        dotnet.chmod(0o755)
        mod = None
        if files:
            mod = Path(folder, "mod")
            mod.mkdir()
            for file in files:
                Path(mod, file).touch()
            Path(folder, "rimworld-utils").symlink_to(ROOT)
        env = {key: expand(value) for key, value in step(name).get("env", {}).items()}
        status = subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c"]
            + [expand(step(name)["run"])],
            cwd=mod,
            # The steps leave the temporary files they make to GitHub to delete.
            env={**os.environ, **env, "PATH": f"{folder}:{os.environ['PATH']}", "TMPDIR": folder},
            stdout=subprocess.DEVNULL,
        ).returncode
        return status, [line.split("\t") for line in calls.read_text().splitlines()]


class BuildMod(unittest.TestCase):
    def test_warnings_fail_every_versions_build_when_asked_to(self):
        status, calls = run_step("Build Mod", warnings_as_errors="true")
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertIn("-warnaserror", call)
            self.assertEqual(call[-1], "Mod.sln")

    def test_warnings_are_allowed_by_default(self):
        status, calls = run_step("Build Mod")
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertNotIn("-warnaserror", call)
            self.assertNotIn("", call)

    def test_every_versions_build_names_the_mod_being_built(self):
        status, calls = run_step("Build Mod")
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertIn(f"BuiltModPath={os.getcwd()}", call)

    def test_failed_build_fails_the_step(self):
        status, _ = run_step("Build Mod", dotnet_status=1)
        self.assertNotEqual(status, 0)


class SolutionFile(unittest.TestCase):
    def test_the_slnx_is_used_if_there_is_one_and_else_the_sln(self):
        for name in ("Find ilyvion.Laboratory Location", "Build Mod"):
            for files, used in (
                (["Mod.sln"], "Mod.sln"),
                (["Mod.sln", "Mod.slnx"], "Mod.slnx"),
                (["Mod.slnx"], "Mod.slnx"),
            ):
                with self.subTest(step=name, files=files):
                    status, calls = run_step(name, files=files)
                    self.assertEqual(status, 0)
                    self.assertEqual([call[-1] for call in calls], [used, used])


class InputsInScripts(unittest.TestCase):
    NAME = 'My $(echo "New") `Mod`'

    def test_builds_take_inputs_literally(self):
        status, calls = run_step(
            "Build Mod",
            mod_name=self.NAME,
            solution_configuration="$HOME",
            project_dependencies_base_path=r"..\$HOME",
            steam_workshop_folder_path='"$HOME"',
        )
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 2)
        for call, version in zip(calls, VERSIONS.split()):
            self.assertEqual(call[-1], f"{self.NAME}.sln")
            self.assertEqual(call[call.index("--configuration") + 1], "$HOME")
            self.assertIn(f"RimWorldVersion={version}", call)
            self.assertIn(r"ProjectDependenciesBasePath=..\$HOME", call)
            self.assertIn('RimWorldSteamWorkshopFolderPath="$HOME"', call)

    def test_the_search_for_the_laboratory_takes_inputs_literally(self):
        status, calls = run_step(
            "Find ilyvion.Laboratory Location",
            mod_name=self.NAME,
            solution_configuration="$HOME",
            project_dependencies_base_path=r"..\$HOME",
            steam_workshop_folder_path='"$HOME"',
        )
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 2)
        for call, version in zip(calls, VERSIONS.split()):
            self.assertEqual(call[-1], f"{self.NAME}.sln")
            self.assertIn("Configuration=$HOME", call)
            self.assertIn(f"RimWorldVersion={version}", call)
            self.assertIn(r"ProjectDependenciesBasePath=..\$HOME", call)
            self.assertIn('RimWorldSteamWorkshopFolderPath="$HOME"', call)

    def test_no_script_has_an_expression_in_it(self):
        for found in STEPS:
            with self.subTest(step=found.get("name")):
                self.assertNotIn("${{", found.get("run", ""))


class CheckFormatting(unittest.TestCase):
    def test_runs_only_when_asked_to(self):
        self.assertEqual(INPUTS["check_formatting"]["default"], "false")
        self.assertEqual(
            step("Check Formatting")["if"], "${{ inputs.check_formatting }}"
        )

    def test_unformatted_code_fails_the_step(self):
        status, [call] = run_step("Check Formatting", dotnet_status=1)
        self.assertNotEqual(status, 0)
        self.assertEqual(call[-2:], ["check", "."])

    def test_runs_before_the_laboratory_is_checked_out_into_the_mod(self):
        names = [step.get("name") for step in STEPS]
        check = names.index("Check Formatting")
        self.assertGreater(check, names.index("Setup Dotnet"))
        self.assertLess(check, names.index("Checkout ilyvion.Laboratory Repository"))


class CheckHeaders(unittest.TestCase):
    NAME = "Check Source File Headers"

    def run_in_mod(self, text, scripts=ROOT / "scripts", depth=None):
        """Runs the step in a mod whose only source file has the text; returns its output."""
        with tempfile.TemporaryDirectory() as folder:
            mod = Path(folder, "mod")
            mod.mkdir()
            Path(mod, "Foo.cs").write_text(text, encoding="utf-8")
            if scripts:
                Path(mod, "scripts").symlink_to(scripts)
            identity = ["-c", "user.name=Test", "-c", "user.email=alexschrod@gmail.com"]
            for args in [
                ["init", "-q"],
                ["add", "-A"],
                [*identity, "-c", "commit.gpgsign=false", "commit", "-qm", "test"],
            ]:
                subprocess.run(["git", *args], cwd=mod, check=True)
            if depth:
                clone = Path(folder, "clone")
                subprocess.run(
                    ["git", "clone", "-q", f"--depth={depth}", f"file://{mod}", clone],
                    check=True,
                )
                mod = clone
            result = subprocess.run(
                ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c"]
                + [step(self.NAME)["run"]],
                cwd=mod,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout + result.stderr

    def test_a_mod_that_does_not_use_the_headers_gets_no_warning(self):
        output = self.run_in_mod("class Foo { }\n")
        self.assertIn("not checking them", output)
        self.assertNotIn("::", output)

    def test_a_mod_without_the_script_gets_no_warning(self):
        output = self.run_in_mod("class Foo { }\n", scripts=None)
        self.assertIn("skipping", output)
        self.assertNotIn("::", output)

    def test_a_wrong_header_is_a_warning_and_not_a_failure(self):
        output = self.run_in_mod(
            "// Foo.cs\n// Copyright (c) 2001 Alexander Krivács Schrøder\n\nclass Foo { }\n"
        )
        self.assertIn("Foo.cs: copyright: 2001 ->", output)
        self.assertRegex(output, r"(?m)^::warning ")

    def test_right_headers_get_no_warning(self):
        output = self.run_in_mod(
            "// Foo.cs\n// Copyright (c) "
            f"{date.today().year} Alexander Krivács Schrøder\n\nclass Foo {{ }}\n"
        )
        self.assertIn("are right", output)
        self.assertNotIn("::", output)

    def test_the_mod_is_checked_out_with_the_history_the_years_come_from(self):
        self.assertIn("::warning ", self.run_in_mod("class Foo { }\n", depth=1))
        self.assertEqual(step("Checkout Repository")["with"]["fetch-depth"], "0")

    def test_runs_before_anything_is_added_to_the_mod(self):
        names = [step.get("name") for step in STEPS]
        check = names.index(self.NAME)
        self.assertEqual(
            check, names.index("Move to parent, where it's expected") + 1
        )
        self.assertLess(check, names.index("Post-Checkout Repository Hook"))


class Artifact(unittest.TestCase):
    def test_has_the_about_files_that_local_builds_install(self):
        build = (ROOT / "scripts/build.sh").read_text(encoding="utf-8")
        [local] = re.findall(r"^ABOUT_FILES=\((.*)\)$", build, re.MULTILINE)
        paths = step("Upload Mod Artifacts")["with"]["path"]
        paths = paths.replace("${{ env.ABOUT_FILES }}", JOB_ENV.get("ABOUT_FILES", ""))
        artifact = [path for path in paths.split() if path.startswith("About")]
        self.assertIn("About/About.xml", artifact)
        self.assertEqual(artifact, local.split())

    def test_names_the_about_files_it_leaves_out(self):
        with tempfile.TemporaryDirectory() as mod:
            for name in ["About.xml", "Logo.png", "Preview.svg", "Art/Icon.png"]:
                file = Path(mod, "About", name)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
            for extra_files, skipped in [
                ("", ["Art/Icon.png", "Logo.png", "Preview.svg"]),
                ("Integrations/\nAbout/Logo.png\nAbout/Art/", ["Preview.svg"]),
                ("About/*.png", ["Art/Icon.png", "Preview.svg"]),
                ("About/", []),
            ]:
                with self.subTest(extra_files=extra_files):
                    script = step("List Skipped About Files")
                    self.assertEqual(
                        script["env"], {"EXTRA_FILES": "${{ inputs.extra_files }}"}
                    )
                    output = subprocess.run(
                        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c"]
                        + [script["run"]],
                        cwd=mod,
                        env={**os.environ, **JOB_ENV, "EXTRA_FILES": extra_files},
                        capture_output=True,
                        text=True,
                        check=True,
                    ).stdout
                    self.assertEqual(
                        re.findall(r": About/(.*)", output),
                        skipped,
                    )


if __name__ == "__main__":
    unittest.main()
