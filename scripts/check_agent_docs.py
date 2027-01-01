#!/usr/bin/env python3
"""Checks that what rimworld-utils' agent docs tell agents to read, run and use exists.

Usage: scripts/check_agent_docs.py

Checks the tracked Markdown files, and the new ones in subdirectories (new ones in the root are
reports). It always checks rimworld-utils itself, also when called through a mod's scripts symlink.

Reports each:
  relative link to a file that doesn't exist
  path in code (`...` or a shell code block) to a file or folder that doesn't exist
  --option after a script's name, in the same command, that the script doesn't contain
  section, named as `file.md`, "Name" or "Name" in `file.md` or the `name` skill's "Name" or "Name" below,
    that isn't a heading, bold text, a table cell or the start of a list item in that file; `CLAUDE.md`
    means a mod's, which is CLAUDE.shared.md, and `rimworld-utils/CLAUDE.md` the one here
  skill, named as `name` skill or `/name`, that doesn't exist
  path in ${CLAUDE_SKILL_DIR} outside a SKILL.md, where Claude Code doesn't replace it
  lore hint that ~/.claude/hooks/suggest-lore.py can't use
  lore entry that doesn't have the format that docs/lore-format.md describes

Paths with placeholders (<version>, *, $VAR) aren't checked, nor are those in a mod, unless their first
folder is also one here. Paths outside this repository are checked where the folder they are in exists,
and counted as skipped elsewhere, such as in CI.

Exit codes: 0 no problems; 1 problems found; 2 usage error or git failed.
"""

import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

# Files without a folder that the docs name but that are in a mod or written during a task.
OTHER_FILES = {
    "CHANGELOG.md",
    "CLAUDE.local.md",
    "HANDOVER.md",
    "OPPORTUNITIES.md",
    "README.md",
    "RR.md",
    "build_config.sh",
    "test-report.md",
}
# The user's own skills and commands, in ~/.claude, that the docs name. CI doesn't have them.
PERSONAL_SKILLS = {
    "address-task",
    "commit-message",
    "decompiler-mcp",
    "find-rimworld-mod",
}
# What a mod's CLAUDE.md, which the docs name without a folder, links to.
SHARED_INSTRUCTIONS = "CLAUDE.shared.md"
# Folders that a mod has its own version of.
MOD_FOLDERS = {".deps"}
# Claude Code replaces this in a SKILL.md with the folder that the file is in.
SKILL_FOLDER = "${CLAUDE_SKILL_DIR}/"
# Where the repositories are on the user's machine.
CANONICAL_PARENT = "/home/alex/Documents/Projects/RimWorld/"

# Keep these the same as in suggest-lore.py.
HINT_RE = re.compile(r"<!-- hint ([a-z,]+): (.+) -->\s*$")
HINT_KINDS = {"cs", "csproj", "defs", "patches", "lang", "about", "search"}

# The format of an entry in lore/, which docs/lore-format.md describes.
CHECKED_RE = re.compile(r"<!-- checked: \d+\.\d+(, \d+\.\d+)* -->\s*$")
LORE_FIELDS = ("Symptom", "Do", "Why", "Unverified")
LORE_LABEL_RE = re.compile(r"(> )?(\*\*[A-Z][^*]*(:\*\*|\*\*:)|\*[A-Z][^*]*(:\*(?!\*)|\*:))")
MAX_LORE_HEADING = 120

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*(\S*)")
SHELL_LANGUAGES = {"", "bash", "console", "sh", "shell"}
CODE_SPAN_RE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
LINK_RE = re.compile(r"\]\(([^()\s]+)\)")
SKILL_RE = re.compile(r"((?:`[a-z0-9-]+`(?:, (?:and |or )?| and | or ))*`[a-z0-9-]+`) skills?\b")
SLASH_COMMAND_RE = re.compile(r"/([a-z][a-z0-9-]*)(?=\s|$)")
TOKEN_RE = re.compile(r"[^\s'\"`()\[\]|;,=&]+")
QUOTED_RE = re.compile(r"'[^']*'|\"[^\"]*\"")
SEPARATOR_RE = re.compile(r"\s\|\s|;|&&|\|\||\$\(")
OPTION_RE = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")

