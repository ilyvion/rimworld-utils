#!/usr/bin/env python3
"""Chooses the in-game tests that cover what has changed in a mod, for run_tests.sh --changed.

Usage: changed_tests.py MOD [--since COMMIT] [--filter EXPR] [--mods-config FILE]

  MOD                 The mod's folder.
  --since COMMIT      Compare the working tree with this commit instead of HEAD.
  --filter EXPR       A DevTools filter expression for tests to run as well. Also says which of the fixtures that it
                      names with "class ==" nothing connects to the changes.
  --mods-config FILE  The ModsConfig.xml of the launch. Fixtures that need a mod which isn't active in it are left out
                      of the filter, and listed with the test plans that run them.

Prints each change with the fixtures chosen for it, what it isn't sure about, the changes that it found no test for,
and in the last line, after "Filter: ", the filter expression. It reads only source text: no build, no game.

How a change leads to fixtures:

- C#: the members that differ from the commit, comments and layout aside. A fixture covers a member if it names it,
  or another member of the same type that uses it, and also names the type, or no other type has a member of that
  name. What the members of helper classes that a fixture uses name counts as named by the fixture. If no fixture
  does, those that cover code which uses the member are chosen, up to MAX_STEPS away, else those that name the type,
  else those whose helpers name it while they are set up or cleaned up.
- ExposeData: also the fixtures that name the type and something with "Scribe" in its name.
- A Harmony patch: also the fixtures that name the patched method.
- Defs and other XML: the fixtures that name the def, or a type that it names. Translations: the fixtures that name
  the key. A key whose text alone changed needs no test.
- A fixture that changed is chosen itself.

Names are compared without knowing their types, so a fixture can be chosen for an unrelated member with the same name.
What a test reaches only through the running game can't be seen, which is why the output says what is unsure.

Exit codes: 0 there is a filter, 2 usage error, or the changes can't be read, 3 there is no filter, since no fixture
was chosen or all that were are left out.
"""

import argparse
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from csharp_code import skip_trivia_or_literal

MAX_STEPS = 4
MAX_NAMES = 12
TYPE_KEYWORDS = {"class", "struct", "interface", "enum", "record"}
# The words that can stand before a member's name without being it: modifiers, built-in types, and "this" and "operator".
KEYWORDS = frozenset(
    "abstract async bool byte char const decimal delegate double event explicit extern fixed float implicit int internal"
    " long new object operator override partial private protected public readonly ref required sbyte sealed short static"
    " string this uint ulong unsafe ushort virtual void volatile".split()
)
NAME = re.compile(r"@?[^\W\d]\w*")
TOKEN = re.compile(r"\s+|@?[^\W\d]\w*|\d\w*(?:\.\d\w*)?|=>|.", re.S)
# A literal that can be the name of something: a def, a member, or a type with its namespace.
NAME_LITERAL = re.compile(r"[\w.+:/]+")
WORD = re.compile(r"[^\W\d]\w*")
CLOSING = {"(": ")", "[": "]", "{": "}"}
# Files that the game doesn't load.
NOT_LOADED = re.compile(
    r"(^|/)(\.[^/]+|obj|bin|Docs|TestPlans)/|\.(md|orig|sln|slnx|code-workspace)$"
    r"|(^|/)(SteamDescription\.txt|LICENSE[^/]*|\.[^/]+)$"
)
FILTER_CLASS = re.compile(r"\bclass\s*==?\s*\"?([\w.+]+)", re.I)
GATE = re.compile(r"LoadIf(Mods|AnyMods|Royalty|Ideology|Biotech|Anomaly|Odyssey)Active(Attribute)?")


class UnreadableError(Exception):
    """The changes can't be read."""


class Member(NamedTuple):
    name: str
    tokens: tuple
    names: frozenset
    is_override: bool


