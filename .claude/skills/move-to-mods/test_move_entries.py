#!/usr/bin/env python3
"""Tests of move_entries.py, on made-up mods. Skipped without ~/.claude/scripts/report, such as in CI."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("move_entries.py")
REPORT_LIB = Path("~/.claude/scripts/report/reportlib.py").expanduser()

SOURCE = """# Opportunity Report

<!-- report: type=opportunities prefix=OPP -->

## Findings

### OPP-001 [dx] Power Diode and Task List lack a thing

- **Impact:** low
- **Effort:** S
- **Description:** Both lack it.
- **Suggestion:** Add it.

### OPP-002 [dx] The script is slow

- **Impact:** low
- **Effort:** S
- **Description:** Seen in PowerDiode, after OPP-001.
- **Suggestion:** Make it fast.

### ✅ OPP-003 [dx] Finished, about TaskList

- **Description:** Named OPP-001 once.

### OPP-004 [dx] No mod has a that

- **Impact:** low
- **Effort:** S
- **Description:** None has it.
- **Suggestion:** Add it.

### OPP-005 [dx] The output is ugly

- **Impact:** low
- **Effort:** S
- **Description:** In all mods.
- **Suggestion:** Make it nice.

## Where to Start

- **OPP-001**: quick.
"""

MOD_REPORT = """# Opportunity Report

<!-- report: type=opportunities prefix=OPP -->

## Findings

### OPP-007 [dx] An old one

- **Impact:** low
- **Effort:** S
- **Description:** It has no `that` yet.
- **Suggestion:** Do it.

### ✅ OPP-008 [dx] A finished one

- **Description:** Also about that.
"""

PLAN = """
[[entry]]
from = "OPP-001"
mods = ["PowerDiode", "TaskList"]
name = "thing"
heading = "[dx] No thing for {{versions}}"
body = '''
- **Impact:** low
- **Effort:** S
- **Description:** {{mod}} lacks it.
- **Suggestion:** Add it.
'''
[entry.vars.versions]
TaskList = "1.5"
default = "1.7"

[[entry]]
from = ["OPP-001", "OPP-004"]
mods = "TaskList"
note = "the test"
heading = "[tests] No test of the thing"
body = '''
- **Impact:** low
- **Effort:** S
- **Description:** Do {{id:thing}} first. See OPP-002 and [this](Missing.cs).
- **Suggestion:** Write it.
'''

[[entry]]
from = "OPP-004"
mods = "rimworld-utils"
heading = "[dx] Require that"
body = '''
- **Impact:** low
- **Effort:** S
- **Description:** Nothing requires it.
- **Suggestion:** Do so once all have it.
'''

[[covered]]
from = "OPP-004"
mods = { PowerDiode = "OPP-007" }