HEADING_RE = re.compile(r"#{1,6}\s+(.+?)(?:\s+#+)?\s*$")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
LIST_ITEM_RE = re.compile(r"\s*(?:[-*]|\d+\.)\s+(.+)")
# One or more section names, each in double quotes. Quoted text that isn't one mostly starts in lower case.
SECTION_RE = re.compile(r"\"((?=[A-Z0-9`])(?:`[^`]*`|[^\"`])+)\"")
SECTIONS = rf"{SECTION_RE.pattern}(?:(?:, (?:and |or )?| and | or ){SECTION_RE.pattern})*"
DOC_NAME = r"(?<![\w./~-])((?:~/|/)?[\w./-]+\.md)`?"
# `ui.md`, "Name"; `ui.md`'s "Name"; `ui.md` (see "Name"); `ui.md` in `rimworld-utils`, "Name"
SECTIONS_AFTER_DOC_RE = re.compile(
    rf"{DOC_NAME}(?: in `[^`]+`)?[^\"`|.;]{{0,20}}?(?P<sections>{SECTIONS})(?! in `?{DOC_NAME})"
)
SECTIONS_BEFORE_DOC_RE = re.compile(rf"(?P<sections>{SECTIONS}) in `?{DOC_NAME}")
# the `run` skill's "Name"
SECTIONS_AFTER_SKILL_RE = re.compile(rf"`([a-z0-9-]+)` skill's (?P<sections>{SECTIONS})")
# Not '"Name" below means …', which defines a term.
SECTIONS_HERE_RE = re.compile(rf"(?P<sections>{SECTIONS}) (?:below|above)\b(?! means\b)")