class CsType:
    """A type's parts in one or more files."""

    def __init__(self, name):
        self.name = name
        self.headers = []
        self.members = defaultdict(list)
        self.names = set()
        self.files = set()

    @property
    def header(self):
        return [token for header in self.headers for token in header]

    def header_names(self):
        return names_in(self.header)

    def is_patch(self):
        return any(t.startswith("HarmonyPatch") for t in self.header) or any(
            t in ("HarmonyPatch", "HarmonyPrefix", "HarmonyPostfix", "HarmonyTranspiler", "HarmonyFinalizer")
            for members in self.members.values()
            for member in members
            for t in member.tokens
        )


def tokenize(text):
    """The text's tokens without spaces and comments. Literals and preprocessor lines are one token each."""
    tokens, i = [], 0
    while i < len(text):
        if text[i] in "/#'\"$@" and (end := skip_trivia_or_literal(text, i)) is not None:
            if text[i] != "/":
                tokens.append(text[i:end].strip())
            i = end
            continue
        match = TOKEN.match(text, i)
        i = match.end()
        if not match[0].isspace() and match[0] != "\ufeff":
            tokens.append(match[0])
    return tokens


def names_in(tokens):
    """The names in the tokens, including those in interpolated strings and in strings that are only a name, which
    also count as a whole."""
    names = set()
    for token in tokens:
        if NAME.fullmatch(token):
            names.add(token.lstrip("@"))
        elif '"' in token and token[0] in '$@"':
            content = token.strip('$@"')
            if "$" in token[:3] or NAME_LITERAL.fullmatch(content):
                names.update(WORD.findall(content))
                names.add(content)
    return names


def skip_brackets(tokens, i):
    """i at an opening bracket; returns the index after the one that closes it."""
    depth = 0
    while i < len(tokens):
        if tokens[i] in CLOSING:
            depth += 1
        elif tokens[i] in CLOSING.values():
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return i


def type_name_index(tokens, i):
    """The index of the name of the type whose keyword is at i, or None if none is declared there."""
    if tokens[i] not in TYPE_KEYWORDS or (i and tokens[i - 1] in (":", ",", ".")):
        return None
    i += 1
    if i < len(tokens) and tokens[i - 1] == "record" and tokens[i] in ("class", "struct"):
        i += 1
    if i + 1 >= len(tokens) or not NAME.fullmatch(tokens[i]) or tokens[i + 1] not in "<({:;":
        return None
    return i


def split_members(tokens):
    """Splits a type's body into the tokens of each member."""
    members, start, i = [], 0, 0
    while i < len(tokens):
        token = tokens[i]
        if token.startswith("#"):
            # Counts as part of the member after it, or of none at the end.
            i += 1
            continue
        if token in CLOSING:
            i = skip_brackets(tokens, i)
            if token != "{" or (i < len(tokens) and tokens[i] in ("=", ";", ",", ")", ".")):
                continue
        else:
            i += 1
            if token != ";":
                continue
        members.append(tokens[start:i])
        start = i
    if start < len(tokens):
        members.append(tokens[start:])
    return members


def skip_type_arguments(tokens, i):
    """i at a "<"; returns the index after the ">" that closes it, or i + 1 if it is an operator."""
    start, depth = i, 0
    while i < len(tokens):
        token = tokens[i]
        if token == "<":
            depth += 1
        elif token == ">":
            depth -= 1
            if depth == 0:
                return i + 1
        elif token in ("(", "["):
            i = skip_brackets(tokens, i)
            continue
        elif token not in (",", ".", "?", ":", "*") and not NAME.fullmatch(token):
            break
        i += 1
    return start + 1


def further_fields(tokens, i):
    """The names of the fields after the first in a declaration of several. i is after the first one's name."""
    names = []
    while i < len(tokens):
        if tokens[i] in CLOSING:
            i = skip_brackets(tokens, i)
        elif tokens[i] == "<":
            i = skip_type_arguments(tokens, i)
        else:
            if tokens[i] == "," and i + 1 < len(tokens) and NAME.fullmatch(tokens[i + 1]):
                names.append(tokens[i + 1].lstrip("@"))
            i += 1
    return names


