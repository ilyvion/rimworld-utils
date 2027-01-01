#!/usr/bin/env python3
"""Moves entries of a report (OPPORTUNITIES.md, BUGS.md, ...) to the reports of the mods they are about.

  move_entries.py candidates FILE
      List the open entries that are likely about other mods, and those that only name one in their text.
      Deferred entries (⌚) are only counted.
  move_entries.py mods
      List the mods, with their name, supported versions and reports.
  move_entries.py search REGEX... [--state open|all]
      List the entries of all mods' reports that match any REGEX (case-insensitive), with the first match.
      The open ones include the deferred ones.
  move_entries.py apply FILE PLAN [--to NAME] [--write] [--create]
      Do what PLAN says with the entries of FILE. Without --write, only check it, and show the result.
      --to is the file name of the mods' reports, if it isn't that of FILE.
      --create creates the report of a mod that has none.
  move_entries.py format
      Print how to write a plan.

The mods are the folders next to rimworld-utils that have an About/About.xml. An entry goes to the file of
the same name as FILE in its mod, or the one that --to names, and a part that stays goes to FILE. apply
works on copies, and replaces the reports only when everything has succeeded. It writes the drafted entries
to PLAN's folder, in <plan>-drafts/, and with --write the old reports to <plan>-backup/.

The parser and the editing are those of ~/.claude/scripts/report/report.py, which this needs. A report that isn't
in its format is refused: search and mods name it as an error and go on with the others.

Exit codes: 0 success; 1 a problem with the plan or a report (no report is changed); 2 usage error,
unreadable file or missing parser.
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from xml.etree import ElementTree

REPORT_FOLDER = Path("~/.claude/scripts/report").expanduser()
sys.path.insert(0, str(REPORT_FOLDER))
try:
    import reportlib as lib
except ImportError:
    print(f"error: {REPORT_FOLDER}/reportlib.py is missing (it is in the dot-claude repository)", file=sys.stderr)
    sys.exit(2)

# .claude/skills/move-to-mods/ in rimworld-utils, which is next to the mods
ROOT = Path(__file__).resolve().parents[4]
UTILS = "rimworld-utils"

# What else the reports call a mod, besides its folder's name and the name in its About.xml
OTHER_NAMES = {"ilyvion.Laboratory": ["Laboratory"]}
SEVERAL_MODS_RE = re.compile(
    r"\b(?:sibling|other|each|every|all|no|own|the|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d+)"
    r" (?:(?:of )?the |sibling |other )*mods?\b(?!-)",
    re.IGNORECASE,
)
PLACEHOLDER_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
ID_RE = re.compile(r"\b[A-Z][A-Z0-9]*-\d+\b")

FORMAT = """A plan is a TOML file. Use literal strings ('...' or '''...'''), in which backslashes and quotes need no escaping.

# One table for each entry to write. The same entry can go to several mods.
[[entry]]
from = ["OPP-012"]                  # the entries of FILE that it comes from
mods = ["PowerDiode", "TaskList"]   # folder names; rimworld-utils, or FILE's own, for a part that stays there
heading = '[tests] No smoke run on RimWorld {{versions}} yet'
body = '''
- **Impact:** medium
- **Effort:** S
- **Description:** This mod supports {{versions}}.{{extra}}
- **Suggestion:** Run `scripts/smoke.sh`.
'''
name = "smoke"                      # optional: {{id:smoke}} in another entry for the same mod becomes its ID
note = "with its project file"      # optional: said in parentheses after the ID in FILE

# Optional: texts that differ per mod. "default" is for the mods that aren't named. {{mod}} is always the
# mod's folder name.
[entry.vars.versions]
PowerDiode = "1.4 and 1.5"
default = "1.5"
[entry.vars.extra]
TaskList = " Its build fails on 1.5."
default = ""

# Mods that have an open or deferred entry for it already. Nothing is written to them.
[[covered]]
from = ["OPP-012"]
mods = { TacticsMode = "OPP-034" }
note = "with the other checks"      # optional