class Checker:
    def __init__(self, root, home):
        self.root = Path(root)
        self.home = Path(home)
        self.files = set(self.git_files("--cached", "--others", "--exclude-standard"))
        self.folders = {str(parent) for file in self.files for parent in Path(file).parents}
        self.names = {}
        for file in self.files:
            self.names.setdefault(os.path.basename(file), []).append(file)
        self.skills = {
            file.split("/")[2]
            for file in self.files
            if re.fullmatch(r"\.claude/skills/[^/]+/SKILL\.md", file)
        }
        self.problems = []
        self.skipped = set()
        self.sections = {}

    def git_files(self, *args):
        listed = subprocess.run(
            ["git", "-C", self.root, "ls-files", "-z", "--deduplicate", *args],
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
        # A deleted file is listed until its removal is staged.
        return [
            name for name in os.fsdecode(listed).split("\0") if name and os.path.lexists(self.root / name)
        ]

    def docs(self):
        new = self.git_files("--others", "--exclude-standard", "--", "*/*.md")
        return sorted({*self.git_files("--cached", "--", "*.md"), *new})

    def run(self):
        for doc in self.docs():
            self.check_doc(doc, (self.root / doc).read_text(encoding="utf-8"))
        return self.problems

    def check_doc(self, doc, text):
        def report(number, message):
            if (doc, number, message) not in self.problems:
                self.problems.append((doc, number, message))

        lines = text.splitlines()
        if os.path.dirname(doc) == "lore":
            self.check_lore(lines, report)

        fence = None
        shell = False
        command = ""
        for number, line in enumerate(lines, start=1):
            marker = FENCE_RE.match(line)
            if fence:
                if marker and marker[1].startswith(fence) and not marker[2]:
                    fence = None
                elif shell:
                    command += line
                    if command.endswith("\\"):
                        command = command[:-1] + " "
                        continue
                    self.check_code(doc, command, lambda message: report(number, message))
                command = ""
                continue
            if marker:
                fence = marker[1]
                shell = marker[2] in SHELL_LANGUAGES
                continue

            for span in CODE_SPAN_RE.finditer(line):
                code = span[2].strip()
                self.check_code(doc, code, lambda message: report(number, message))
                slash_command = SLASH_COMMAND_RE.match(code)
                if slash_command and slash_command[1] != "tmp":
                    self.check_skill(slash_command[1], lambda message: report(number, message))
            for mention in SKILL_RE.finditer(line):
                for name in re.findall(r"`([^`]+)`", mention[1]):
                    self.check_skill(name, lambda message: report(number, message))
            self.check_sections(doc, line, lambda message: report(number, message))
            for link in LINK_RE.finditer(CODE_SPAN_RE.sub("", line)):
                target = unquote(link[1].split("#")[0])
                if not target or re.match(r"[a-z][a-z0-9+.-]*:", target):
                    continue
                path = os.path.normpath(os.path.join(os.path.dirname(doc), target))
                if path not in self.files and path not in self.folders:
                    report(number, f"the link's target {target} doesn't exist")

    def check_sections(self, doc, line, report):
        for pattern in (SECTIONS_AFTER_DOC_RE, SECTIONS_BEFORE_DOC_RE, SECTIONS_AFTER_SKILL_RE, SECTIONS_HERE_RE):
            for reference in pattern.finditer(line):
                if pattern is SECTIONS_HERE_RE:
                    name = os.path.basename(doc)
                    files = [self.root / doc]
                elif pattern is SECTIONS_AFTER_SKILL_RE:
                    name = f"the skill {reference[1]}"
                    # check_skill reports a missing skill.
                    folder = self.root if reference[1] in self.skills else self.home
                    file = folder / ".claude" / "skills" / reference[1] / "SKILL.md"
                    files = [file] if file.is_file() else []
                else:
                    name = reference.groups()[0 if pattern is SECTIONS_AFTER_DOC_RE else -1]
                    target = SHARED_INSTRUCTIONS if name == "CLAUDE.md" else name
                    # A missing file is reported where the docs name it in code or a link.
                    files = [] if name in OTHER_FILES else self.resolve(doc, target, lambda message: None)
                if not files:
                    continue
                for section in SECTION_RE.findall(reference["sections"]):
                    if not any(self.has_section(file, section.rstrip(".,:")) for file in files):
                        report(f'{name} has no section "{section}"')

    def has_section(self, path, section):
        if path not in self.sections:
            self.sections[path] = self.read_sections(path)
        names, items = self.sections[path]
        return section in names or any(item.startswith(section) for item in items)

    def read_sections(self, path):
        """Returns the headings, bold texts and table cells of a Markdown file, and its list items."""
        names = set()
        items = []
        fence = None
        for line in path.read_text(encoding="utf-8").splitlines():
            marker = FENCE_RE.match(line)
            if fence:
                if marker and marker[1].startswith(fence) and not marker[2]:
                    fence = None
                continue
            if marker:
                fence = marker[1]
                continue
            heading = HEADING_RE.match(line)
            if heading:
                name = heading[1].rstrip(".,:")
                # References leave out a heading's number and the explanation in parentheses at its end.
                unnumbered = re.sub(r"^\d+\. ", "", name)
                names.update((name, unnumbered, re.sub(r" \([^()]*\)$", "", unnumbered)))
            item = LIST_ITEM_RE.match(line)
            if item:
                items.append(item[1])
            names.update(bold.rstrip(".,:") for bold in BOLD_RE.findall(line))
            if line.lstrip().startswith("|"):
                names.update(cell.strip().rstrip(".,:") for cell in line.split("|"))
        return names, items

    def check_lore(self, lines, report):
        heading = None
        fields = []
        below_heading = False
        fence = None

        def end_entry():
            if heading and "Do" not in fields:
                report(heading, "the entry has no **Do:** field")

        for number, line in enumerate(lines, start=1):
            marker = FENCE_RE.match(line)
            if fence:
                if marker and marker[1].startswith(fence) and not marker[2]:
                    fence = None
                continue
            if marker:
                fence = marker[1]

            if line.startswith("## "):
                end_entry()
                heading = number
                fields = []
                below_heading = True
                length = len(line) - len("## ")
                if length > MAX_LORE_HEADING:
                    report(number, f"the heading has {length} characters, and at most {MAX_LORE_HEADING} are allowed")
                continue
            if line.startswith(("<!-- hint", "<!-- checked")):
                if not below_heading:
                    report(number, "the comment isn't directly below a '## ' heading or its other comments")
                if line.startswith("<!-- hint"):
                    self.check_hint(number, line, report)
                elif not CHECKED_RE.match(line):
                    report(number, "the comment doesn't have the form '<!-- checked: 1.6, 1.7 -->'")
                continue
            below_heading = False
            if not heading or not line.strip():
                continue

            label = LORE_LABEL_RE.match(line)
            if not label:
                if not fields:
                    report(number, "there is text before the first field")
                    fields.append(None)
                continue
            field = label[0][2:-3]
            if label[0] != f"**{field}:**" or field not in LORE_FIELDS:
                known = ", ".join(f"**{name}:**" for name in LORE_FIELDS)
                report(number, f"{label[0].lstrip('> ')} isn't a field; the fields are {known}")
                continue
            position = LORE_FIELDS.index(field)
            later = [name for name in fields if name and LORE_FIELDS.index(name) > position]
            if field in fields:
                report(number, f"**{field}:** is there twice")
            elif later:
                report(number, f"**{field}:** has to come before **{later[0]}:**")
            fields.append(field)
        end_entry()

    def check_hint(self, number, line, report):
        hint = HINT_RE.match(line)
        if not hint:
            report(number, "the hint doesn't have the form '<!-- hint cs,search: <regex> -->'")
        else:
            for kind in hint[1].split(","):
                if kind not in HINT_KINDS:
                    report(number, f"the hint kind '{kind}' doesn't exist")
            try:
                re.compile(hint[2])
            except re.error as error:
                report(number, f"the hint's regex is invalid: {error}")

    def check_skill(self, name, report):
        if name in self.skills:
            return
        personal = self.home / ".claude" / "skills"
        if name not in PERSONAL_SKILLS:
            report(f"the skill {name} is neither in .claude/skills nor in PERSONAL_SKILLS in this script")
        elif not personal.is_dir():
            self.skipped.add(f"the skill {name}")
        elif not (personal / name / "SKILL.md").exists() and not (
            self.home / ".claude" / "commands" / f"{name}.md"
        ).exists():
            report(f"the skill {name} is neither in ~/.claude/skills nor in ~/.claude/commands")

    def check_code(self, doc, code, report):
        for segment in SEPARATOR_RE.split(QUOTED_RE.sub(lambda quoted: " " * len(quoted[0]), code)):
            scripts = []
            end = 0
            for token in TOKEN_RE.finditer(segment):
                found = self.resolve(doc, token[0], lambda message: None)
                if found and token[0].endswith((".sh", ".py")):
                    self.check_options(segment[end : token.start()], scripts, report)
                    scripts = found
                    end = token.end()
            self.check_options(segment[end:], scripts, report)
        # A path can have spaces.
        if code.startswith("~/") and (self.home / code[2:]).exists():
            return
        if code.startswith("/home/") and os.path.exists(code):
            return
        for token in TOKEN_RE.finditer(code):
            self.resolve(doc, token[0], report)

    def check_options(self, arguments, scripts, report):
        if not scripts:
            return
        text = "\n".join(script.read_text(encoding="utf-8", errors="replace") for script in scripts)
        for option in OPTION_RE.findall(arguments):
            if not re.search(re.escape(option) + r"(?![\w-])", text):
                report(f"{scripts[0].name} has no option {option}")

    def resolve(self, doc, token, report):
        """Returns the files that a word of a command can mean, and reports a path that doesn't exist."""
        path = re.sub(r"(#.*|:\d+)$", "", token).rstrip(".:")
        in_skill_folder = path.startswith(SKILL_FOLDER)
        if in_skill_folder:
            path = f"{os.path.dirname(doc)}/{path.removeprefix(SKILL_FOLDER)}"
        if re.search(r"[<>*{}$…\\]|\.\.\.|://", path):
            return []
        if in_skill_folder and os.path.basename(doc) != "SKILL.md":
            report(f"Claude Code replaces {SKILL_FOLDER.rstrip('/')} only in a SKILL.md")
            return []
        path = path.removeprefix(CANONICAL_PARENT + "rimworld-utils/")
        if path.startswith(CANONICAL_PARENT):
            path = "../" + path.removeprefix(CANONICAL_PARENT)

        if path.startswith("~/"):
            return self.resolve_outside(self.home, path[2:], path, report)
        if path.startswith("/home/"):
            return self.resolve_outside(Path("/home"), path[len("/home/") :], path, report)

        folder = os.path.dirname(doc)
        beside = os.path.normpath(os.path.join(folder, path))
        if path.startswith("../") and beside not in self.files and beside not in self.folders:
            # A symlink in a mod's subfolder has more than one "../" in its target.
            if not re.match(r"(\.\./)+rimworld-utils/", path):
                return self.resolve_outside(self.root.parent, path[3:], path, report)
        path = re.sub(r"^(\.\./)*rimworld-utils/(?=.)", "./", path)
        if "/" not in path:
            if not path.endswith((".md", ".py", ".sh")) or path.startswith("."):
                return []
            if path not in self.names and path not in OTHER_FILES:
                report(f"there is no file named {path}")
            return [self.root / file for file in self.names.get(path, [])]

        for candidate in (os.path.normpath(path), beside):
            if candidate in self.files:
                return [self.root / candidate]
            if candidate in self.folders:
                return []
        first = path.split("/")[0]
        if first in MOD_FOLDERS:
            return []
        if first == "." or first in self.folders or os.path.join(folder, first) in self.folders:
            report(f"{path.removeprefix('./')} doesn't exist")
        return []

    def resolve_outside(self, base, path, shown, report):
        target = base / path
        if target.is_file():
            return [target]
        if not (base / path.split("/")[0]).is_dir():
            self.skipped.add(shown)
        elif not target.exists():
            report(f"{shown} doesn't exist")
        return []


def main(args):
    if args:
        print(__doc__.strip(), file=sys.stderr)
        return 0 if args[0] in ("-h", "--help") else 2

    try:
        checker = Checker(Path(__file__).resolve().parent.parent, Path.home())
        problems = checker.run()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    for file, number, message in problems:
        print(f"{file}:{number}: {message}")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::error file={file},line={number},title=Agent docs::{message}")
    if checker.skipped:
        print(f"Skipped {len(checker.skipped)} that aren't on this machine: {', '.join(sorted(checker.skipped))}")
    if not problems:
        print("No problems found")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