def members_of(tokens, type_name, is_enum):
    """Describes the member of the type with these tokens, or each field of a declaration of several. An indexer or
    operator gets the type's name, like a constructor."""
    i = 0
    while i < len(tokens) and (tokens[i] == "[" or tokens[i].startswith("#")):
        i = skip_brackets(tokens, i) if tokens[i] == "[" else i + 1
    name, depth = "", 0
    before = set()
    while i < len(tokens) and not is_enum:
        token = tokens[i]
        if token == "<":
            depth += 1
        elif token == ">":
            depth -= 1
        elif depth == 0 and token == "(" and (not name or name in KEYWORDS):
            i = skip_brackets(tokens, i)  # A tuple, with the name after it.
            continue
        elif depth == 0 and token in ("(", "{", "=", "=>", ";", "[", ","):
            if token == "[" and tokens[i + 1:i + 2] in (["]"], [","]):
                i = skip_brackets(tokens, i)
                continue
            break
        elif depth == 0 and NAME.fullmatch(token):
            before.add(name)
            name = token
            if name == "operator":
                break  # What follows is a symbol, or the type that it converts to.
        i += 1
    names = [type_name if name in KEYWORDS else name.lstrip("@")]
    if name not in KEYWORDS and i < len(tokens) and tokens[i] in ("=", ",", "["):
        names += further_fields(tokens, i)
    used = frozenset(names_in(tokens))
    return [Member(name, tuple(tokens), used, "override" in before) for name in names]


def parse(text, file="", types=None):
    """Adds the types in the text of a C# file to types. Returns them, and the tokens outside them."""
    types = {} if types is None else types
    outside = parse_scope(tokenize(text), file, types)
    return types, outside


def parse_scope(tokens, file, types):
    """Adds the types declared in the tokens, and those nested in them, to types. Returns the other tokens."""
    rest, i = [], 0
    while i < len(tokens):
        name_index = type_name_index(tokens, i)
        if name_index is None:
            rest.append(tokens[i])
            i += 1
            continue
        end = name_index
        while end < len(tokens) and tokens[end] not in ("{", ";"):
            end = skip_brackets(tokens, end) if tokens[end] in CLOSING else end + 1
        close = skip_brackets(tokens, end) if tokens[end:end + 1] == ["{"] else end + 1
        # The attributes and modifiers before the keyword.
        start = len(rest)
        while start and rest[start - 1] not in ("{", "}", ";") and not rest[start - 1].startswith("#"):
            start -= 1
        while rest[start:start + 2] in (["[", "assembly"], ["[", "module"]):
            start = skip_brackets(rest, start)
        name = tokens[name_index].lstrip("@")
        found = types.setdefault(name, CsType(name))
        found.files.add(file)
        header = [*rest[start:], *tokens[i:end]]
        del rest[start:]
        found.headers.append(header)
        body = tokens[end + 1:close - 1]
        found.names |= names_in(header) | names_in(body)
        is_enum = tokens[i] == "enum"
        own = body if is_enum else parse_scope(body, file, types)
        for member_tokens in [own] if is_enum else split_members(own):
            for member in members_of(member_tokens, name, is_enum):
                found.members[member.name].append(member)
        i = close
    return rest


def strip_usings(tokens):
    """The tokens of a file outside its types, without using directives and namespaces."""
    kept, statement = [], []
    for token in tokens:
        if token.startswith("#"):
            continue
        statement.append(token)
        if token in (";", "{", "}"):
            if token != "}" and statement[0] not in ("using", "global", "namespace", "extern", ";"):
                kept += statement
            statement = []
    return kept + statement


