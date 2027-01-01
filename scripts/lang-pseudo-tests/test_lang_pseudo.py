#!/usr/bin/env python3
"""Tests the pseudo-language's texts, and when lang_pseudo.sh, build.sh and gabs-launch.sh install it, on a
throwaway mod with fake dotnet and flatpak commands.

Usage: scripts/lang-pseudo-tests/test_lang_pseudo.py
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from pseudo_language import pseudo  # noqa: E402

ENGLISH = """<?xml version="1.0" encoding="utf-8"?>
<LanguageData>
    <!-- params: {0}: name -->
    <Greeting>Hello &lt;b&gt;there&lt;/b&gt; &amp; {0}\\nbye</Greeting>
    <Later>TODO</Later>
</LanguageData>
"""
FAKES = {
    "dotnet": "#!/usr/bin/env bash\nmkdir -p 1.7/Assemblies\n",
    "flatpak": "#!/usr/bin/env bash\n",
    "flatpak-spawn": '#!/usr/bin/env bash\nshift\nexec "$@"\n',
    "pgrep": '#!/usr/bin/env bash\n[[ "$*" == *"-x steam" ]] && echo 4321\n',
}


class Texts(unittest.TestCase):
    def test_a_text_gets_accents_and_marks(self):
        text = pseudo("Settings")
        self.assertRegex(text, r"^«.+»$")
        self.assertNotRegex(text[1:-1], "[Seins]")

    def test_a_text_becomes_about_40_percent_longer(self):
        for text in (
            "Allow the hunting of animals",
            "Disabling this setting hides the tab from the game.",
            "Click to change the period",
        ):
            with self.subTest(text=text):
                self.assertAlmostEqual(
                    len(pseudo(text)) / len(text), 1.4, delta=0.12
                )

    def test_what_is_not_text_stays(self):
        for syntax in (
            "{0}",
            "{{0}}",
            "{0:F1}",
            "{PAWN_nameDef}",
            "{PAWN_gender ? his : her}",
            "{0 ? {1_label} : none}",
            "<color=#ffeedd>",
            "</color>",
            "(*Name)",
            "(/Name)",
            "\\n\\n",
            "[PAWN_nameDef]",
            "https://example.com/page",
        ):
            with self.subTest(syntax=syntax):
                text = pseudo(f"one {syntax} one")
                self.assertEqual(text.count(syntax), 1, text)
                self.assertNotIn("one", text.replace(syntax, ""))

    def test_ordinary_brackets_are_text(self):
        self.assertNotIn("(one)", pseudo("one (one)"))

    def test_an_unclosed_brace_does_not_hide_the_text_before_it(self):
        self.assertNotIn("one", pseudo("one {0"))

    def test_a_grammar_rule_keeps_its_name(self):
        self.assertRegex(pseudo("r_text(p=2)->one [x]"), r"^r_text\(p=2\)->«.*\[x\]»$")

    def test_a_text_without_a_translation_stays(self):
        for text in ("", "  ", "TODO"):
            self.assertEqual(pseudo(text), text)


class Install(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.mod = self.base / "Mod"
        self.common = (
            self.base
            / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
        )
        self.installed = self.common / "RimWorld/Mods/Mod"
        self.prefs = self.mod / ".savedatafolder/1.7/Config/Prefs.xml"
        self.write(self.prefs.with_name("ModsConfig.xml"), "<li>test.mod</li>")
        for name, text in FAKES.items():
            self.write(self.base / "bin" / name, text).chmod(0o755)
        self.write(self.common / "RimWorld/Version.txt", "1.7.5041 rev1065\n")
        self.write(self.common / "RimWorld/RimWorld", "").chmod(0o755)
        self.write(self.mod / ".vscode/build_config.sh", "MOD_NAME=Mod\n")
        self.write(
            self.mod / "About/About.xml",
            "<ModMetaData>\n<packageId>test.mod</packageId>\n<supportedVersions>\n"
            "<li>1.7</li>\n</supportedVersions>\n</ModMetaData>\n",
        )
        self.write(self.mod / "Common/Languages/English/Keyed/Sub/Mod.xml", ENGLISH)
        self.write(
            self.mod / "Common/Languages/English/DefInjected/ThingDef/Things.xml",
            "<LanguageData><Thing.label>thing</Thing.label>"
            "<Thing.names><li>one</li></Thing.names></LanguageData>",
        )
        (self.mod / "scripts").symlink_to(SCRIPTS)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run_script(self, name, *args, code=0, cwd=None, **env):
        """Runs the mod's script by its relative path from cwd (default: the mod's root)."""
        cwd = cwd or self.mod
        unset = (
            "OBJ_DIR",
            "INSTALL_LOCK_FD",
            "GABP_SERVER_PORT",
            "SKIP_PSEUDO_LANGUAGE",
            "TEST_PLAN",
        )
        result = subprocess.run(
            [os.path.relpath(self.mod / "scripts" / name, cwd), *args],
            cwd=cwd,
            env={
                **{key: value for key, value in os.environ.items() if key not in unset},
                "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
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

    def pseudo_files(self, root=None):
        files = (root or self.installed).glob("**/Languages/Pseudo/**/*.xml")
        return sorted(str(file).split("/Pseudo/")[1] for file in files)

    def test_a_build_installs_the_language_only_while_it_is_on(self):
        self.run_script("build.sh", "1.7")
        self.assertEqual(self.pseudo_files(), [])
        self.run_script("lang_pseudo.sh", "on")
        self.run_script("build.sh", "1.7")
        self.assertEqual(
            self.pseudo_files(), ["DefInjected/ThingDef/Things.xml", "Keyed/Sub/Mod.xml"]
        )
        self.assertEqual(self.pseudo_files(self.mod), [])
        self.run_script("lang_pseudo.sh", "off")
        self.run_script("build.sh", "1.7", SKIP_MOD_FOLDER_REMOVAL="true")
        self.assertEqual(self.pseudo_files(), [])

    def test_the_installed_files_hold_the_changed_texts(self):
        self.run_script("lang_pseudo.sh", "on")
        self.run_script("build.sh", "1.7")
        language = self.installed / "Common/Languages/Pseudo"
        keyed = ET.parse(language / "Keyed/Sub/Mod.xml").getroot()
        self.assertEqual([key.tag for key in keyed], ["Greeting", "Later"])
        self.assertRegex(
            keyed[0].text, r"^«[^<]+<b>[^<]+</b> & \{0\}\\nb[^e]+»$"
        )
        self.assertEqual(keyed[1].text, "TODO")
        injected = ET.parse(language / "DefInjected/ThingDef/Things.xml").getroot()
        for text in (injected[0].text, injected[1][0].text):
            self.assertRegex(text, "^«.+»$")

    def test_a_broken_english_file_does_not_stop_the_build(self):
        self.write(self.mod / "Common/Languages/English/Keyed/Broken.xml", "<oops>")
        self.run_script("lang_pseudo.sh", "on")
        output = self.run_script("build.sh", "1.7")
        self.assertIn("Broken.xml", output)
        self.assertIn("Warning: The pseudo-language is incomplete", output)
        self.assertIn("Keyed/Sub/Mod.xml", self.pseudo_files())

    def test_live_sessions_get_the_language_but_test_runs_do_not(self):
        self.run_script("lang_pseudo.sh", "on")
        gabs = {"GABP_SERVER_PORT": "1234", "GABP_TOKEN": "token"}
        self.run_script("gabs-launch.sh", **gabs)
        self.assertNotEqual(self.pseudo_files(), [])
        for args, env in (
            ((), {}),
            (("--test", "--exit"), {}),
            (("--test", "--exit"), gabs),
            (("--test-plan", "Some"), gabs),
        ):
            with self.subTest(args=args, env=env):
                self.run_script("gabs-launch.sh", *args, **env)
                self.assertEqual(self.pseudo_files(), [])

    def test_only_the_language_of_an_existing_prefs_file_changes(self):
        for before, changed in (
            ("  <langFolderName>German</langFolderName>\n", ""),
            ("", "  <langFolderName>Pseudo</langFolderName>\n"),
        ):
            with self.subTest(before=before):
                text = f"<PrefsData>\n  <uiScale>2</uiScale>\n{before}</PrefsData>\n"
                self.write(self.prefs, text)
                self.run_script("lang_pseudo.sh", "on", "1.7")
                expected = re.sub("German", "Pseudo", text)
                if changed:
                    expected = text.replace("</PrefsData>", f"{changed}</PrefsData>")
                self.assertEqual(self.prefs.read_text(), expected)

    def test_it_changes_its_own_mod_when_called_from_another_folder(self):
        other = self.base / "Other"
        other.mkdir()
        for folder, state, language in ((self.base, "on", "Pseudo"), (other, "off", "English")):
            with self.subTest(folder=folder):
                self.run_script("lang_pseudo.sh", state, cwd=folder)
                self.assertIn(
                    f"<langFolderName>{language}</langFolderName>", self.prefs.read_text()
                )

    def test_it_says_when_git_tracks_the_changed_file(self):
        self.assertNotIn("Git tracks", self.run_script("lang_pseudo.sh", "on"))
        for args in (("init", "-q"), ("add", "-f", self.prefs)):
            subprocess.run(["git", "-C", self.mod, *args], check=True)
        self.assertIn("Git tracks", self.run_script("lang_pseudo.sh", "on"))

    def test_wrong_arguments_change_nothing(self):
        for args in ((), ("maybe",), ("on", "next"), ("on", "1.7", "1.6")):
            with self.subTest(args=args):
                self.run_script("lang_pseudo.sh", *args, code=4)
                self.assertFalse(self.prefs.exists())


if __name__ == "__main__":
    unittest.main()
