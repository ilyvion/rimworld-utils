#!/usr/bin/env python3
"""Tests which solution file build.sh builds, which versions of a mod it keeps installed, and which of the
user's other mods it installs with it, on throwaway mods with a fake dotnet command.

Usage: scripts/build-tests/test_install_state.py
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

# "Builds" a mod by copying its source into the version's assembly, and records the build. Fails for a
# mod with a file named broken. With EDIT_SCRIPT set, first puts lines at the top of that file, in
# place, as an editor would.
FAKE_DOTNET = """#!/usr/bin/env bash
version=$(printf '%s\\n' "$@" | sed -n 's/^RimWorldVersion=//p')
echo "$(basename "$PWD") $version" >>"$FAKE_BASE/builds"
echo "${!#}" >"$FAKE_BASE/solution"
[[ ! -e broken ]] || exit 1
if [[ -n "${EDIT_SCRIPT:-}" ]]; then
    text=$(cat "$EDIT_SCRIPT")
    { printf 'exit 99\\n%.0s' {1..2000}; echo "$text"; } >"$EDIT_SCRIPT"
fi
mkdir -p "$version/Assemblies"
cp Source/Code.cs "$version/Assemblies/$(basename "$PWD").dll"
touch "$version/Assemblies/$(basename "$PWD").Tests.dll"
"""


class InstallState(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.mods = self.base / "Mods"
        self.write("bin/dotnet", FAKE_DOTNET).chmod(0o755)
        self.make("Library")
        self.make("Mod", needs=["Test.Library"])

    def write(self, path, text):
        path = self.base / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def make(self, name, needs=(), versions=("1.6", "1.7")):
        """Creates one of the user's own mods."""
        supported = "".join(f"\n<li>{version}</li>" for version in versions)
        needed = "".join(f"<li><packageId>{mod}</packageId></li>" for mod in needs)
        self.write(
            f"{name}/About/About.xml",
            f"<ModMetaData><packageId>Test.{name}</packageId>"
            f"<supportedVersions>{supported}\n</supportedVersions>"
            f"<modDependencies>{needed}</modDependencies></ModMetaData>",
        )
        self.write(
            f"{name}/.vscode/build_config.sh",
            f"MOD_NAME={name}\nTARGET='{self.mods}/{name}'\n",
        )
        self.write(f"{name}/Source/Code.cs", "first")
        self.write(f"{name}/.gitignore", "1.*/\n.savedatafolder/\nscripts\n")
        (self.base / name / "scripts").symlink_to(SCRIPTS)
        subprocess.run(["git", "init", "-q", self.base / name], check=True)
        subprocess.run(["git", "-C", self.base / name, "add", "."], check=True)

    def run_script(self, script, *args, mod="Mod", code=0, **env):
        unset = ("OBJ_DIR", "REBUILD", "REFS_DIR", "INSTALL_LOCK_FD", "TEST_PLAN")
        result = subprocess.run(
            [f"scripts/{script}", *args],
            cwd=self.base / mod,
            env={
                **{key: value for key, value in os.environ.items() if key not in unset},
                "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "FAKE_BASE": str(self.base),
                **env,
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, code, result.stdout)
        return result.stdout

    def build(self, *args, **options):
        """Runs build.sh and returns the builds it did, as "<mod> <version>"."""
        (self.base / "builds").unlink(missing_ok=True)
        self.output = self.run_script("build.sh", *args, **options)
        builds = self.base / "builds"
        return builds.read_text().splitlines() if builds.exists() else []

    def installed(self, mod):
        """The source each installed version of a mod was built from."""
        return {
            file.parts[-3]: file.read_text()
            for file in sorted((self.mods / mod).glob(f"1.*/Assemblies/{mod}.dll"))
        }

    def list_mods(self, *names, version="1.7", mod="Mod"):
        items = "".join(f"<li>{name}</li>" for name in names)
        self.write(
            f"{mod}/.savedatafolder/{version}/Config/ModsConfig.xml",
            f"<ModsConfigData><activeMods>{items}</activeMods></ModsConfigData>",
        )

    def test_an_unknown_option_is_a_usage_error(self):
        self.assertEqual(self.build("--unknown", code=4), [])
        self.assertEqual(self.output, "Unknown option: --unknown\n")

    def test_the_slnx_is_built_if_there_is_one_and_else_the_sln(self):
        for files, built in (
            (["Library.sln"], "Library.sln"),
            (["Library.sln", "Library.slnx"], "Library.slnx"),
            (["Library.slnx"], "Library.slnx"),
        ):
            with self.subTest(files=files):
                for name in files:
                    self.write(f"Library/{name}", "")
                self.build("1.7", mod="Library")
                self.assertEqual((self.base / "solution").read_text(), f"{built}\n")
                for name in files:
                    (self.base / "Library" / name).unlink()

    def test_a_build_keeps_other_versions_that_match_the_source(self):
        self.build("1.6", mod="Library")
        self.build("1.7", mod="Library")
        self.assertEqual(self.installed("Library"), {"1.6": "first", "1.7": "first"})

    def test_a_build_deletes_other_versions_once_the_source_changed(self):
        self.build("1.6", mod="Library")
        self.write("Library/Source/Code.cs", "second")
        self.build("1.7", mod="Library")
        self.assertEqual(self.installed("Library"), {"1.7": "second"})

    def test_a_new_file_that_git_does_not_track_yet_is_a_change(self):
        self.build("1.6", mod="Library")
        self.write("Library/Common/New.xml", "")
        self.build("1.7", mod="Library")
        self.assertEqual(list(self.installed("Library")), ["1.7"])

    def test_notes_are_not_a_change_but_the_changelog_is(self):
        self.build("1.7")
        self.write("Library/NOTES.md", "")
        self.assertEqual(self.build("1.7"), ["Mod 1.7"])
        self.write("Library/CHANGELOG.md", "")
        self.assertEqual(self.build("1.7"), ["Mod 1.7", "Library 1.7"])

    def test_release_markers_are_not_a_change(self):
        # Copies of the shared files, with one more marker in the table.
        utils = self.base / "utils"
        shutil.copytree(SCRIPTS, utils / "scripts", ignore=shutil.ignore_patterns("*-tests"))
        source = SCRIPTS.joinpath("build.sh").read_text("utf-8")
        shared = re.search(r'tree_content "\$UTILS_DIR" ((?:[^\\\n]|\\\n)*?) 2>', source)[1]
        for name in shared.replace("\\\n", " ").split():
            if not (utils / name).exists():
                self.write(utils / name / "file", "")
        table = "declare -A BUMP_CHECK_MARKERS=(\n"
        for file in (utils / "scripts").glob("*lib.sh"):
            text = file.read_text("utf-8")
            file.write_text(text.replace(table, table + "    [.new_gate]=bump-check-new\n"), "utf-8")
        subprocess.run(["git", "init", "-q", utils], check=True)
        subprocess.run(["git", "-C", utils, "add", "."], check=True)
        (self.base / "Library/scripts").unlink()
        (self.base / "Library/scripts").symlink_to(utils / "scripts")

        self.build("1.7", mod="Library")
        self.assertEqual(self.build("--if-outdated", "1.7", mod="Library"), [])
        for marker in (".full_suite", ".rimbridge_run", ".rimbridge_run_partial", ".new_gate"):
            with self.subTest(marker=marker):
                self.write(f"Library/{marker}", "")
                self.assertEqual(self.build("--if-outdated", "1.7", mod="Library"), [])
        self.write("Library/.full_suite2", "")
        self.assertEqual(self.build("--if-outdated", "1.7", mod="Library"), ["Library 1.7"])

    def test_files_that_no_version_uses_any_more_are_deleted(self):
        self.build("1.6", mod="Library")
        self.write("Mods/Library/Common/Old.xml", "")
        self.build("1.7", mod="Library")
        self.assertFalse((self.mods / "Library/Common/Old.xml").exists())

    def test_without_git_only_the_built_version_stays(self):
        (self.base / "Library/.git").rename(self.base / "Library/.git-gone")
        self.build("1.6", mod="Library")
        self.build("1.7", mod="Library")
        self.assertEqual(list(self.installed("Library")), ["1.7"])

    def test_files_of_a_kept_version_stay(self):
        self.write("Library/Extra/Old.xml", "")
        config = self.base / "Library/.vscode/build_config.sh"
        config.write_text(
            config.read_text() + "EXTRA_RW_1_6_FILES=(Extra/Old.xml)\n", "utf-8"
        )
        self.build("1.6", mod="Library")
        self.build("1.7", mod="Library")
        self.assertTrue((self.mods / "Library/Extra/Old.xml").exists())

    def test_a_dependency_is_built_only_when_it_is_missing_or_outdated(self):
        self.assertEqual(self.build("1.7"), ["Mod 1.7", "Library 1.7"])
        self.assertEqual(self.build("1.7"), ["Mod 1.7"])
        self.assertEqual(self.build("1.6"), ["Mod 1.6", "Library 1.6"])
        self.assertEqual(self.build("1.7"), ["Mod 1.7"])
        self.write("Library/Source/Code.cs", "second")
        self.assertEqual(self.build("1.7"), ["Mod 1.7", "Library 1.7"])
        self.assertEqual(self.installed("Library"), {"1.7": "second"})

    def test_a_mod_keeps_its_test_assemblies_when_a_dependency_is_installed(self):
        self.build("1.7")
        self.assertTrue((self.mods / "Mod/1.7/Assemblies/Mod.Tests.dll").exists())
        self.assertFalse(
            (self.mods / "Library/1.7/Assemblies/Library.Tests.dll").exists()
        )

    def test_a_dependencys_own_dependencies_are_installed(self):
        self.make("App", needs=["Test.Mod"])
        self.build("1.7", mod="App")
        self.assertEqual(self.installed("Library"), {"1.7": "first"})
        self.write("Library/Source/Code.cs", "second")
        self.assertEqual(self.build("1.7", mod="App"), ["App 1.7", "Library 1.7"])

    def test_a_build_fails_when_a_dependency_does(self):
        self.write("Library/broken", "")
        self.build("1.7", code=1)
        self.assertIn("Mod needs", self.output)
        self.assertFalse((self.mods / "Mod").exists())

    def test_mods_in_the_mod_list_are_installed(self):
        self.make("Listed")
        self.make("NotListed")
        self.make("OtherVersion", versions=("1.6",))
        self.list_mods(
            "ludeon.rimworld", "test.listed", "test.otherversion", "test.mod"
        )
        self.assertEqual(self.build("1.7"), ["Mod 1.7", "Library 1.7", "Listed 1.7"])

    def test_a_listed_mod_that_does_not_build_is_only_a_warning(self):
        self.make("Listed")
        self.list_mods("test.listed")
        self.write("Listed/broken", "")
        self.build("1.7")
        self.assertRegex(self.output, r"(?m)^Warning: Could not install .*/Listed")
        self.assertEqual(self.installed("Mod"), {"1.7": "first"})

    def test_mods_in_the_launched_test_plan_are_installed(self):
        self.make("Planned")
        self.write(
            "Mod/TestPlans/Some.xml",
            "<TestPlans><li><name>Together</name><jobs><li><mods>"
            "<li>test.planned</li></mods></li></jobs></li></TestPlans>",
        )
        self.assertNotIn("Planned 1.7", self.build("1.7"))
        self.assertIn("Planned 1.7", self.build("1.7", TEST_PLAN="other\ntogether"))

    def test_mods_that_list_each_other_do_not_build_forever(self):
        self.list_mods("test.mod", mod="Library")
        self.assertEqual(self.build("1.7", mod="Library"), ["Library 1.7", "Mod 1.7"])

    def test_building_every_version_installs_dependencies_but_not_listed_mods(self):
        self.make("Listed")
        self.list_mods("test.listed")
        self.run_script("build_all.sh")
        self.assertEqual(self.installed("Mod"), {"1.6": "first", "1.7": "first"})
        self.assertEqual(self.installed("Library"), {"1.6": "first", "1.7": "first"})
        self.assertEqual(self.installed("Listed"), {})

    def test_only_the_dependencies_can_be_installed(self):
        self.assertEqual(self.build("--dependencies", "1.7"), ["Library 1.7"])
        self.assertEqual(self.build("--dependencies", "1.7"), [])

    def test_editing_the_script_does_not_affect_a_running_build(self):
        (self.base / "Library/scripts").unlink()
        copy = self.base / "Library/scripts"
        copy.mkdir()
        script = copy / "build.sh"
        script.write_text((SCRIPTS / "build.sh").read_text("utf-8"), "utf-8")
        script.chmod(0o755)
        for library in ("build_lock_lib.sh", "lib.sh"):
            (copy / library).symlink_to(SCRIPTS / library)
        self.write("Library/scripts/own_mods.py", "")
        self.build("1.7", mod="Library", EDIT_SCRIPT=str(script))
        self.assertTrue(script.read_text("utf-8").startswith("exit 99"))
        self.assertEqual(self.installed("Library"), {"1.7": "first"})

    def test_every_script_is_read_whole_before_it_runs(self):
        root = SCRIPTS.parent
        files = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.sh"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.split()
        for name in files:
            # Sourced files are read whole anyway.
            if (
                "-tests/" in name
                or name.endswith(".example.sh")
                or name.endswith(("_lib.sh", "/lib.sh"))
            ):
                continue
            with self.subTest(script=name):
                lines = (root / name).read_text("utf-8").splitlines()
                code = [line for line in lines if line and not line.startswith("#")]
                self.assertTrue(code[0].startswith("{"), "starts outside a { } group")
                self.assertEqual(code[-1], "}")
                self.assertRegex(code[-2], r"^exit\b")


if __name__ == "__main__":
    sys.exit(unittest.main())