class Mod:
    """The mod's sources in the working tree."""

    def __init__(self, root):
        self.root = root
        self.types = {}
        self.fixtures = {}
        unit_types = {}
        for file in git(root, "ls-files", "-z", "-co", "--exclude-standard", "--", "*.cs").split("\0"):
            path = root / file
            if not file or not path.is_file():
                continue
            project = project_of(file)
            is_unit = project.endswith(".UnitTests")
            parse(path.read_text(encoding="utf-8-sig", errors="replace"), file, unit_types if is_unit else self.types)
        for name, found in self.types.items():
            header = found.header
            if "TestFixture" in header and not {"abstract", "static"} & set(header):
                self.fixtures[name] = found
        self.unit_tests = {
            name: found
            for name, found in unit_types.items()
            if {"Fact", "Theory"} & found.names
        }
        # The types of the test projects that aren't fixtures, such as scenes.
        self.helpers = {
            name for name, found in self.types.items()
            if name not in self.fixtures and all(project_of(f).endswith(".Tests") for f in found.files)
        }
        self.owners = defaultdict(set)
        for name, found in self.types.items():
            if name in self.fixtures:
                continue
            for member, parts in found.members.items():
                if member and not any(part.is_override for part in parts):
                    self.owners[member].add(name)
        self.users = defaultdict(list)
        for name, found in self.types.items():
            if name in self.fixtures:
                continue
            for member, parts in found.members.items():
                for used in frozenset().union(*(part.names for part in parts)):
                    self.users[used].append((name, member))
            for used in found.header_names():
                self.users[used].append((name, None))
        self.fixture_names = {name: self.reach(found) for name, found in self.fixtures.items()}
        # With what every test that uses the same helper does.
        self.fixture_names_with_setup = {name: self.reach(found, True) for name, found in self.fixtures.items()}
        self.unit_names = {name: found.names for name, found in self.unit_tests.items()}

    def reach(self, fixture, with_setup=False):
        """What a fixture names, and the members of helper classes that it uses. With with_setup, also those that
        creating and disposing of a helper uses without naming them."""
        names, todo, seen = set(), [fixture.names], set()
        while todo:
            new = todo.pop() - names
            names |= new
            # A later name can be that of a member of a helper named earlier.
            for helper in names & self.helpers:
                found = self.types[helper]
                if helper not in seen:
                    seen.add(helper)
                    todo.append(found.header_names())
                for member, parts in found.members.items():
                    if (with_setup if self.is_setup(helper, member) else member in names) and (helper, member) not in seen:
                        seen.add((helper, member))
                        todo += [part.names for part in parts]
        return names

    def is_setup(self, type_name, member):
        """Whether the member is one that creating or disposing of a helper uses without naming it."""
        return type_name in self.helpers and (
            member in ("", type_name, "Dispose")
            or any(part.is_override for part in self.types[type_name].members.get(member, []))
        )

    def names_member(self, names, type_name, member):
        """Whether code that names these refers to the member of the type, or to the type if member is None."""
        if member is None:
            return type_name in names
        if member == "ExposeData" and type_name in names and any("Scribe" in name for name in names):
            return True  # The game calls it for a test that saves or loads an object of the type.
        return member in names and (type_name in names or self.owners[member] == {type_name})

    def names_of(self, type_name, member):
        found = self.types[type_name]
        return frozenset().union(*(part.names for part in found.members[member])) if member else found.header_names()

    def spread(self, type_name, member):
        """The member and those of the same type that use it, directly or not."""
        found = self.types.get(type_name)
        nodes, todo = set(), [member]
        while todo:
            name = todo.pop()
            if (type_name, name) in nodes:
                continue
            nodes.add((type_name, name))
            if name and found:
                todo += [
                    user for user, parts in found.members.items()
                    if user and user != name and any(name in part.names for part in parts)
                ]
        return nodes

    def callers(self, nodes):
        """The members of other types that use one of the members, with those of their types that use them."""
        found = set()
        for type_name, member in nodes:
            for user, user_member in self.users[member or type_name]:
                if user != type_name and self.names_member(self.types[user].names, type_name, member):
                    found |= self.spread(user, user_member or None)
        return {node for node in found - nodes if not self.is_setup(*node)}

    def nearest(self, nodes):
        """The fixtures that cover the members, else the nearest code that uses them, and the members looked at."""
        seen = set(nodes)
        for _ in range(MAX_STEPS + 1):
            if not nodes or (fixtures := self.covering(nodes, self.fixture_names)):
                break
            nodes = self.callers(nodes) - seen
            seen |= nodes
        else:
            fixtures = set()
        return fixtures if nodes else set(), seen

    def covering(self, nodes, among):
        """The tests among those given that refer to one of the members."""
        return {
            test for test, names in among.items()
            if any(self.names_member(names, type_name, member) for type_name, member in nodes)
        }