[left]
OPP-004 = "HotSwap needs none."
"""


@unittest.skipUnless(REPORT_LIB.exists(), "needs ~/.claude/scripts/report")
class MoveEntries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "RimWorld"
        self.plan = Path(temp.name) / "work/plan.toml"
        self.source = self.write("rimworld-utils/OPPORTUNITIES.md", SOURCE)
        self.power_diode = self.write("PowerDiode/OPPORTUNITIES.md", MOD_REPORT)
        self.task_list = self.write("TaskList/OPPORTUNITIES.md", MOD_REPORT)
        self.about("PowerDiode", "Power Diode", "1.7", "1.6")
        self.about("TaskList", "Task List", "1.5")
        self.about("HotSwap", "HotSwap", "1.4")
        self.write("Third-Party/README.md", "Not a mod.")
        self.write_plan(PLAN)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def about(self, folder, name, *versions):
        items = "".join(f"<li>{v}</li>" for v in versions)
        self.write(
            f"{folder}/About/About.xml",
            f"<ModMetaData><name>{name}</name><supportedVersions>{items}</supportedVersions></ModMetaData>",
        )

    def write_plan(self, text):
        self.plan.parent.mkdir(exist_ok=True)
        self.plan.write_text(text)

    def run_script(self, code, *args):
        result = subprocess.run(
            [sys.executable, SCRIPT, "--root", self.root, *args], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def apply(self, code, *args):
        return self.run_script(code, "apply", self.source, self.plan, *args)

    def assert_unchanged(self):
        self.assertEqual(self.source.read_text(), SOURCE)
        self.assertEqual(self.power_diode.read_text(), MOD_REPORT)
        self.assertEqual(self.task_list.read_text(), MOD_REPORT)
        self.assertFalse((self.root / "HotSwap/OPPORTUNITIES.md").exists())

    def assert_refused(self, message, *args):
        self.assertIn(message, self.apply(1, *args, "--write"))
        self.assert_unchanged()

    def test_candidates(self):
        likely, _, rest = self.run_script(0, "candidates", self.source).partition("Only the text does (")
        self.assertIn("OPP-001", likely)
        self.assertIn("PowerDiode, TaskList", likely)
        self.assertIn("OPP-004", likely)
        self.assertNotIn("OPP-002", likely)
        named, _, general = rest.partition("mods in general")
        self.assertIn("OPP-002", named)
        self.assertIn("OPP-005", general)
        self.assertNotIn("OPP-003", likely + rest)

    def test_mods(self):
        out = self.run_script(0, "mods")
        self.assertIn("PowerDiode 'Power Diode': 1.6, 1.7; OPPORTUNITIES.md (1 open)", out)
        self.assertIn("HotSwap: 1.4; no reports", out)
        self.assertNotIn("Third-Party", out)

    def test_search(self):
        out = self.run_script(0, "search", "no such", "`THAT`")
        self.assertIn("TaskList/OPPORTUNITIES.md OPP-007: An old one", out)
        self.assertIn("It has no `that` yet.", out)
        self.assertNotIn("OPP-008", out)
        self.assertIn("OPP-008 (completed)", self.run_script(0, "search", "that", "--state", "all"))
        self.run_script(2, "search", "(")

    def test_reports_that_are_not_in_the_format_are_refused(self):
        broken = MOD_REPORT.replace("- **Effort:** S\n", "")
        self.power_diode.write_text(broken)
        refused = "PowerDiode/OPPORTUNITIES.md isn't in the report format"
        out = self.run_script(1, "search", "that")
        self.assertIn(refused, out)
        self.assertIn("TaskList/OPPORTUNITIES.md OPP-007", out)
        self.assertNotIn("PowerDiode/OPPORTUNITIES.md OPP-007", out)
        out = self.run_script(1, "mods")
        self.assertIn("OPPORTUNITIES.md (not in the report format)", out)
        self.assertIn("TaskList 'Task List': 1.5; OPPORTUNITIES.md (1 open)", out)
        self.assertIn(refused, self.apply(1, "--write"))
        self.assertIn(refused, self.run_script(1, "candidates", self.power_diode))
        self.assertEqual(self.power_diode.read_text(), broken)
        self.assertEqual(self.source.read_text(), SOURCE)
        self.assertEqual(self.task_list.read_text(), MOD_REPORT)

    def test_apply_shows_the_result_without_changing_a_report(self):
        out = self.apply(0)
        self.assert_unchanged()
        self.assertIn("TaskList OPP-009: No thing for 1.5", out)
        self.assertIn("OPP-001: In the mods' own `OPPORTUNITIES.md`: OPP-009 in PowerDiode", out)
        self.assertIn("Nothing written yet", out)
        self.assertIn("No thing for 1.7", (self.plan.parent / "plan-drafts/PowerDiode.md").read_text())

    def test_apply_writes_every_report(self):
        out = self.apply(0, "--write")
        power_diode, task_list, source = (p.read_text() for p in (self.power_diode, self.task_list, self.source))
        self.assertIn("### OPP-009 [dx] No thing for 1.7", power_diode)
        self.assertIn("PowerDiode lacks it.", power_diode)
        self.assertIn("### OPP-009 [dx] No thing for 1.5", task_list)
        self.assertIn("Do OPP-009 first.", task_list)
        self.assertIn("### ✅ OPP-001 ", source)
        self.assertIn(
            "- **Left:** In the mods' own `OPPORTUNITIES.md`: OPP-009 in PowerDiode, OPP-009 in TaskList and "
            "OPP-010 in TaskList (the test).",
            source,
        )
        self.assertIn("### ✅ OPP-004 ", source)
        self.assertIn(
            "- **Left:** In the mods' own `OPPORTUNITIES.md`: OPP-007 in PowerDiode and OPP-010 in TaskList (the "
            "test). In this file: OPP-006. HotSwap needs none.",
            source,
        )
        self.assertIn("### OPP-006 [dx] Require that", source)
        self.assertEqual((self.plan.parent / "plan-backup/rimworld-utils.md").read_text(), SOURCE)
        self.assertEqual((self.plan.parent / "plan-backup/TaskList.md").read_text(), MOD_REPORT)

        self.assertIn("TaskList OPP-010 mentions OPP-002, which is nothing in that report", out)
        self.assertIn("TaskList OPP-010 links to Missing.cs, which doesn't exist there", out)
        self.assertIn("OPP-002 mentions OPP-001", out)
        self.assertIn("'Where to Start' mentions OPP-001", out)
        self.assertNotIn("OPP-003 mentions", out)

    def test_apply_from_a_mod(self):
        self.about("PowerDiode", "Power Diode", "1.7")
        self.write_plan(PLAN.partition("[[entry]]\nfrom = [")[0].replace("OPP-001", "OPP-007").replace('"PowerDiode", ', ""))
        self.run_script(0, "apply", self.power_diode, self.plan, "--write")
        self.assertIn("- **Left:** In TaskList's own `OPPORTUNITIES.md`: OPP-009.", self.power_diode.read_text())
        self.assertEqual(self.source.read_text(), SOURCE)

    def test_a_second_run_is_refused(self):
        self.apply(0, "--write")
        self.assertIn("OPP-001 is already completed", self.apply(1, "--write"))

    def test_an_open_entry_with_the_same_title_is_refused(self):
        self.write_plan(PLAN.replace('"[tests] No test of the thing"', '"[dx] An old one"'))
        self.assert_refused("TaskList: OPP-007 already has the title 'An old one'")

    def test_a_deferred_entry_covers_its_subject_but_does_not_move(self):
        deferred = MOD_REPORT.replace("### OPP-007", "### ⌚ OPP-007").replace("Do it.", "Do it.\n- **Deferred:** Until 2.0.")
        self.power_diode.write_text(deferred)
        self.task_list.write_text(deferred)
        self.assertIn("PowerDiode/OPPORTUNITIES.md OPP-007 (deferred): An old one", self.run_script(0, "search", "that"))
        self.apply(0)
        self.write_plan(PLAN.replace('"[tests] No test of the thing"', '"[dx] An old one"'))
        self.assertIn("TaskList: OPP-007 already has the title", self.apply(1))

        self.write_plan(PLAN)
        self.source.write_text(
            SOURCE.replace("### OPP-001", "### ⌚ OPP-001").replace("- **Suggestion:** Add it.", "- **Deferred:** Until 2.0.\n- **Suggestion:** Add it.", 1)
        )
        self.assertIn("OPP-001 is deferred; only open entries move", self.apply(1))
        likely, _, rest = self.run_script(0, "candidates", self.source).partition("Deferred, so not looked at (1): ")
        self.assertNotIn("OPP-001 ", likely)
        self.assertEqual(rest.strip(), "OPP-001")

    def test_mistakes_in_the_plan_change_nothing(self):
        for old, new, message in (
            ('from = "OPP-001"', 'from = "OPP-099"', "OPP-099: not found"),
            ('["PowerDiode", "TaskList"]', '["PowerDiod", "TaskList"]', "PowerDiod isn't a mod"),
            ('default = "1.7"', "", "{{versions}} has no value for PowerDiode"),
            ('TaskList = "1.5"', 'HotSwap = "1.5"', "vars.versions names HotSwap"),
            ("{{id:thing}}", "NEW-1", "write {{id:<name>}} in place of NEW-n"),
            ("{{id:thing}}", "{{id:other}}", "{{id:other}} has no value"),
            ('PowerDiode = "OPP-007"', 'PowerDiode = "OPP-008"', "OPP-008 is completed"),
            ('PowerDiode = "OPP-007"', 'HotSwap = "OPP-001"', "HotSwap: there is no OPPORTUNITIES.md"),
            ("- **Effort:** S\n", "", "NEW-1 has no Effort"),
            ('note = "the test"', 'nota = "the test"', "unknown key 'nota'"),
            ("[left]", "[lefts]", "unknown table [lefts]"),
        ):
            with self.subTest(message):
                self.write_plan(PLAN.replace(old, new))
                self.assert_refused(message)

    def test_a_missing_report_is_only_created_when_asked_to(self):
        self.write_plan(PLAN.replace('["PowerDiode", "TaskList"]', '["HotSwap", "TaskList"]'))
        self.assert_refused("HotSwap has no OPPORTUNITIES.md; --create makes one")
        self.apply(0, "--write", "--create")
        created = (self.root / "HotSwap/OPPORTUNITIES.md").read_text()
        self.assertIn("<!-- report: type=opportunities prefix=OPP -->", created)
        self.assertIn("### OPP-001 [dx] No thing for 1.7", created)

    def ideas(self):
        """Makes the source a report with a name, type and prefix that the mods' reports don't have."""
        text = SOURCE.replace("type=opportunities prefix=OPP", "type=generic prefix=LIB").replace("OPP-", "LIB-")
        self.source.unlink()
        self.source = self.write("rimworld-utils/IDEAS.md", text)
        self.write_plan(PLAN.replace("OPP-001", "LIB-001").replace("OPP-004", "LIB-004").replace("OPP-002", "LIB-002"))
        return text

    def test_apply_to_a_report_with_another_name(self):
        self.ideas()
        out = self.apply(0, "--to", "OPPORTUNITIES.md", "--write")
        task_list, source = self.task_list.read_text(), self.source.read_text()
        self.assertIn("### OPP-009 [dx] No thing for 1.5", task_list)
        self.assertIn("Do OPP-009 first.", task_list)
        self.assertIn(
            "- **Left:** In the mods' own `OPPORTUNITIES.md`: OPP-007 in PowerDiode and OPP-010 in TaskList (the "
            "test). In this file: LIB-006. HotSwap needs none.",
            source,
        )
        self.assertIn("### LIB-006 [dx] Require that", source)
        self.assertIn("TaskList OPP-010 mentions LIB-002, which is nothing in that report", out)
        self.assertFalse((self.root / "rimworld-utils/OPPORTUNITIES.md").exists())
        self.assertFalse((self.root / "TaskList/IDEAS.md").exists())

    def test_the_other_name_is_needed_and_has_to_be_a_file_name(self):
        text = self.ideas()
        self.assertIn("TaskList has no IDEAS.md", self.apply(1, "--write"))
        self.assertIn("--to needs a file name", self.apply(1, "--to", "../OPPORTUNITIES.md", "--write"))
        self.assertEqual(self.source.read_text(), text)
        self.assertEqual(self.task_list.read_text(), MOD_REPORT)

    def test_a_new_report_with_another_name_gets_the_type_of_the_one_next_to_the_source(self):
        text = self.ideas()
        self.write_plan(self.plan.read_text().replace('["PowerDiode", "TaskList"]', '["HotSwap", "TaskList"]'))
        args = ("--to", "OPPORTUNITIES.md", "--create", "--write")
        self.assertIn("HotSwap has no OPPORTUNITIES.md, and there is none next to", self.apply(1, *args))
        self.assertEqual(self.source.read_text(), text)
        self.write("rimworld-utils/OPPORTUNITIES.md", MOD_REPORT)
        self.apply(0, *args)
        created = (self.root / "HotSwap/OPPORTUNITIES.md").read_text()
        self.assertIn("<!-- report: type=opportunities prefix=OPP -->", created)

    def test_format_is_a_valid_plan(self):
        example = self.run_script(0, "format").partition("\n")[2].partition("\nEach entry named in")[0]
        self.write("PowerDiode/OPPORTUNITIES.md", MOD_REPORT)
        self.about("TacticsMode", "Tactics Mode Redux", "1.5")
        self.write("TacticsMode/OPPORTUNITIES.md", MOD_REPORT.replace("OPP-007", "OPP-034"))
        self.source.write_text(SOURCE.replace("OPP-001", "OPP-012"))
        self.write_plan(example)
        self.assertIn("OPP-034 in TacticsMode (with the other checks)", self.apply(0))

    def test_unreadable_files(self):
        self.assertIn("No such file", self.run_script(2, "candidates", self.root / "NONE.md"))


if __name__ == "__main__":
    unittest.main()