# Optional: a sentence to add to an entry's Left field in FILE, such as why a mod got no entry.
[left]
OPP-012 = "HotSwap has no tests."

Each entry named in "from" or [left] gets a Left field that names where its parts went, and is marked done.
`report.py format <type>` prints the fields that an entry needs.
"""


def fail(*messages):
    raise lib.ReportError(*messages)


# --- The mods and their reports ------------------------------------------------------------------------


class Mod:
    def __init__(self, folder):
        self.folder = folder
        self.id = folder.name
        self.name, self.versions = "", []
        try:
            about = ElementTree.parse(folder / "About/About.xml").getroot()
        except (OSError, ElementTree.ParseError):
            pass
        else:
            self.name = (about.findtext("name") or "").strip()
            self.versions = sorted(v.text.strip() for v in about.findall("supportedVersions/li") if v.text)

    def pattern(self):
        names = [n for n in (self.id, self.name, *OTHER_NAMES.get(self.id, [])) if n]
        return re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, names))})(?!\w)")

    def reports(self):
        return [lib.Document.read(path) for path in lib.discover(self.folder)[0]]


def find_mods(root):
    return [Mod(f) for f in sorted(root.iterdir(), key=lambda f: f.name.lower()) if (f / "About/About.xml").is_file()]


def plural(count, singular, several):
    return f"{count} {singular if count == 1 else several}"


def cmd_mods(args):
    types, errors = lib.Types(), []
    for mod in find_mods(args.root):
        reports = []
        for doc in mod.reports():
            count = f"{sum(e.state == 'open' for e in doc.entries)} open"
            if refused := lib.format_errors(doc, types):
                errors += refused
                count = "not in the report format"
            reports.append(f"{Path(doc.path).name} ({count})")
        name = f" '{mod.name}'" if mod.name != mod.id else ""
        print(f"{mod.id}{name}: {', '.join(mod.versions) or 'no versions'}; {', '.join(reports) or 'no reports'}")
    return finish(errors)


def finish(errors):
    for message in errors:
        print(f"error: {message}", file=sys.stderr)
    return 1 if errors else 0


# --- candidates, search --------------------------------------------------------------------------------


def field_of(doc, entry, types, name):
    rules = types.rules(doc.type_name(types) or "generic", types.category(entry.category))
    return doc.body(entry, rules).get(name) or ""


def cmd_candidates(args):
    types = lib.Types()
    doc = lib.read_report(args.file, types)
    own = Path(args.file).resolve().parent.name
    patterns = {mod.id: mod.pattern() for mod in find_mods(args.root) if mod.id != own}
    likely, named, general, rest = [], [], [], 0
    for entry in doc.entries:
        if entry.state != "open":
            continue
        text = "\n".join(doc.lines[entry.start : entry.end])
        mods = [mod for mod, pattern in patterns.items() if pattern.search(text)]
        several = bool(SEVERAL_MODS_RE.search(text))
        if not mods and not several:
            rest += 1
            continue
        subject = f"{entry.title}\n{field_of(doc, entry, types, 'File')}"
        about = SEVERAL_MODS_RE.search(subject) or any(patterns[mod].search(subject) for mod in mods)
        line = f"  {entry.id} {entry.title[:140]}\n      {', '.join([*mods, *(['several mods'] if several else [])])}"
        if about or mods:
            (likely if about else named).append(line)
        else:
            general.append(entry.id)
    print(f"Title or File field names a mod ({len(likely)}):", *likely, sep="\n")
    print(f"Only the text does ({len(named)}):", *named, sep="\n")
    print(f"Only the text does, and only of mods in general ({len(general)}): {', '.join(general)}")
    print(f"No mod named: {plural(rest, 'open entry', 'open entries')}")
    if deferred := [e.id for e in doc.entries if e.state == "deferred"]:
        print(f"Deferred, so not looked at ({len(deferred)}): {', '.join(deferred)}")
    return 0


def cmd_search(args):
    try:
        pattern = re.compile("|".join(f"(?:{r})" for r in args.regex), re.IGNORECASE)
    except re.error as error:
        print(f"error: not a regular expression: {error}", file=sys.stderr)
        return 2
    types, total, errors = lib.Types(), 0, []
    for mod in find_mods(args.root):
        for doc in mod.reports():
            if refused := lib.format_errors(doc, types):
                errors += refused
                continue
            for entry in doc.entries:
                if args.state != "all" and not entry.unfinished:
                    continue
                text = "\n".join(doc.lines[entry.start : entry.end])
                match = pattern.search(text)
                if not match:
                    continue
                total += 1
                state = f" ({entry.state})" if args.state == "all" or entry.state == "deferred" else ""
                print(f"{mod.id}/{Path(doc.path).name} {entry.id}{state}: {entry.title[:120]}")
                if match.start() >= len(doc.lines[entry.start]):
                    print(f"      {lib.excerpt(text, match)}")
    print(plural(total, "entry", "entries"))
    return finish(errors)


# --- apply ---------------------------------------------------------------------------------------------


def as_list(value):
    return [value] if isinstance(value, str) else value


def read_plan(path):
    try:
        with open(path, "rb") as f:
            plan = tomllib.load(f)
    except OSError as error:
        fail(f"{path}: {error.strerror}")
    except (tomllib.TOMLDecodeError, UnicodeError) as error:
        fail(f"{path}: {error}")
    problems = [f"unknown table [{key}]" for key in plan if key not in ("entry", "covered", "left")]
    shapes = {
        "entry": ({"from": list, "mods": list, "heading": str, "body": str}, {"name": str, "note": str, "vars": dict}),
        "covered": ({"from": list, "mods": dict}, {"note": str}),
    }
    for table, (required, optional) in shapes.items():
        items = plan.setdefault(table, [])
        if not isinstance(items, list):
            problems.append(f"write [[{table}]], not [{table}]")
            continue
        for number, item in enumerate(items, 1):
            item["from"] = as_list(item.get("from"))
            if table == "entry":
                item["mods"] = as_list(item.get("mods"))
            for key in item:
                if key not in required and key not in optional:
                    problems.append(f"{table} {number} has an unknown key '{key}'")
            for key, kind in {**required, **optional}.items():
                value = item.get(key)
                if key in required and not value:
                    problems.append(f"{table} {number} has no {key}")
                elif value is not None and not isinstance(value, kind):
                    problems.append(f"{table} {number}: {key} has the wrong type")
            if not isinstance(item.get("vars", {}), dict) or any(
                not isinstance(texts, dict) or not all(isinstance(t, str) for t in texts.values())
                for texts in item.get("vars", {}).values()
            ):
                problems.append(f"{table} {number}: each table in vars needs a text per mod")
    left = plan.setdefault("left", {})
    if not isinstance(left, dict) or not all(isinstance(text, str) for text in left.values()):
        problems.append("[left] needs a text per entry")
    if problems:
        fail(*(f"{path}: {p}" for p in problems))
    return plan


def draft_entries(plan):
    """({mod: [(item, text)]}, problems), with the placeholders replaced; an entry's place gives its NEW number."""
    per_mod, problems = {}, []
    for item in plan["entry"]:
        for mod in item["mods"]:
            per_mod.setdefault(mod, []).append(item)
        for name, texts in item.get("vars", {}).items():
            for mod in texts:
                if mod != "default" and mod not in item["mods"]:
                    problems.append(f"'{item['heading']}': vars.{name} names {mod}, which isn't in its mods")
    drafts = {}
    for mod, items in per_mod.items():
        if any(items.count(item) > 1 for item in items):
            problems.append(f"an entry names {mod} twice")
        numbers = {item["name"]: n for n, item in enumerate(items, 1) if "name" in item}
        for number, item in enumerate(items, 1):

            def resolve(match, item=item):
                key = match[1]
                if key == "mod":
                    return mod
                if key.startswith("id:"):
                    if key[3:] in numbers:
                        return f"NEW-{numbers[key[3:]]}"
                else:
                    texts = item.get("vars", {}).get(key, {})
                    if mod in texts or "default" in texts:
                        return texts.get(mod, texts.get("default"))
                problems.append(f"'{item['heading']}': {{{{{key}}}}} has no value for {mod}")
                return match[0]

            text = f"{item['heading']}\n\n{item['body'].strip()}"
            if re.search(r"\bNEW-\d+\b", text):
                problems.append(f"'{item['heading']}': write {{{{id:<name>}}}} in place of NEW-n")
            text = PLACEHOLDER_RE.sub(resolve, text)
            if "note" in item:
                item.setdefault("notes", {})[mod] = PLACEHOLDER_RE.sub(resolve, item["note"])
            drafts.setdefault(mod, []).append((item, f"### NEW-{number} {text}"))
    return drafts, list(dict.fromkeys(problems))