class Selection:
    """What was chosen, and why."""

    def __init__(self, mod):
        self.mod = mod
        self.chosen = defaultdict(list)  # The fixtures of each change.
        self.unit_tests = set()
        self.unsure = defaultdict(list)  # The changes, by what is unsure about them.
        self.not_found = []
        self.not_read = []
        self.keys = set()  # The translation keys looked at, which each language has.

    def add(self, change, fixtures):
        known = self.chosen[change]
        known += sorted(set(fixtures) - set(known))

    def fixtures(self):
        return sorted({fixture for fixtures in self.chosen.values() for fixture in fixtures})

    def member_changed(self, type_name, member):
        """Chooses the fixtures for a changed member, or for the type if member is None."""
        mod = self.mod
        change = f"{type_name}.{member}" if member else type_name
        nodes = mod.spread(type_name, member)
        if type_name in mod.helpers:
            # Each step is another helper, and all of them are test code.
            while more := {(t, m) for t, m in mod.callers(nodes) if t in mod.helpers} - nodes:
                nodes |= more
        fixtures = mod.covering(nodes, mod.fixture_names)
        unit_tests = mod.covering(nodes, mod.unit_names)
        self.unit_tests |= unit_tests
        if fixtures or unit_tests:
            self.add(change, fixtures)
            return True
        fixtures, seen = mod.nearest(nodes)
        how = "code that uses it"
        if not fixtures:
            how = "its type"
            fixtures = mod.covering({(type_name, None)}, mod.fixture_names)
        if not fixtures:
            how = "it in the setup or cleanup that they share"
            fixtures = mod.covering(seen | {(type_name, None)}, mod.fixture_names_with_setup)
        if not fixtures:
            return False
        self.add(change, fixtures)
        self.unsure[f"no fixture names it, so the chosen ones only name {how}"].append(change)
        return True

    def patch_changed(self, found):
        """Chooses the fixtures that name a method which the patch class patches."""
        methods, types = patch_targets(found)
        label = f"{found.name} (Harmony patch)"
        names = self.mod.fixture_names
        both = {f for f, n in names.items() if methods & n and types & n}
        fixtures = both or {f for f, n in names.items() if methods & n}
        if fixtures:
            self.add(label, fixtures)
        target = ", ".join(sorted(methods)) or "a method that is found at run time"
        self.unsure[f"patches {target}, which the game can call in tests that don't name it"].append(found.name)
        return bool(fixtures)


def patch_targets(found):
    """The names of the methods and types in a patch class's HarmonyPatch attributes and TargetMethod."""
    parts = [found.header]
    for name, members in found.members.items():
        for member in members:
            if name in ("TargetMethod", "TargetMethods", "Prepare"):
                parts.append(list(member.tokens))
            elif "HarmonyPatch" in member.tokens:
                i = member.tokens.index("HarmonyPatch")
                parts.append(list(member.tokens[i:skip_brackets(member.tokens, i + 1)]))
    methods, types = set(), set()
    for tokens in parts:
        for i, token in enumerate(tokens):
            if token in ("nameof", "typeof") and tokens[i + 1:i + 2] == ["("]:
                inside = [t for t in tokens[i + 2:skip_brackets(tokens, i + 1) - 1] if NAME.fullmatch(t)]
                if inside:
                    (methods if token == "nameof" else types).add(inside[-1])
            elif token.startswith('"') and NAME_LITERAL.fullmatch(token.strip('"')):
                methods.add(WORD.findall(token)[-1] if WORD.findall(token) else "")
    return methods - {""}, types


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
    )
    if result.returncode != 0:
        raise UnreadableError(result.stderr.strip())
    return result.stdout


def project_of(file):
    """The name of the folder in Source that the file is in."""
    parts = PurePosixPath(file).parts
    return parts[1] if len(parts) > 2 and parts[0] == "Source" else ""


