#!/usr/bin/env python3
"""Tests for check_agent_docs.py. Run this file directly."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "check_agent_docs.py")


class CheckAgentDocsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = folder.name
        self.home = os.path.join(self.base, "home")
        os.mkdir(self.home)
        self.write("repo/scripts/build.sh", 'case "$1" in --format | --rebuild-all) ;; esac\n')
        self.write("repo/lore/ui.md", "# UI\n")
        self.write("repo/.claude/skills/run/SKILL.md", "Read [the details](details/more.md).\n")
        self.write("repo/.claude/skills/run/details/more.md", "See [the skill](../SKILL.md).\n")
        shutil.copy(SCRIPT, os.path.join(self.base, "repo/scripts"))
        subprocess.run(["git", "init", "-q", os.path.join(self.base, "repo")], check=True)

    def write(self, name, text):
        path = os.path.join(self.base, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)

    def run_check(self, *args, script="repo/scripts/check_agent_docs.py", **env):
        environment = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
        return subprocess.run(
            [sys.executable, os.path.join(self.base, script), *args],
            env={**environment, "HOME": self.home, **env},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
        )

    def problems(self, text, name="devtools/doc.md"):
        self.write(f"repo/{name}", text)
        result = self.run_check()
        self.assertEqual("", result.stderr)
        problems = [line for line in result.stdout.splitlines() if line.startswith(f"{name}:")]
        self.assertEqual(1 if problems else 0, result.returncode, result.stdout)
        return [line.removeprefix(f"{name}:") for line in problems]

    def assert_accepted(self, *texts, **kwargs):
        for text in texts:
            with self.subTest(text):
                self.assertEqual([], self.problems(text, **kwargs))

    def assert_problem(self, text, message, line=1, **kwargs):
        with self.subTest(text):
            problems = self.problems(text, **kwargs)
            self.assertEqual(1, len(problems), problems)
            self.assertTrue(problems[0].startswith(f"{line}: "), problems)
            self.assertIn(message, problems[0])

    def test_reports_links_to_missing_files(self):
        self.assert_problem("Text.\n\n[ui](../lore/gone.md#top)", "../lore/gone.md", line=3)
        self.assert_accepted(
            "[ui](../lore/ui.md#top) [here](#top) [web](https://example.com/gone.md)",
            "[lore](../lore/)",
            "`[text](gone)`",
        )

    def test_reports_missing_paths_in_code(self):
        for path in (
            "gabs.md",
            "gone.sh",
            "scripts/gone.sh",
            "lore/gone.md",
            ".claude/skills/gone/",
            "rimworld-utils/gone.props",
            "../rimworld-utils/lore/gone.md",
            "../../rimworld-utils/lore/gone.md",
            "/home/alex/Documents/Projects/RimWorld/rimworld-utils/lore/gone.md",
        ):
            self.assert_problem(f"Read `{path}`.", "gone" if "gone" in path else path)
        self.assert_problem("```bash\nls\nscripts/gone.sh 1.7\n```", "scripts/gone.sh", line=3)

    def test_accepts_paths_that_exist(self):
        self.assert_accepted(
            "`ui.md`, `lore/ui.md:12`, `../lore/ui.md`, `build.sh`, `.claude/skills/run/`",
            "`rimworld-utils/lore/ui.md` and `../rimworld-utils/scripts/build.sh`",
            "`../../rimworld-utils/.claude/skills` and `../../rimworld-utils/lore/ui.md`",
            "`/home/alex/Documents/Projects/RimWorld/rimworld-utils/lore/ui.md`",
        )

    def test_accepts_paths_that_are_not_fixed_or_in_a_mod(self):
        self.assert_accepted(
            "`lore/<file>.md`, `scripts/*.sh`, `$S/gone.py`",
            "`CHANGELOG.md`, `Source/Mod/Gone.md`, `.vscode/launch.json`, `Gone.cs`",
            "```xml\n<a>scripts/gone.sh</a>\n```",
        )

    def test_reports_paths_relative_to_a_skill(self):
        name = ".claude/skills/run/SKILL.md"
        self.assert_accepted("`details/more.md`", name=name)
        self.assert_problem("`details/gone.md`", "details/gone.md", name=name)

    def test_checks_paths_in_the_skills_own_folder(self):
        name = ".claude/skills/run/SKILL.md"
        self.write("repo/.claude/skills/run/tool.py", '"--known"\n')
        self.assert_accepted(
            "Run `${CLAUDE_SKILL_DIR}/tool.py --known` or `python3 ${CLAUDE_SKILL_DIR}/tool.py`.",
            "```bash\n${CLAUDE_SKILL_DIR}/tool.py --known >x\n```",
            "`${CLAUDE_SKILL_DIR}/<file>`",
            name=name,
        )
        self.assert_problem("`${CLAUDE_SKILL_DIR}/gone.py`", ".claude/skills/run/gone.py doesn't exist", name=name)
        self.assert_problem("`${CLAUDE_SKILL_DIR}/tool.py --gone`", "tool.py has no option --gone", name=name)

    def test_reports_the_skills_own_folder_outside_a_skill_file(self):
        for name in (".claude/skills/run/details/more.md", "devtools/doc.md"):
            self.assert_problem("`${CLAUDE_SKILL_DIR}/details/more.md`", "only in a SKILL.md", name=name)
            self.assert_accepted("`${CLAUDE_SKILL_DIR}` and `${CLAUDE_SKILL_DIR}/<file>`", name=name)

    def test_reports_options_that_a_script_does_not_have(self):
        for command in (
            "scripts/build.sh --gone",
            "OBJ_DIR=obj/agent build.sh 1.7 [--gone <x>]",
            "ls --all | scripts/build.sh --format --gone",
        ):
            self.assert_problem(f"`{command}`", "build.sh has no option --gone")
        self.assert_problem("`build.sh --rebuild`", "no option --rebuild")
        self.assert_problem("```\nscripts/build.sh \\\n  --gone\n```", "--gone", line=3)

    def test_accepts_options_of_the_script_and_of_other_commands(self):
        self.assert_accepted(
            "`scripts/build.sh --format`",
            "`scripts/build.sh | sort --unique`",
            "`scripts/build.sh; dotnet build --property`",
            "`scripts/build.sh '--quoted'`",
            "`scripts/build.sh --format $(rg --files .)`",
        )

    def write_sections(self):
        self.write(
            "repo/lore/ui.md",
            "# UI\n\n## Set `a` on a menu\n\n**Do:** x\n\n## 2. Numbered\n\n**Do:** x\n\n## Explained (`b`, c)\n\n**Do:**\n\n"
            "- **Bold rule:** text.\n- Run it on 1.7 only, always.\n\n| Cell | Text |\n\n```md\n## In code\n```\n",
        )
        self.write("repo/lore/other.md", "## Elsewhere\n\n**Do:** x\n")

    def test_reports_references_to_missing_sections(self):
        self.write_sections()
        for text in (
            '`lore/ui.md`, "Gone"',
            'See `ui.md`\'s "Gone" section.',
            '`ui.md` (see "Gone")',
            '`ui.md` in `rimworld-utils`, "Gone".',
            '[ui](../lore/ui.md), "Gone"',
            'ui.md, "Gone"',
            '`ui.md`, "Numbered" and "Gone"',
            '"Gone" in `ui.md`',
            '`ui.md`, "Set `b` on a menu"',
            '`ui.md`, "In code"',
        ):
            self.assert_problem(text, "ui.md has no section")
        self.assert_problem('# Doc\n\n("Gone" below)', 'doc.md has no section "Gone"', line=3)
        self.assert_problem('`ui.md`, and "Numbered" in `other.md`', 'other.md has no section "Numbered"')

    def test_accepts_references_to_sections(self):
        self.write_sections()
        self.assert_accepted(
            '`ui.md`, "Set `a` on a menu".',
            '`lore/ui.md`, "Numbered", "2. Numbered" and "Explained".',
            '`ui.md`, "Explained (`b`, c)"',
            '`ui.md`, "Bold rule", "Cell" and "Run it on 1.7 only"',
            '`ui.md`, and "Elsewhere" in `other.md`',
            '# Doc\n\nSee "Doc" above.',
        )

    def test_looks_up_sections_of_a_mods_instructions_in_the_shared_file(self):
        self.write("repo/CLAUDE.md", "## Checks\n")
        self.write("repo/CLAUDE.shared.md", "## Code conventions\n")
        self.assert_accepted(
            'CLAUDE.md, "Code conventions"',
            '`CLAUDE.shared.md`, "Code conventions"',
            '`rimworld-utils/CLAUDE.md`, "Checks"',
            "the mod's `CLAUDE.local.md`",
        )
        self.assert_problem('`CLAUDE.md`, "Checks"', 'CLAUDE.md has no section "Checks"')
        self.assert_problem('`CLAUDE.shared.md`, "Checks"', 'CLAUDE.shared.md has no section "Checks"')

    def test_checks_sections_named_after_a_skill(self):
        self.write("repo/.claude/skills/run/SKILL.md", "# Run\n\n## Launching\n\n## 2. Stopping the game\n")
        self.assert_accepted(
            'Follow the `run` skill\'s "Launching" and "Stopping the game" sections.',
            'The `run` skill\'s "every change" rule.',
        )
        for text in (
            'as the `run` skill\'s "Gone" step does',
            'the `run` skill\'s "Launching", "Stopping the game" and "Gone" sections',
        ):
            self.assert_problem(text, 'the skill run has no section "Gone"')
        self.assert_problem('The `gone` skill\'s "Launching" section.', "the skill gone is neither")

    def test_checks_sections_of_personal_skills_only_where_they_are(self):
        text = 'The `address-task` skill\'s "Gone" section.'
        self.assert_accepted(text)
        self.write("home/.claude/skills/address-task/SKILL.md", "## Here\n")
        self.assert_problem(text, 'the skill address-task has no section "Gone"')
        self.assert_accepted('The `address-task` skill\'s "Here" section.')

    def test_does_not_take_other_quoted_text_for_a_section(self):
        self.write_sections()
        self.assert_accepted(
            '`ui.md` has an "every change" rule.',
            '`ui.md`. "Gone" is a word.',
            "| `ui.md` | \"Gone\" |",
            '"The versions" below means these.',
            '`README.md`, "Gone"',
            '`Source/Mod/gone.md`, "Gone"',
        )

    def test_reports_unknown_skills(self):
        self.assert_accepted("The `run` skill, or `/run 1.7`, uses `/tmp`.")
        self.assert_problem("Use the `gone` skill.", "the skill gone")
        self.assert_problem("The `run` and `gone` skills.", "the skill gone")
        self.assert_problem("The `gone`, `run`, and `address-task` skills.", "the skill gone")
        self.assert_problem("Type `/gone 1.7`.", "the skill gone")

    def test_checks_personal_skills_only_where_they_are(self):
        text = "The `address-task` skill."
        self.assert_accepted(text)
        self.assertIn("Skipped 1 ", self.run_check().stdout)
        self.write("home/.claude/skills/other/SKILL.md", "")
        self.assert_problem(text, "~/.claude/skills")
        self.write("home/.claude/commands/address-task.md", "")
        self.assert_accepted(text)
        self.assertNotIn("Skipped", self.run_check().stdout)

    def test_checks_paths_outside_the_repository_only_where_they_are(self):
        self.assert_accepted("`../Laboratory/gone.md`, `~/.claude/hooks/gone.py`")
        self.assertIn("Skipped 2 ", self.run_check().stdout)
        self.write("Laboratory/here.md", "")
        self.write("home/.claude/with space/here.py", "")
        self.assert_problem("`../Laboratory/gone.md`", "../Laboratory/gone.md")
        self.assert_problem("`~/.claude/hooks/gone.py`", "~/.claude/hooks/gone.py")
        self.assert_accepted("`../Laboratory/here.md`, `~/.claude/with space/here.py`")

    def test_reports_unusable_lore_hints(self):
        def lore(hint):
            return f"# Lore\n\n## Entry\n\n<!-- hint cs: A -->\n\n**Do:** {hint}\n"

        def entry(hint):
            return f"# Lore\n\n## Entry\n{hint}\n\n**Do:** Text.\n"

        name = "lore/things.md"
        self.assert_accepted(entry("<!-- hint cs,search: A\\( -->\n<!-- hint defs: B -->"), name=name)
        self.assert_problem(entry("<!-- hint cs: A( -->"), "regex is invalid", line=4, name=name)
        self.assert_problem(entry("<!-- hint cs,xml: A -->"), "'xml'", line=4, name=name)
        self.assert_problem(entry("<!-- hint: A -->"), "form", line=4, name=name)
        self.assert_problem(lore("Text."), "directly below", line=5, name=name)

    def test_accepts_lore_entries_in_the_documented_format(self):
        name = "lore/things.md"
        self.assert_accepted(
            "## Entry\n\n**Do:** Text.\n",
            "## Entry\n<!-- hint cs: A -->\n<!-- checked: 1.6, 1.7 -->\n\n"
            "**Symptom:** Text.\n\n**Do:**\n\n- **Bold:** text.\n\n```md\n## Code\n**Fix:** x\n```\n\n"
            "**Why:** Text.\n\n**Unverified:** Text.\n\n## Next\n<!-- checked: 1.7 -->\n<!-- hint cs: A -->\n\n**Do:** Text.\n",
            f"## {'a' * 120}\n\n**Do:** Text.\n",
            name=name,
        )
        self.assert_accepted("## Heading\n\nText.\n\n**Fix:** Text.\n")

    def test_reports_lore_entries_that_break_the_format(self):
        name = "lore/things.md"
        for text, message, line in (
            ("## Entry\n\n**Why:** Text.\n", "has no **Do:** field", 1),
            ("## Entry\n\n**Why:** Text.\n\n## Next\n\n**Do:** Text.\n", "has no **Do:** field", 1),
            ("## Entry\n\nText.\n\n**Do:** Text.\n", "before the first field", 3),
            ("## Entry\n\n**Why:** Text.\n\n**Do:** Text.\n", "**Do:** has to come before **Why:**", 5),
            ("## Entry\n\n**Do:** Text.\n\n**Do:** Text.\n", "**Do:** is there twice", 5),
            ("## Entry\n\n**Do:** Text.\n\n**Fix:** Text.\n", "**Fix:** isn't a field", 5),
            ("## Entry\n\n**Do:** Text.\n\n**Fix**: Text.\n", "**Fix**: isn't a field", 5),
            ("## Entry\n\n**Do:** Text.\n\n*Why it's tricky:* Text.\n", "*Why it's tricky:* isn't a field", 5),
            ("## Entry\n\n**Do:** Text.\n\n> **Unverified:** Text.\n", "**Unverified:** isn't a field", 5),
            (f"## {'a' * 121}\n\n**Do:** Text.\n", "121 characters", 1),
            ("## Entry\n<!-- checked: 1.6 and 1.7 -->\n\n**Do:** Text.\n", "'<!-- checked: 1.6, 1.7 -->'", 2),
            ("## Entry\n\n<!-- checked: 1.7 -->\n\n**Do:** Text.\n", "directly below", 3),
        ):
            self.assert_problem(text, message, line=line, name=name)

    def test_checks_new_files_only_in_folders(self):
        self.write("repo/REPORT.md", "`gone.md`")
        self.assertEqual(0, self.run_check().returncode)
        subprocess.run(["git", "-C", os.path.join(self.base, "repo"), "add", "REPORT.md"], check=True)
        self.assertIn("REPORT.md:1: ", self.run_check().stdout)

    def test_does_not_accept_ignored_files(self):
        self.write("repo/.gitignore", "/lore/local.md\n")
        self.write("repo/lore/local.md", "")
        self.assert_problem("`lore/local.md`", "lore/local.md")

    def test_checks_the_repository_through_a_mods_symlink(self):
        os.mkdir(os.path.join(self.base, "mod"))
        os.symlink(os.path.join(self.base, "repo/scripts"), os.path.join(self.base, "mod/scripts"))
        self.write("repo/lore/ui.md", "`gone.md`")
        self.assertIn("lore/ui.md:1: ", self.run_check(script="mod/scripts/check_agent_docs.py").stdout)

    def test_annotates_the_line_in_a_workflow(self):
        self.write("repo/lore/ui.md", "`gone.md`")
        self.assertIn("::error file=lore/ui.md,line=1,", self.run_check(GITHUB_ACTIONS="true").stdout)

    def test_rejects_arguments(self):
        self.assertEqual(2, self.run_check("--unknown").returncode)


if __name__ == "__main__":
    unittest.main()
