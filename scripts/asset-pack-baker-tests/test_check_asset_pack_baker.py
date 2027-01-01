#!/usr/bin/env python3
"""Tests for check_asset_pack_baker.sh, with a fake dotnet command and game. Run this file directly."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check_asset_pack_baker.sh"

FAKE_DOTNET = """#!/usr/bin/env bash
printf '%s\\n' "$*" >>"$CALLS"
[[ "$1" == build ]] && exit "${BUILD_STATUS:-0}"
exit "${CHECK_STATUS:-0}"
"""


class CheckAssetPackBakerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.repo = self.base / "rimworld-utils"
        self.game = self.base / "common/RimWorld"
        self.write("rimworld-utils/AssetPackBaker/Waylith/NOTICE.md", "the same bytes in 1.7.1 rev2.")
        self.write("common/RimWorld/Waylith.dll", "")
        self.write("common/RimWorld/Version.txt", "1.7.1 rev2\r\n")
        self.write("bin/dotnet", FAKE_DOTNET)
        (self.base / "bin/dotnet").chmod(0o755)
        (self.repo / "scripts").mkdir()
        for script in (SCRIPT, SCRIPT.with_name("build_lock_lib.sh")):
            shutil.copy(script, self.repo / "scripts")

    def write(self, name, text):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")

    def run_check(self, *args, script="rimworld-utils/scripts/check_asset_pack_baker.sh", **env):
        calls = self.base / "calls"
        calls.write_text("")
        result = subprocess.run(
            [self.base / script, *args],
            cwd=self.base,
            env={
                **os.environ,
                "PATH": f"{self.base}/bin:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "CALLS": str(calls),
                "STEAM_COMMON": str(self.base / "common"),
                **env,
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
        )
        self.calls = calls.read_text().splitlines()
        return result

    def test_the_game_and_the_mods_are_passed_on(self):
        result = self.run_check("mod a", "../b")
        self.assertEqual((0, ""), (result.returncode, result.stderr))
        self.assertEqual("Comparing AssetPackBaker with RimWorld 1.7.1 rev2\n", result.stdout)
        self.assertEqual(2, len(self.calls))
        self.assertTrue(self.calls[1].endswith(f"AssetPackBaker.GameCheck.dll {self.game} mod a ../b"))

    def test_a_newer_game_with_the_same_packs_asks_for_an_update_of_the_notice(self):
        self.write("common/RimWorld/Version.txt", "1.7.2 rev3\r\n")
        result = self.run_check()
        self.assertEqual(0, result.returncode)
        self.assertIn("NOTICE.md names an older build: change it to 1.7.2 rev3.\n", result.stdout)

    def test_a_build_that_starts_like_the_one_in_the_notice_asks_for_an_update_of_the_notice(self):
        self.write("rimworld-utils/AssetPackBaker/Waylith/NOTICE.md", "the same bytes in 1.7.1 rev25.")
        self.assertIn("change it to 1.7.1 rev2.\n", self.run_check().stdout)

    def test_a_line_break_or_byte_order_mark_does_not_make_it_another_build(self):
        self.write("rimworld-utils/AssetPackBaker/Waylith/NOTICE.md", "the same bytes in 1.7.1\nrev2.")
        self.write("common/RimWorld/Version.txt", "\ufeff1.7.1 rev2\r\n")
        self.assertNotIn("names an older build", self.run_check().stdout)

    def test_different_packs_fail_and_point_to_the_notice(self):
        self.write("common/RimWorld/Version.txt", "1.7.2 rev3\r\n")
        result = self.run_check(CHECK_STATUS="1")
        self.assertEqual(1, result.returncode)
        self.assertIn("NOTICE.md says how to bring", result.stderr)
        self.assertNotIn("names an older build", result.stdout)

    def test_a_check_that_could_not_run_is_not_a_difference(self):
        for status in ("2", "134"):
            with self.subTest(status):
                self.assertEqual(2, self.run_check(CHECK_STATUS=status).returncode)

    def test_a_failed_build_is_not_a_difference(self):
        result = self.run_check(BUILD_STATUS="1")
        self.assertEqual(2, result.returncode)
        self.assertIn("doesn't build", result.stderr)
        self.assertEqual(1, len(self.calls))

    def test_it_needs_the_game(self):
        (self.game / "Waylith.dll").unlink()
        result = self.run_check()
        self.assertEqual(2, result.returncode)
        self.assertIn(f"RimWorld 1.7 isn't installed in {self.game}", result.stderr)
        self.assertEqual([], self.calls)

    def test_a_mods_scripts_symlink_checks_rimworld_utils(self):
        (self.base / "mod").mkdir()
        (self.base / "mod/scripts").symlink_to(self.repo / "scripts")
        self.assertEqual(0, self.run_check(script="mod/scripts/check_asset_pack_baker.sh").returncode)
        self.assertIn(f"build {self.repo}/AssetPackBaker.GameCheck/", self.calls[0])

    def test_an_unknown_option_is_rejected(self):
        self.assertEqual(4, self.run_check("--unknown").returncode)
        self.assertEqual([], self.calls)

    def test_help_prints_the_whole_description(self):
        result = self.run_check("--help")
        self.assertEqual(0, result.returncode)
        self.assertTrue(result.stdout.startswith("Checks that AssetPackBaker"))
        self.assertIn("Exit codes:", result.stdout)
        self.assertNotIn("set -uo", result.stdout)


if __name__ == "__main__":
    unittest.main()