def changed_files(root, since):
    """The changed files that the game loads, as (path, text at the commit, current text), with None for a side
    without the file, and for both if it is neither C# nor XML."""
    names = git(root, "diff", "--name-only", "--no-renames", "--relative", "-z", since, "--").split("\0")
    names += git(root, "ls-files", "-z", "-o", "--exclude-standard").split("\0")
    at_commit = set(git(root, "ls-tree", "-r", "-z", "--name-only", since).split("\0"))
    for name in sorted({name for name in names if name and not NOT_LOADED.search(name)}):
        path = root / name
        if not name.endswith((".cs", ".xml")):
            yield name, None, None
            continue
        old = git(root, "show", f"{since}:./{name}") if name in at_commit else None
        new = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None
        yield name, old, new


def changed_members(old, new):
    """Yields the name of each type that differs between two parses, and its changed members. None stands for the type
    as a whole."""
    for name in {**old, **new}:
        before, after = old.get(name), new.get(name)
        if before is None or after is None:
            yield name, [None]
            continue
        members = [None] if sorted(before.headers) != sorted(after.headers) else []
        for member in {**before.members, **after.members}:
            tokens = [sorted(part.tokens for part in found.members.get(member, [])) for found in (before, after)]
            if tokens[0] != tokens[1]:
                # A constructor, indexer, operator or unnamed part, such as an enum's values, belongs to the type as a
                # whole.
                members.append(None if member in ("", name) else member)
        if members:
            yield name, list(dict.fromkeys(members))


def select_cs(selection, files):
    """Chooses tests for the changed C# files together, so that a type which only moved to another counts as the
    same."""
    mod = selection.mod
    sides = [{}, {}], [{}, {}]  # The types before and after, in the mod and its in-game tests, and in the unit tests.
    for file, *texts in files:
        outside = []
        for types, text in zip(sides[project_of(file).endswith(".UnitTests")], texts):
            outside.append(strip_usings(parse(text or "", file, types)[1]))
        if outside[0] != outside[1]:
            selection.not_found.append(f"{file}: code outside its types, such as an attribute of the assembly")
    selection.unit_tests |= {name for name, _ in changed_members(*sides[1]) if name in mod.unit_tests}
    before, after = sides[0]
    for name, members in changed_members(before, after):
        if name in mod.fixtures:
            selection.add(f"{name} itself", [name])
            continue
        found = after.get(name) or before[name]
        file = min(found.files)
        if name not in after and project_of(file).endswith(".Tests"):
            continue
        reached = selection.patch_changed(found) if found.is_patch() else False
        missing = [member for member in members if not selection.member_changed(name, member)]
        if missing and not reached:
            what = ", ".join(f"{name}.{member}" if member else name for member in missing)
            selection.not_found.append(f"{file}: {what}{'' if name in after else ' (deleted)'}")


def xml_items(text):
    """The name of the root element of an XML file, and the elements in it, by the name of the def or key."""
    root = ET.fromstring(text.lstrip("\ufeff"))
    items = defaultdict(list)
    for item in root:
        name = item.tag if root.tag == "LanguageData" else item.findtext("defName") or item.get("Name") or ""
        item.tail = None
        items[name.strip()].append(ET.canonicalize(ET.tostring(item, encoding="unicode"), strip_text=True))
    return root.tag, items


def xml_names(content):
    """The names in an element: its tags, attributes, and the texts that are only a name."""
    names = set()
    for element in ET.fromstring(f"<all>{content}</all>").iter():
        for text in (element.tag, element.text, *element.attrib.values()):
            if text and NAME_LITERAL.fullmatch(text.strip()):
                names.update(WORD.findall(text))
    return names


def names_key(names, key):
    """Whether code that names these uses the translation key, also through the generated class LanguageData."""
    return key in names or ("LanguageData" in names and set(key.split(".")[-2:]) <= names)


