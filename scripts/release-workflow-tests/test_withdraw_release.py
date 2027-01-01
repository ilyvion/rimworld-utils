#!/usr/bin/env python3
"""Tests the steps of withdraw_release.yml that change something, and release_mod.yml's "Find Last Release" step,
which skips withdrawn releases. It runs the steps' own scripts with stand-ins for pipx and gh.

Usage: scripts/release-workflow-tests/test_withdraw_release.py
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
CHANGING_STEPS = ("Make GitHub Release a Draft", "Post Withdrawal to Discord")


def steps(workflow):
    [job] = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))["jobs"].values()
    return {step["name"]: step for step in job["steps"]}


class StepTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.temp = Path(folder.name, "temp")
        self.bin = Path(folder.name, "bin")
        self.mod = Path(folder.name, "mod")
        for path in (self.temp, self.bin, self.mod / "About"):
            path.mkdir(parents=True)
        self.git("init", "-q")

    def git(self, *args):
        identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run(["git", *identity, *args], cwd=self.mod, env=env, check=True)

    def release(self, tag, **files):
        """Commits the files, whose names have _ in place of the dot, and tags the commit."""
        for name, text in files.items():
            folder = self.mod / "About" if name.startswith("About") else self.mod
            (folder / name.replace("_", ".")).write_text(text, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-q", "--allow-empty", "-m", tag)
        self.git("tag", "-m", tag, tag)

    def command(self, name, script):
        (self.bin / name).write_text(f"#!/usr/bin/env bash\n{script}\n", encoding="utf-8")
        (self.bin / name).chmod(0o755)

    def run_step(self, step, **variables):
        """Runs the step as GitHub Actions does for `shell: bash`."""
        env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "RUNNER_TEMP": str(self.temp),
            "GITHUB_OUTPUT": str(self.temp / "output"),
            "GITHUB_REPOSITORY": "test/mod",
            **variables,
        }
        return subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]],
            cwd=self.mod,
            env=env,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )


class Revert(StepTestCase):
    def setUp(self):
        super().setUp()
        self.release("v1.0.0", About_xml="old about", SteamDescription_txt="old description")
        self.release("v1.1.0", About_xml="new about", SteamDescription_txt="new description")
        (self.mod / "About/PublishedFileId.txt").write_text("123\r\n", encoding="utf-8")
        self.command("pipx", 'printf "%s\\n" "$@"')

    def revert(self, check_only="false", description_changed="true", preview_changed="false"):
        """Returns the arguments that the step passes to steam_workshop_update.py, and the rest of its output."""
        result = self.run_step(
            steps("withdraw_release.yml")["Revert Steam Workshop Item"],
            STEAM_SCRIPT_SESSION="session.json",
            VERSION="v1.1.0",
            PREVIOUS="v1.0.0",
            REASON='It "breaks" $HOME saves',
            START="10",
            END="20",
            CHECK_ONLY=check_only,
            DESCRIPTION_CHANGED=description_changed,
            PREVIEW_CHANGED=preview_changed,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        before, arguments = result.stdout.split("run\nrimworld-utils/scripts/steam_workshop_update.py\n")
        return arguments.splitlines(), before

    def test_reverts_with_the_files_of_the_previous_release(self):
        arguments, before = self.revert()
        about, description = self.temp / "About.xml", self.temp / "SteamDescription.txt"
        self.assertEqual(
            arguments,
            [
                "123",
                *("--session-file", "session.json"),
                *("--revert-to-upload-between", "10", "20"),
                "--change-note",
                'v1.1.0 was withdrawn, and this is v1.0.0 again. Reason: It "breaks" $HOME saves',
                *("--versions-from", str(about)),
                *("--description-from", str(description)),
            ],
        )
        self.assertEqual(about.read_text(encoding="utf-8"), "old about")
        self.assertEqual(description.read_text(encoding="utf-8"), "old description")
        self.assertEqual(before, "")

    def test_an_unchanged_description_is_left_alone(self):
        self.assertNotIn("--description-from", self.revert(description_changed="false")[0])

    def test_a_changed_preview_image_is_reported(self):
        self.assertIn("::warning title=Steam Preview Image::", self.revert(preview_changed="true")[1])

    def test_check_only_changes_nothing(self):
        self.assertNotIn("--check-login", self.revert()[0])
        self.assertIn("--check-login", self.revert(check_only="true")[0])
        workflow = steps("withdraw_release.yml")
        for name in CHANGING_STEPS:
            with self.subTest(name):
                self.assertIn("!inputs.check_only &&", workflow[name]["if"])


class Draft(StepTestCase):
    def test_the_release_becomes_a_draft_after_the_revert(self):
        self.command("gh", 'echo "$@"')
        workflow = steps("withdraw_release.yml")
        result = self.run_step(workflow["Make GitHub Release a Draft"], VERSION="v1.1.0")
        self.assertEqual(result.stdout, "release edit v1.1.0 --repo test/mod --draft\n")
        names = list(workflow)
        self.assertLess(names.index("Revert Steam Workshop Item"), names.index("Make GitHub Release a Draft"))


class FindLastRelease(StepTestCase):
    def setUp(self):
        super().setUp()
        for tag in ("v1.0.0", "v1.1.0", "v1.2.0-beta.1", "v1.2.0"):
            self.release(tag)

    def last_release(self, tag, gh):
        self.command("gh", gh)
        (self.temp / "output").write_text("", encoding="utf-8")
        result = self.run_step(steps("release_mod.yml")["Find Last Release"], CURRENT_TAG=tag)
        return result, (self.temp / "output").read_text(encoding="utf-8")

    def test_the_last_release(self):
        self.assertEqual(self.last_release("v1.2.0", "echo false")[1], "tag=v1.1.0\n")

    def test_a_withdrawn_release_is_skipped(self):
        gh = '[ "$3" = v1.1.0 ] && echo true || echo false'
        self.assertEqual(self.last_release("v1.2.0", gh)[1], "tag=v1.0.0\n")
        self.assertEqual(self.last_release("v1.2.0", "echo true")[1], "tag=\n")

    def test_a_tag_without_a_release_counts(self):
        gh = "echo 'release not found' >&2; exit 1"
        self.assertEqual(self.last_release("v1.2.0", gh)[1], "tag=v1.1.0\n")

    def test_the_first_release(self):
        self.assertEqual(self.last_release("v1.0.0", "exit 1")[1], "tag=\n")

    def test_a_failure_of_gh_stops_the_release(self):
        result, output = self.last_release("v1.2.0", "echo 'HTTP 502' >&2; exit 1")
        self.assertEqual((result.returncode, output), (1, ""))
        self.assertIn("HTTP 502", result.stdout)

    def test_the_checks_use_it(self):
        workflow = steps("release_mod.yml")
        for name in ("Steam Description", "Steam Preview Image"):
            step = workflow[f"Check {name} for Changes Since Last Release"]
            self.assertEqual(step["env"]["previous_tag"], "${{ steps.last_release.outputs.tag }}")
            self.assertNotIn("previous_tag=", step["run"])


if __name__ == "__main__":
    unittest.main()