def join(parts):
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def left_text(places, extra, file_name, own):
    """places: [(mod, ID, note)]"""

    def named(entry_id, note, where=""):
        return f"{entry_id}{where}" + (f" ({note})" if note else "")

    places = list(dict.fromkeys(places))
    sentences = []
    elsewhere = sorted((p for p in places if p[0] != own), key=lambda p: p[0].lower())
    mods = {mod for mod, _, _ in elsewhere}
    if len(mods) == 1:
        ids = join([named(entry_id, note) for _, entry_id, note in elsewhere])
        sentences.append(f"In {elsewhere[0][0]}'s own `{file_name}`: {ids}.")
    elif mods:
        ids = join([named(entry_id, note, f" in {mod}") for mod, entry_id, note in elsewhere])
        sentences.append(f"In the mods' own `{file_name}`: {ids}.")
    here = [named(entry_id, note) for mod, entry_id, note in places if mod == own]
    if here:
        sentences.append(f"In this file: {join(here)}.")
    return " ".join([*sentences, *([extra.strip()] if extra else [])])


def run_report(*args, text=None):
    result = subprocess.run(
        [sys.executable, REPORT_FOLDER / "report.py", *args], input=text, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        fail(*(line.removeprefix("error: ") for line in result.stderr.splitlines() if line != "nothing changed"))
    return result.stdout


def cmd_apply(args):
    source, plan = Path(args.file).resolve(), read_plan(args.plan)
    own, file_name = source.parent.name, args.to or source.name
    if Path(file_name).name != file_name:
        fail(f"--to needs a file name without a folder, not '{file_name}'")
    folders = {mod.id: mod.folder for mod in find_mods(args.root)}
    folders |= {UTILS: args.root / UTILS, own: source.parent}
    types = lib.Types()
    source_doc = lib.read_report(source, types)
    drafts, problems = draft_entries(plan)

    # Everything that can be wrong with the plan
    moved = [i for item in (*plan["entry"], *plan["covered"]) for i in item["from"]]
    entries, errors = source_doc.find(list(dict.fromkeys([*moved, *plan["left"]])))
    problems += [f"{source}: {e}" for e in errors]
    problems += [f"{source}: {e.id} is already {e.state}" for e in entries if not e.unfinished]
    problems += [f"{source}: {e.id} is deferred; only open entries move" for e in entries if e.state == "deferred"]
    named_mods = {*drafts, *(mod for item in plan["covered"] for mod in item["mods"])}
    problems += [f"{mod} isn't a mod next to {UTILS}" for mod in sorted(named_mods - folders.keys())]
    targets = {mod: source if mod == own else folders[mod] / file_name for mod in named_mods & folders.keys()}
    docs = {mod: lib.read_report(path, types) for mod, path in targets.items() if path.exists()}
    for mod in sorted(targets.keys() - docs.keys()):
        if mod in drafts and not args.create:
            problems.append(f"{mod} has no {file_name}; --create makes one")
    # A new report has the type of the source's project's own report of that name
    model = source.with_name(file_name)
    new_type = (lib.Document.read(model).type_name(types) or "generic") if model.exists() else None
    if args.create and not new_type:
        problems += [
            f"{mod} has no {file_name}, and there is none next to {source.name} to take its type from; create it with "
            "report.py add"
            for mod in sorted(drafts.keys() & targets.keys() - docs.keys())
        ]
    for item in plan["covered"]:
        for mod, entry_id in item["mods"].items():
            if mod not in targets:
                continue
            found, errors = docs[mod].find([entry_id]) if mod in docs else ([], [f"there is no {file_name}"])
            problems += [f"{mod}: {e}" for e in errors]
            problems += [f"{mod}: {e.id} is {e.state}, so it doesn't cover anything" for e in found if not e.unfinished]
    for mod, texts in drafts.items():
        titles = {e.title.casefold(): e.id for e in docs[mod].entries if e.unfinished} if mod in docs else {}
        for entry in lib.Document("\n\n".join(text for _, text in texts)).entries:
            if entry.title.casefold() in titles:
                problems.append(f"{mod}: {titles[entry.title.casefold()]} already has the title '{entry.title}'")
    if problems:
        fail(*problems)

    plan_path = Path(args.plan)
    draft_folder = plan_path.with_name(f"{plan_path.stem}-drafts")
    draft_folder.mkdir(exist_ok=True)
    for old in draft_folder.glob("*.md"):
        old.unlink()

    with tempfile.TemporaryDirectory() as temp:
        copies = {mod: Path(temp) / f"{mod}.md" for mod in {*drafts, own}}
        for mod, copy in copies.items():
            path = source if mod == own else targets[mod]
            if path.exists():
                shutil.copyfile(path, copy)

        ids = {}
        for mod, texts in drafts.items():
            draft = draft_folder / f"{mod}.md"
            type_name = (docs[mod].type_name(types) or "generic") if mod in docs else new_type
            sections = {}
            for _, text in texts:
                category = types.category(lib.Document(text).entries[0].category)
                rules = types.rules(type_name, category)
                sections.setdefault(rules.section, []).append(text)
            draft.write_text("\n\n".join(f"## {s}\n\n" + "\n\n".join(t) for s, t in sections.items()) + "\n")
            new_file = [] if copies[mod].exists() else ["--type", type_name]
            try:
                out = run_report("add", copies[mod], draft, *new_file)
            except lib.ReportError as error:
                fail(*(f"{mod}: {message}" for message in error.args))
            ids[mod] = dict(re.findall(r"^  (NEW-\d+) -> (\S+):", out, re.MULTILINE))

        places = {e.key: [] for e in entries}
        for mod, texts in drafts.items():
            for number, (item, _) in enumerate(texts, 1):
                for entry_id in item["from"]:
                    place = (mod, ids[mod][f"NEW-{number}"], item.get("notes", {}).get(mod, ""))
                    places[lib.id_key(entry_id)].append(place)
        for item in plan["covered"]:
            for mod, entry_id in item["mods"].items():
                for from_id in item["from"]:
                    places[lib.id_key(from_id)].append((mod, entry_id, item.get("note", "")))
        extra = {lib.id_key(entry_id): text for entry_id, text in plan["left"].items()}
        print("In the mods:")
        for mod in sorted(drafts, key=str.lower):
            for entry in lib.Document.read(copies[mod]).entries:
                if entry.id in ids[mod].values():
                    print(f"  {mod} {entry.id}: {entry.title}")
        print(f"\nMarked done in {source}:")
        for entry in entries:
            left = left_text(places[entry.key], extra.get(entry.key), file_name, own)
            run_report("edit", copies[own], entry.id, "--field", "Left", "--append", text=left)
            print(f"  {entry.id}: {left}")
        run_report("mark", copies[own], *(e.id for e in entries), "--done")

        print_notices(source_doc, entries, drafts, copies, folders, ids, own)

        if args.write:
            backup_folder = plan_path.with_name(f"{plan_path.stem}-backup")
            backup_folder.mkdir(exist_ok=True)
            read = {**docs, own: source_doc}
            for mod in copies:
                path = source if mod == own else targets[mod]
                now = lib.Document.read(path).text if path.exists() else None
                if now != (read[mod].text if mod in read else None):
                    fail(f"{path} was changed in the meantime; run this again")
            for mod, copy in copies.items():
                path = source if mod == own else targets[mod]
                if path.exists():
                    shutil.copyfile(path, backup_folder / f"{mod}.md")
                lib.Document.read(copy).write(path)
            print(f"\nWrote {plural(len(copies), 'report', 'reports')}. The old ones are in {backup_folder}.")
        else:
            print(f"\nNothing written yet. The new entries are in {draft_folder}; --write adds them.")
    return 0


def print_notices(source_doc, moved, drafts, copies, folders, ids, own):
    """What the plan's writer has to look at: things that may be wrong, but that only a reader can judge."""
    notices = []
    for mod in sorted(drafts, key=str.lower):
        doc = lib.Document.read(copies[mod])
        for entry in doc.entries:
            if entry.id not in ids[mod].values():
                continue
            text = "\n".join(doc.lines[entry.start + 1 : entry.end])
            for link in lib.broken_links(text, folders[mod]):
                notices.append(f"{mod} {entry.id} links to {link}, which doesn't exist there")
            prefixes = {e.key[0] for e in (*doc.entries, *source_doc.entries)}
            for mention in dict.fromkeys(ID_RE.findall(text)):
                if mod == own or mention.partition("-")[0] not in prefixes:
                    continue
                found, _ = doc.find([mention])
                there = f"'{found[0].title}'" if found else "nothing"
                notices.append(f"{mod} {entry.id} mentions {mention}, which is {there} in that report")
    if notices:
        print("\nCheck in the new entries:", *(f"  {n}" for n in notices), sep="\n")

    moved_keys = {e.key: e.id for e in moved}
    inside = {i: e for e in source_doc.entries for i in range(e.start, e.end)}
    mentions = []
    for i, line in enumerate(source_doc.lines):
        entry = inside.get(i)
        if entry and (not entry.unfinished or entry.key in moved_keys):
            continue
        for mention in dict.fromkeys(ID_RE.findall(line)):
            if lib.id_key(mention) in moved_keys:
                where = entry.id if entry else f"'{section_at(source_doc, i)}'"
                mentions.append(f"{where} mentions {moved_keys[lib.id_key(mention)]}")
    if mentions:
        print("\nStill open in this file, and to be reworded where needed:", sep="\n")
        print(*(f"  {m}" for m in dict.fromkeys(mentions)), sep="\n")


def section_at(doc, line):
    return next((h.title for h in reversed(doc.headings) if h.level <= 2 and h.line <= line), "introduction")


# --- Command line --------------------------------------------------------------------------------------


def cmd_format(args):
    print(FORMAT, end="")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)  # for the tests
    commands = parser.add_subparsers(dest="command", required=True)
    candidates = commands.add_parser("candidates")
    candidates.add_argument("file")
    candidates.set_defaults(run=cmd_candidates)
    commands.add_parser("mods").set_defaults(run=cmd_mods)
    search = commands.add_parser("search")
    search.add_argument("regex", nargs="+")
    search.add_argument("--state", default="open", choices=["open", "all"])
    search.set_defaults(run=cmd_search)
    apply = commands.add_parser("apply")
    apply.add_argument("file")
    apply.add_argument("plan")
    apply.add_argument("--to", metavar="NAME")
    apply.add_argument("--write", action="store_true")
    apply.add_argument("--create", action="store_true")
    apply.set_defaults(run=cmd_apply)
    commands.add_parser("format").set_defaults(run=cmd_format)
    args = parser.parse_args()
    try:
        return args.run(args)
    except lib.ReportError as error:
        for message in error.args:
            print(f"error: {message}", file=sys.stderr)
        if args.command == "apply":
            print("no report was changed", file=sys.stderr)
        return 2 if isinstance(error.__cause__, (OSError, UnicodeError)) else 1


if __name__ == "__main__":
    sys.exit(main())
