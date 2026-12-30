#!/usr/bin/env python3
"""Tests scripts/plan_withdrawal.py in a repository of its own, with a stand-in for gh.

Usage: scripts/release-workflow-tests/test_plan_withdrawal.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
TIMES = {"v0.9.0": 1000, "v0.10.0": 2000, "v1.0.0": 3000}


class PlanWithdrawal(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.mod = Path(folder.name, "mod")
        (self.mod / "About").mkdir(parents=True)
        self.git("init", "-q")
        for tag, time in TIMES.items():
            self.write("file", tag)
            if tag == "v1.0.0":
                self.write("SteamDescription.txt", tag)
            self.git("add", ".")
            self.git("commit", "-qm", tag, time=time)
            self.git("tag", "-m", tag, tag, time=time + 500)
        self.gh = Path(folder.name, "gh")

    def write(self, path, text):
        (self.mod / path).write_text(text, encoding="utf-8")

    def git(self, *args, time=0):
        date = f"{1_700_000_000 + time} +0000"
        env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_DATE": date,
            "GIT_COMMITTER_DATE": date,
        }
        for role in ("AUTHOR", "COMMITTER"):
            env |= {f"GIT_{role}_NAME": "Test", f"GIT_{role}_EMAIL": "test@example.com"}
        subprocess.run(["git", *args], cwd=self.mod, env=env, check=True)

    def plan(self, *args, drafts=(), prereleases=(), releases=TIMES, gh_fails=False):
        """Runs the script; returns its exit code, its output as a dictionary, and stderr."""
        listed = [{"tagName": t, "isDraft": t in drafts, "isPrerelease": False} for t in releases]
        listed += [{"tagName": t, "isDraft": False, "isPrerelease": True} for t in prereleases]
        answer = "echo 'HTTP 502' >&2; exit 1" if gh_fails else f"cat <<'EOF'\n{json.dumps(listed)}\nEOF"
        self.gh.write_text(f'#!/usr/bin/env bash\n[[ "$*" == *"--repo test/mod "* ]] || exit 9\n{answer}\n')
        self.gh.chmod(0o755)
        env = {
            **os.environ,
            "PATH": f"{self.gh.parent}:{os.environ['PATH']}",
            "GITHUB_REPOSITORY": "test/mod",
        }
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/plan_withdrawal.py"), *args],
            cwd=self.mod,
            env=env,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        return result.returncode, dict(line.split("=", 1) for line in result.stdout.splitlines()), result.stderr

    def refused(self, *args, message, **kwargs):
        code, output, err = self.plan(*args, **kwargs)
        self.assertEqual((code, output), (1, {}), err)
        self.assertIn(message, err)

    def test_goes_back_to_the_release_before(self):
        code, output, err = self.plan("v1.0.0")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            output,
            {
                "previous": "v0.10.0",
                "already_draft": "false",
                "start": "1700002000",
                "end": "1700003000",
                "description_changed": "true",
                "preview_changed": "false",
            },
        )

    def test_versions_are_compared_as_numbers(self):
        _, output, _ = self.plan("v0.10.0", drafts=["v1.0.0"])
        self.assertEqual(output["previous"], "v0.9.0")
        self.assertEqual(output["description_changed"], "false")

    def test_goes_back_past_withdrawn_releases_and_prereleases(self):
        _, output, _ = self.plan("v1.0.0", drafts=["v0.10.0"], prereleases=["v0.11.0-beta.1"])
        self.assertEqual(output["previous"], "v0.9.0")
        self.assertEqual(output["start"], "1700001000")

    def test_a_withdrawn_release_can_be_planned_again(self):
        code, output, _ = self.plan("v1.0.0", drafts=["v1.0.0"])
        self.assertEqual(code, 0)
        self.assertEqual((output["previous"], output["already_draft"]), ("v0.10.0", "true"))

    def test_only_the_newest_release_can_be_withdrawn(self):
        self.refused("v0.10.0", message="v1.0.0 is newer")
        self.refused("v0.10.0", drafts=["v0.10.0"], message="v1.0.0 is newer")

    def test_releases_that_cannot_be_withdrawn(self):
        self.refused("v0.9.0", releases=["v0.9.0"], message="no release before")
        self.refused("v2.0.0", message="no release v2.0.0")
        self.refused("v1.1.0-beta.1", prereleases=["v1.1.0-beta.1"], message="regular release")
        self.refused("main", message="regular release")

    def test_a_failure_of_gh_is_reported(self):
        self.refused("v1.0.0", gh_fails=True, message="HTTP 502")

    def test_usage_errors(self):
        self.assertEqual(self.plan()[0], 4)
        self.assertEqual(self.plan("--unknown")[0], 4)


if __name__ == "__main__":
    unittest.main()