def select_xml(selection, file, old, new):
    mod = selection.mod
    try:
        kind, before = xml_items(old) if old else ("", {})
        kind, after = xml_items(new) if new else (kind, {})
    except ET.ParseError as error:
        selection.not_found.append(f"{file}: {error}")
        return
    is_language = kind == "LanguageData"
    for name in {**before, **after}:
        # Another text for a key breaks no test.
        if before.get(name) == after.get(name) or (is_language and name in before and name in after):
            continue
        if is_language:
            if name in selection.keys:
                continue
            selection.keys.add(name)
        content = "".join([*before.get(name, []), *after.get(name, [])])
        label = f"{name or kind} ({PurePosixPath(file).name})"
        # A patch names the defs that it changes in its XPath.
        defs = {name} if name else set(re.findall(r"defName\s*=\s*(?:[\"']|&quot;)(\w+)", content))
        fixtures = {fixture for fixture, names in mod.fixture_names.items() if defs & names}
        nodes = {user for used in defs for user in mod.users[used]}
        if is_language:
            fixtures = {fixture for fixture, names in mod.fixture_names.items() if names_key(names, name)}
            nodes = {user for user in mod.users[name.split(".")[-1]] + mod.users[name]
                     if names_key(mod.names_of(*user), name)}
        else:
            nodes |= {(used, None) for used in xml_names(content) if used in mod.types and used not in mod.fixtures}
            selection.unsure["tests can use defs and XML patches without naming them"].append(label)
        nodes = {node for user in nodes for node in mod.spread(*user)}
        fixtures = fixtures or mod.nearest(nodes)[0]
        if fixtures:
            selection.add(label, fixtures)
        else:
            selection.not_found.append(f"{file}: {name or kind}")


def select(mod, changes):
    selection = Selection(mod)
    changes = list(changes)
    select_cs(selection, [change for change in changes if change[0].endswith(".cs")])
    for file, old, new in changes:
        if file.endswith(".xml") and not file.startswith("About/") and file != "LoadFolders.xml":
            select_xml(selection, file, old, new)
        elif not file.endswith(".cs"):
            selection.not_read.append(file)
    return selection


def read_xml(path):
    try:
        return ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return ET.Element("none")


def texts_of(element, path):
    return {(item.text or "").strip().lower() for item in element.iterfind(path)}


class Gates:
    """Which fixtures need a mod that isn't active in the launch, and the test plans that run them."""

    def __init__(self, mod, mods_config):
        self.mod = mod
        self.active = texts_of(read_xml(mods_config), "activeMods/li")
        self.folders = []  # The folders that are only loaded with one of some mods.
        for item in read_xml(mod.root / "LoadFolders.xml").iter("li"):
            if mods := item.get("IfModActive"):
                self.folders.append(((item.text or "").strip(), self.ids(mods.split(","))))
        self.jobs = []
        for file in sorted((mod.root / "TestPlans").rglob("*.xml")):
            plan = read_xml(file)
            for job in plan.iterfind("jobs/li"):
                args = job.findtext("commandLineArgs") or ""
                self.jobs.append((plan.findtext("name") or "", args, texts_of(job, "loadWithMods/li")))

    @staticmethod
    def ids(texts):
        return frozenset(text.strip().lower() for text in texts)

    def needs(self, fixture):
        """Sets of mods, of each of which one has to be active."""
        found = self.mod.fixtures[fixture]
        needs = []
        header = found.header
        for i, token in enumerate(header):
            if not (match := GATE.fullmatch(token)):
                continue
            if not match[1].endswith("Mods"):
                needs.append(frozenset({f"ludeon.rimworld.{match[1].lower()}"}))
                continue
            end = skip_brackets(header, i + 1)
            mods = [t.strip('"') for t in header[i:end] if t.startswith('"')]
            needs += [self.ids(mods)] if match[1] == "AnyMods" else [self.ids([mod]) for mod in mods]
        for project in {project_of(file) for file in found.files}:
            for csproj in (self.mod.root / "Source" / project).glob("*.csproj"):
                text = csproj.read_text(encoding="utf-8-sig")
                if match := re.search(r"<OutputPath>[./\\]*(Integrations[/\\][^/\\<]+)", text):
                    folder = match[1].replace("\\", "/")
                    needs += {mods for path, mods in self.folders if f"{path}/".startswith(f"{folder}/")}
        return [need for need in needs if need]

    def missing(self, fixture):
        """Says which mods that the fixture needs aren't active, and which test plans run it, or returns None."""
        needs = self.needs(fixture)
        missing = sorted(" or ".join(sorted(need)) for need in needs if not need & self.active)
        if not missing:
            return None
        plans = {
            plan for plan, args, mods in self.jobs
            if all(need & mods for need in needs)
            and (not re.search(r"(^|\s)(--where|-w|--filter)\s", args) or re.search(rf"\b{fixture}\b", args))
        }
        how = " or ".join(f"--plan {plan}" for plan in sorted(plans)) or "no test plan runs it"
        return f"needs {', '.join(missing)}: {how}"


