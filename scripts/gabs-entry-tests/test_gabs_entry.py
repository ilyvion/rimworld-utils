#!/usr/bin/env python3
"""Tests for gabs_entry.py and the shared settings in gabs-entry.json. Run this file directly.

They use made-up mods and a made-up home folder, so GABS's real config isn't touched.
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
SHARED = json.loads((SCRIPTS.parent / "gabs-entry.json").read_text("utf-8"))
TEST_INPUTS = {"runTests", "testFilter", "testPlan"}


class GabsEntryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.config = self.base / ".gabs/config.json"

    def mod(self, name, settings=None):
        mod = self.base / "mods" / name
        (mod / "About").mkdir(parents=True)
        (mod / "About/About.xml").touch()
        (mod / "scripts").symlink_to(SCRIPTS)
        if settings is not None:
            self.settings(mod, settings)
        return mod

    def settings(self, mod, settings):
        (mod / ".vscode").mkdir(exist_ok=True)
        text = settings if isinstance(settings, str) else json.dumps(settings)
        (mod / ".vscode/gabs.json").write_text(text, "utf-8")

    def entry(self, mod, game_id=None, **fields):
        game_id = game_id or mod.name
        return {
            "id": game_id,
            "name": game_id,
            "target": f"{mod}/scripts/gabs-launch.sh",
            "workingDir": str(mod),
            **SHARED,
            **fields,
        }

    def write_config(self, *entries, **fields):
        self.config.parent.mkdir(exist_ok=True)
        games = {entry["id"]: entry for entry in entries}
        self.config.write_text(json.dumps({"version": "1.0", "games": games, **fields}), "utf-8")

    def games(self):
        return json.loads(self.config.read_text("utf-8"))["games"]

    def backups(self):
        return list(self.config.parent.glob("config.json.bak-*"))

    def run_script(self, folder, *args, code=0):
        result = subprocess.run(
            [folder / "scripts/gabs_entry.py", *args],
            cwd=self.base,
            env={**os.environ, "HOME": str(self.base)},
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stderr if code == 2 else result.stdout

    def test_adds_an_entry_to_a_config_that_does_not_exist_yet(self):
        mod = self.mod("New")
        output = self.run_script(mod, "--apply")
        self.assertEqual(self.games(), {"New": self.entry(mod)})
        self.assertEqual(json.loads(self.config.read_text("utf-8"))["version"], "1.0")
        self.assertIn("games_tool_detail", output)
        self.assertEqual(self.run_script(mod), "Nothing to change.\n")

    def test_changes_are_shown_and_not_written_without_apply(self):
        mod = self.mod("Old")
        old = self.entry(mod)
        old["launchInputs"] = {**old["launchInputs"], "hiddenWindow": {"description": "Outdated"}}
        self.write_config(old)
        before = self.config.read_bytes()
        output = self.run_script(mod, code=1)
        self.assertRegex(output, r'(?m)^-.*"Outdated"')
        self.assertRegex(output, r"(?m)^\+.*playing sound")
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(self.backups(), [])

    def test_apply_keeps_a_backup_the_file_mode_and_everything_it_does_not_manage(self):
        mod = self.mod("Old")
        other = {"id": "Other", "name": "Other game", "launchMode": "SteamAppId", "target": "1"}
        old = self.entry(mod, name="My name", description="Mine", launchInputs={})
        self.write_config(other, old, portRanges={"customRanges": []})
        self.config.chmod(0o600)
        before = self.config.read_bytes()
        output = self.run_script(mod, "--apply")
        self.assertEqual(self.games(), {"Other": other, "Old": self.entry(mod, name="My name", description="Mine")})
        self.assertEqual(json.loads(self.config.read_text("utf-8"))["portRanges"], {"customRanges": []})
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        (backup,) = self.backups()
        self.assertEqual(backup.read_bytes(), before)
        self.assertIn(str(backup), output)
        self.assertNotIn("games_tool_detail", output)
        self.assertEqual({path.name for path in self.config.parent.iterdir()}, {"config.json", backup.name})

    def test_a_backup_never_replaces_an_earlier_one(self):
        self.write_config()
        contents = [self.config.read_bytes()]
        # Several of these are within the same second.
        for name in "ABCD":
            self.run_script(self.mod(name), "--apply")
            contents.append(self.config.read_bytes())
        self.assertCountEqual([path.read_bytes() for path in self.backups()], contents[:-1])

    def test_a_linked_config_stays_a_link(self):
        mod = self.mod("New")
        self.write_config()
        real = self.base / "real.json"
        self.config.rename(real)
        self.config.symlink_to(real)
        self.run_script(mod, "--apply")
        self.assertTrue(self.config.is_symlink())
        self.assertEqual(self.games(), {"New": self.entry(mod)})

    def test_a_mod_differs_through_its_own_file(self):
        own_input = {"description": "Own", "type": "boolean", "args": ["--own"]}
        mod = self.mod(
            "folder",
            {
                "id": "NameRedux",
                "description": "Text",
                "launchInputs": {**dict.fromkeys(TEST_INPUTS), "own": own_input, "hiddenWindow": {"description": "D"}},
            },
        )
        self.run_script(mod, "--apply")
        entry = self.games()["NameRedux"]
        self.assertEqual((entry["id"], entry["name"], entry["description"]), ("NameRedux", "NameRedux", "Text"))
        self.assertEqual(set(entry["launchInputs"]), set(SHARED["launchInputs"]) - TEST_INPUTS | {"own"})
        self.assertEqual(entry["launchInputs"]["own"], own_input)
        self.assertEqual(
            entry["launchInputs"]["hiddenWindow"], {**SHARED["launchInputs"]["hiddenWindow"], "description": "D"}
        )

    def test_null_removes_a_field_that_only_the_entry_has(self):
        mod = self.mod("Mod", {"description": None})
        self.write_config(self.entry(mod, description="Old"))
        self.run_script(mod, "--apply")
        self.assertEqual(self.games(), {"Mod": self.entry(mod)})

    def test_an_input_that_neither_file_has_is_removed(self):
        mod = self.mod("Mod")
        self.write_config(self.entry(mod, launchInputs={**SHARED["launchInputs"], "gone": {"type": "boolean"}}))
        self.run_script(mod, "--apply")
        self.assertEqual(self.games(), {"Mod": self.entry(mod)})

    def test_an_entry_keeps_its_id_unless_the_mod_names_another(self):
        mod = self.mod("folder")
        other = self.mod("Other")
        self.write_config(self.entry(mod, "First"), self.entry(other))
        self.assertEqual(self.run_script(mod), "Nothing to change.\n")
        self.settings(mod, {"id": "Second"})
        output = self.run_script(mod, "--apply")
        self.assertIn("== First -> Second", output)
        self.assertEqual(list(self.games()), ["Second", "Other"])
        self.assertEqual(self.games()["Second"], self.entry(mod, "Second"))

    def test_all_updates_the_mods_it_finds_through_the_entries(self):
        plain = self.mod("Plain")
        different = self.mod("Different", {"launchInputs": dict.fromkeys(TEST_INPUTS)})
        self.mod("WithoutEntry")
        foreign = self.mod("Foreign")
        (foreign / "scripts").unlink()
        (foreign / "scripts").mkdir()
        (foreign / "scripts/gabs-launch.sh").touch()
        left_alone = [
            {"id": "Steam", "name": "Steam", "launchMode": "SteamAppId", "target": "1"},
            self.entry(foreign, launchInputs={}),
            self.entry(self.base / "mods/Gone", launchInputs={}),
            self.entry(plain, "OwnLauncher", target="/own.sh", launchInputs={}),
        ]
        self.write_config(*left_alone, self.entry(plain, launchInputs={}), self.entry(different))
        output = self.run_script(plain, "--all", "--apply")
        games = self.games()
        self.assertEqual(len(games), 6)
        for entry in left_alone:
            self.assertEqual(games[entry["id"]], entry)
        self.assertIn("Steam, Foreign, Gone, OwnLauncher\n", output)
        self.assertEqual(games["Plain"], self.entry(plain))
        self.assertEqual(set(games["Different"]["launchInputs"]), set(SHARED["launchInputs"]) - TEST_INPUTS)

    def test_all_can_be_called_in_rimworld_utils_but_a_single_update_cannot(self):
        mod = self.mod("Mod")
        self.write_config(self.entry(mod))
        self.assertEqual(self.run_script(SCRIPTS.parent, "--all"), "Nothing to change.\n")
        self.assertIn("isn't a mod", self.run_script(SCRIPTS.parent, "--apply", code=2))

    def test_the_order_of_fields_is_not_a_change(self):
        mod = self.mod("Mod")
        entry = self.entry(mod)
        self.write_config({key: entry[key] for key in reversed(entry)})
        self.assertEqual(self.run_script(mod), "Nothing to change.\n")

    def test_problems_write_nothing(self):
        mod = self.mod("Mod")
        taken = self.entry(self.mod("Other"), "mod")
        cases = {
            "is taken by the entry mod": ([taken], None),
            "several entries": ([self.entry(mod, "One"), self.entry(mod, "Two")], None),
            "can't read": ([], "{"),
            "isn't a JSON object": ([], []),
            "can't set target": ([], {"target": "/elsewhere"}),
            "isn't a name": ([], {"id": None}),
        }
        for message, (entries, settings) in cases.items():
            with self.subTest(message):
                self.write_config(*entries)
                before = self.config.read_bytes()
                self.settings(mod, {} if settings is None else settings)
                self.assertIn(message, self.run_script(mod, "--apply", code=2))
                self.assertEqual(self.config.read_bytes(), before)
                self.assertEqual(self.backups(), [])
        self.config.write_text("{", "utf-8")
        self.assertIn("can't read", self.run_script(mod, "--apply", code=2))

    def test_help_and_unknown_arguments(self):
        self.assertIn("scripts/gabs_entry.py --all", self.run_script(SCRIPTS.parent, "--help"))
        self.run_script(SCRIPTS.parent, "--unknown", code=2)

    def test_the_shared_settings_match_the_launcher(self):
        launcher = (SCRIPTS / "gabs-launch.sh").read_text("utf-8")
        default = re.search(r"RIMWORLD_VERSION=\"\$\{RIMWORLD_VERSION:-([0-9.]+)\}\"", launcher)[1]
        inputs = SHARED["launchInputs"]
        self.assertIn(f"else {default})", inputs["rimworldVersion"]["description"])
        for name in ("rimworldVersion", "hiddenWindow"):
            self.assertIn(f'"$1" == "{inputs[name]["args"][0]}"', launcher)


if __name__ == "__main__":
    unittest.main()