def some(names):
    names = list(names)
    more = len(names) - MAX_NAMES
    return ", ".join(names[:MAX_NAMES]) + (f" and {more} more" if more > 0 else "")


def report(selection, since, given, gates):
    """Prints what was chosen, and returns the filter expression."""
    mod = selection.mod
    fixtures = selection.fixtures()
    print(f"{len(fixtures)} of {len(mod.fixtures)} fixtures chosen for the changes since {since}:")
    by_fixtures = defaultdict(list)
    for change, chosen in selection.chosen.items():
        if chosen:
            by_fixtures[tuple(sorted(chosen))].append(change)
    for chosen, changes in by_fixtures.items():
        print(f"  {some(changes)}\n      -> {some(chosen)}")
    if selection.unit_tests:
        print("Unit tests without the game cover some changes too; run scripts/run_unit_tests.sh:")
        print(f"  {some(sorted(selection.unit_tests))}")
    if selection.unsure:
        print("Not sure that these are all the tests, so add the ones you know of with --filter:")
        for reason, changes in selection.unsure.items():
            print(f"  {some(dict.fromkeys(changes))}: {reason}")
    if selection.not_found or selection.not_read:
        print("NO TEST FOUND for these changes; add the ones you know of with --filter, or write one:")
        for text in selection.not_found:
            print(f"  {text}")
        if selection.not_read:
            print(f"  Files of a kind that isn't looked into: {some(selection.not_read)}")
    named = {name.rpartition(".")[2].rpartition("+")[2] for name in FILTER_CLASS.findall(given)}
    by_lower = {name.lower(): name for name in mod.fixtures}
    if unknown := sorted(name for name in named if name.lower() not in by_lower):
        print(f"--filter names classes that aren't fixtures of this mod: {some(unknown)}")
    known = {by_lower[name.lower()] for name in named if name.lower() in by_lower}
    if unconnected := sorted(known - set(fixtures)):
        print(f"--filter names fixtures that nothing connects to the changes: {some(unconnected)}")
    if gates:
        left_out = {fixture: text for fixture in fixtures if (text := gates.missing(fixture))}
        fixtures = [fixture for fixture in fixtures if fixture not in left_out]
        by_text = defaultdict(list)
        for fixture, text in left_out.items():
            by_text[text].append(fixture)
        if by_text:
            print("NOT IN THIS RUN, since a mod that they need isn't active:")
            for text, names in by_text.items():
                print(f"  {some(names)}: {text}")
    terms = [f"({given})"] if given and fixtures else [given] if given else []
    return " || ".join(terms + [f"class == {fixture}" for fixture in fixtures])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mod", type=Path)
    parser.add_argument("--since", default="HEAD")
    parser.add_argument("--filter", default="")
    parser.add_argument("--mods-config", type=Path)
    args = parser.parse_args()
    root = args.mod.absolute()
    try:
        commit = git(root, "rev-parse", "--verify", "--end-of-options", f"{args.since}^{{commit}}").strip()
        mod = Mod(root)
        selection = select(mod, changed_files(root, commit))
    except UnreadableError as error:
        print(f"Could not find out what changed since {args.since}: {error}", file=sys.stderr)
        return 2
    gates = Gates(mod, args.mods_config) if args.mods_config else None
    expression = report(selection, args.since, args.filter, gates)
    if not expression:
        return 3
    print(f"Filter: {expression}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
