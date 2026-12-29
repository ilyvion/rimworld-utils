#!/usr/bin/env python3
"""Replace Keyed translation key literals in a project's C# sources with LanguageData accessors.

usage: convert_langdata.py [--version X.Y] [--dry-run] <project-dir>...
       convert_langdata.py --suggest-prefix <mod-root>

For each project (which must have UseLanguageData on), builds it once with the generated sources
written out, reads the key -> accessor map from the generated LanguageData.g.cs, and then, in every
.cs file under the project directory (obj/ and bin/ excluded):

- "Key".Translate(args) whose argument count matches the key's placeholders becomes
  LanguageData.Path(args), or LanguageData.Path for a key without placeholders;
- any other "Key" literal (including a Translate call whose argument count doesn't match) becomes
  LanguageData.Keys.Path.

Key literals are also replaced inside the arguments of a replaced call and inside the holes of
interpolated strings. A string literal without escapes or holes counts as a key literal whatever its
$/@ prefix; comments and raw strings are left alone.

A key built at runtime is reported, not changed: an interpolated string whose text parts match keys
($"Prefix.{value}"), or a literal that is the start of keys ("Prefix." + value). Prints a summary,
every key group the project leaves out because it can't use the group's enum, with the reason, every
argument-count mismatch and every such dynamic key; nothing else.
"""

import argparse
import collections
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

# --- Generated source -----------------------------------------------------------------------------


def mod_root(project_dir):
    return os.path.normpath(os.path.join(project_dir, "..", ".."))


def latest_version(project_dir):
    about = os.path.join(mod_root(project_dir), "About", "About.xml")
    versions = [li.text.strip() for li in ET.parse(about).getroot().iter("li")
                if li.text and re.fullmatch(r"\d+\.\d+", li.text.strip())]
    return max(versions, key=lambda v: tuple(map(int, v.split("."))))


def generate(project_dir, version):
    """Builds the project with its generated sources written out; returns LanguageData.g.cs's text."""
    csprojs = [f for f in os.listdir(project_dir) if f.endswith(".csproj")]
    if len(csprojs) != 1:
        sys.exit(f"{project_dir}: expected one .csproj, found {csprojs}")
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            ["dotnet", "build", os.path.join(project_dir, csprojs[0]), "-nologo", "-v:q",
             f"-p:RimWorldVersion={version}",
             f"-p:BaseIntermediateOutputPath=obj/agent/langdata/{version}/",
             f"-p:OutputPath={tmp}/out/",
             "-p:EmitCompilerGeneratedFiles=true",
             f"-p:CompilerGeneratedFilesOutputPath={tmp}/gen"],
            capture_output=True, text=True)
        for root, _, files in os.walk(f"{tmp}/gen"):
            if "LanguageData.g.cs" in files:
                with open(os.path.join(root, "LanguageData.g.cs"), encoding="utf-8") as f:
                    return f.read()
    errors = "\n".join(line for line in result.stdout.splitlines() if " error " in line)
    sys.exit(f"{project_dir}: no LanguageData.g.cs was generated. Is UseLanguageData on?\n{errors}")


Accessor = collections.namedtuple("Accessor", "key_path member_path params")
# A key group's method: its path, how many enum parameters come first, and how many placeholder
# parameters follow them.
Group = collections.namedtuple("Group", "member_path enums params")

GROUP_COMMENT = "// LanguageData group:"
LEFT_OUT_COMMENT = "// LanguageData left out:"

CLASS_RE = re.compile(r"^(?:\w+ )*class (\w+)$")
CONST_RE = re.compile(r'^internal const string (\w+) = "(.*)";$')
MEMBER_RE = re.compile(r"^internal static global::Verse\.TaggedString (\w+)( \{|\()")
KEYREF_RE = re.compile(r"LanguageData\.Keys\.([\w.]+)[,)]")


def left_out_groups(source):
    """Returns the generator's message for each key group the project can't use the enum of."""
    return [line[len(LEFT_OUT_COMMENT):].strip() for line in source.splitlines()
            if line.startswith(LEFT_OUT_COMMENT)]


def parse_generated(source):
    """Returns (root namespace or None, {key: Accessor}, {group pattern: Group}).

    A key a group covers has no member of its own; its accessor's member_path is None."""
    namespace = None
    stack, pending, pending_group = [], None, None
    key_paths, members, groups = {}, {}, {}
    for raw in source.splitlines():
        line = raw.strip()
        if line.startswith("namespace "):
            namespace = line.split()[1]
        elif line.startswith(GROUP_COMMENT):
            pending_group = line[len(GROUP_COMMENT):].strip()
        elif m := CLASS_RE.match(line):
            pending = m.group(1)
        elif line == "{":
            stack.append(pending)
            pending = None
        elif line == "}":
            stack.pop()
        elif m := CONST_RE.match(line):
            inner = [s for s in stack if s is not None]
            path = ".".join(inner[inner.index("Keys") + 1:] + [m.group(1)])
            key_paths[path] = m.group(2)
        elif m := MEMBER_RE.match(line):
            inner = [s for s in stack if s is not None]
            path = ".".join(inner[inner.index("LanguageData") + 1:] + [m.group(1)])
            signature = line.split("=>")[0]
            params = signature.count("global::Verse.NamedArgument ")
            if pending_group is not None:
                groups[pending_group] = Group(path, pending_group.count("{}"), params)
                pending_group = None
                continue
            members[KEYREF_RE.search(line).group(1)] = (path, params)
    accessors = {}
    for key_path, key in key_paths.items():
        path, params = members.get(key_path, (None, 0))
        accessors[key] = Accessor(key_path, path, params)
    return namespace, accessors, groups


# --- C# scanning ----------------------------------------------------------------------------------


def skip_line_comment(text, i):
    end = text.find("\n", i)
    return len(text) if end < 0 else end


def skip_block_comment(text, i):
    end = text.find("*/", i + 2)
    return len(text) if end < 0 else end + 2


def skip_char(text, i):
    i += 1
    while i < len(text) and text[i] != "'":
        i += 2 if text[i] == "\\" else 1
    return i + 1


def string_start(text, i):
    """If a string literal starts at i, returns (dollars, verbatim, quote_index); else None."""
    j, dollars, verbatim = i, 0, False
    while j < len(text) and text[j] in "$@":
        if text[j] == "$":
            dollars += 1
        else:
            verbatim = True
        j += 1
    if j < len(text) and text[j] == '"':
        return dollars, verbatim, j
    return None


def is_raw(text, q):
    return text.startswith('"""', q)


def string_parts(text, q, dollars, verbatim):
    """q at the opening quote of a non-raw string; returns ([(is_hole, start, end)], index after it).

    Text parts span the characters between holes; a hole spans the code between its braces."""
    parts, seg, i = [], q + 1, q + 1
    while i < len(text):
        c = text[i]
        if c == "\\" and not verbatim:
            i += 2
        elif c == '"':
            if verbatim and text[i + 1:i + 2] == '"':
                i += 2
            else:
                parts.append((False, seg, i))
                return parts, i + 1
        elif c == "{" and dollars:
            if text[i + 1:i + 2] == "{":
                i += 2
            else:
                parts.append((False, seg, i))
                close = scan_code(text, i + 1, "}")[0]
                parts.append((True, i + 1, close))
                i = seg = close + 1
        else:
            i += 1
    parts.append((False, seg, len(text)))
    return parts, len(text)


def skip_string(text, i):
    """i at the start of a string literal (prefix included); returns the index after it."""
    dollars, verbatim, q = string_start(text, i)
    if is_raw(text, q):  # ends at the same run of quotes
        quotes = len(text[q:]) - len(text[q:].lstrip('"'))
        end = text.find('"' * quotes, q + quotes)
        return len(text) if end < 0 else end + quotes
    return string_parts(text, q, dollars, verbatim)[1]


def skip_trivia_or_literal(text, i):
    """Returns the index after a comment, char or string starting at i, or None."""
    if text.startswith("//", i):
        return skip_line_comment(text, i)
    if text.startswith("/*", i):
        return skip_block_comment(text, i)
    if text[i] == "'":
        return skip_char(text, i)
    if text[i] in '$@"' and string_start(text, i):
        return skip_string(text, i)
    return None


def scan_code(text, i, stops):
    """Scans code from i to the first depth-0 character in stops; returns (index, top-level commas)."""
    depth, commas = 0, []
    while i < len(text):
        skipped = skip_trivia_or_literal(text, i)
        if skipped is not None:
            i = skipped
            continue
        c = text[i]
        if depth == 0 and c in stops:
            return i, commas
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "," and depth == 0:
            commas.append(i)
        i += 1
    return i, commas


TRANSLATE_RE = re.compile(r"\s*\.\s*Translate\s*\(")
NAMESPACE_RE = re.compile(r"^\s*namespace\s+([\w.]+)", re.M)


MAX_LISTED_KEYS = 6


def list_keys(keys):
    keys = sorted(keys)
    shown = ", ".join(keys[:MAX_LISTED_KEYS])
    return shown + (f", +{len(keys) - MAX_LISTED_KEYS} more" if len(keys) > MAX_LISTED_KEYS else "")


class Converter:
    def __init__(self, text, accessors, groups, root_namespace, path, report):
        namespace = NAMESPACE_RE.search(text)
        in_root = root_namespace and namespace and (
            namespace.group(1) == root_namespace
            or namespace.group(1).startswith(root_namespace + "."))
        self.ld = ("LanguageData" if in_root or not root_namespace
                   else f"global::{root_namespace}.LanguageData")
        self.text, self.accessors, self.groups = text, accessors, groups
        self.path, self.report = path, report

    def line(self, i):
        return self.text.count("\n", 0, i) + 1

    def convert(self, i, stop):
        """Returns text[i:stop] with its key literals replaced."""
        text, out, last = self.text, [], i
        while i < stop:
            start = i
            if text[i] in '$@"' and (s := string_start(text, i)):
                dollars, verbatim, q = s
                end = skip_string(text, i)
                if is_raw(text, q):
                    i = end
                    continue
                parts, _ = string_parts(text, q, dollars, verbatim)
                if any(hole for hole, _, _ in parts):
                    replacement, i = self.group_call(parts, end) or (
                        self.interpolated(start, q, parts, end), end)
                    out.append(text[last:start] + replacement)
                    last = i
                    continue
                value = text[q + 1:end - 1]
                if "\\" in value or '"' in value or "{" in value or value not in self.accessors:
                    self.check_prefix(start, value)
                    i = end
                    continue
                replacement, i = self.key(start, end, value)
                out.append(text[last:start] + replacement)
                last = i
                continue
            skipped = skip_trivia_or_literal(text, i)
            i = skipped if skipped is not None else i + 1
        out.append(text[last:stop])
        return "".join(out)

    def group_call(self, parts, end):
        """If the interpolated string ending at end is a key group's pattern, translated with the
        group's placeholder count, returns (the group method call, index after the Translate call)."""
        text = self.text
        pattern = "".join("{}" if hole else text[a:b].replace("{{", "{").replace("}}", "}")
                          for hole, a, b in parts)
        group = self.groups.get(pattern)
        m = TRANSLATE_RE.match(text, end)
        if not group or not m:
            return None
        holes = [(a, b) for hole, a, b in parts if hole]
        # A hole with an alignment or format (`{x,5:D}`) isn't a plain expression.
        if any(scan_code(text, a, ",:")[0] < b for a, b in holes):
            return None
        close, commas = scan_code(text, m.end(), ")")
        inner = text[m.end():close]
        args = 0 if not inner.strip() else len(commas) + 1
        if args != group.params:
            return None
        arguments = [self.convert(a, b).strip() for a, b in holes]
        if args:
            arguments.append(self.convert(m.end(), close).strip())
        self.report["groups"] += 1
        return f"{self.ld}.{group.member_path}({', '.join(arguments)})", close + 1

    def key(self, start, end, value):
        """Replaces the key literal text[start:end]; returns (replacement, index after what it replaces)."""
        accessor = self.accessors[value]
        m = TRANSLATE_RE.match(self.text, end)
        if m and accessor.member_path is None:
            self.report["grouped"].append(
                f"{self.path}:{self.line(start)}: {value}: translated by a key group's method")
        elif m:
            close, commas = scan_code(self.text, m.end(), ")")
            inner = self.text[m.end():close]
            args = 0 if not inner.strip() else len(commas) + 1
            if args == accessor.params:
                replacement = f"{self.ld}.{accessor.member_path}"
                if accessor.params:
                    replacement += f"({self.convert(m.end(), close)})"
                self.report["translate"] += 1
                return replacement, close + 1
            self.report["mismatches"].append(
                f"{self.path}:{self.line(start)}: {value}: {args} argument(s), "
                f"{accessor.params} placeholder slot(s)")
        self.report["keys"] += 1
        return f"{self.ld}.Keys.{accessor.key_path}", end

    def interpolated(self, start, q, parts, end):
        """Converts the holes of the interpolated string text[start:end] and reports it if its text
        parts match keys."""
        text = self.text
        out, pattern = [text[start:q + 1]], []
        for hole, a, b in parts:
            if hole:
                out.append("{" + self.convert(a, b) + "}")
                pattern.append(None)
            else:
                out.append(text[a:b])
                pattern.append(re.escape(text[a:b].replace("{{", "{").replace("}}", "}")))
        out.append('"')
        first = text[parts[0][1]:parts[0][2]]
        if "." in first:
            # A hole is taken to fill one part of a key, unless that matches no key.
            for hole_pattern in ("[^.]*", ".*"):
                regex = re.compile("".join(p or hole_pattern for p in pattern), re.S)
                keys = [k for k in self.accessors if regex.fullmatch(k)]
                if keys:
                    break
            if keys:
                self.report["dynamic"].append(
                    f"{self.path}:{self.line(start)}: {text[start:end]}: {len(keys)} key(s): "
                    f"{list_keys(keys)}")
        return "".join(out)

    def check_prefix(self, start, value):
        """Reports a literal that isn't a key but starts keys, as in "Prefix." + value."""
        if "." not in value or value in self.accessors:
            return
        keys = [k for k in self.accessors if k.startswith(value)]
        if keys:
            self.report["dynamic"].append(
                f"{self.path}:{self.line(start)}: \"{value}\": prefix of {len(keys)} key(s): "
                f"{list_keys(keys)}")


def convert(text, accessors, groups, root_namespace, path, report):
    return Converter(text, accessors, groups, root_namespace, path, report).convert(0, len(text))


# --- Main -----------------------------------------------------------------------------------------


def suggest_prefix(root):
    """Groups the keys by their first part and prints the longest dotted prefix each group shares."""
    keyed = os.path.join(root, "Common", "Languages", "English", "Keyed")
    groups, total = collections.defaultdict(list), 0
    for dirpath, _, files in os.walk(keyed):
        for name in files:
            if name.endswith(".xml"):
                for element in ET.parse(os.path.join(dirpath, name)).getroot():
                    total += 1
                    if "." in element.tag:
                        parents = element.tag.split(".")[:-1]
                        groups[parents[0]].append(parents)
    print(f"{total} keys in {keyed}")
    for group in sorted(groups.values(), key=len, reverse=True)[:5]:
        prefix = ".".join(os.path.commonprefix(group)) + "."
        print(f"  {prefix}  {len(group)} keys ({100 * len(group) // max(total, 1)}%)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", help="RimWorld version to build (default: newest supported)")
    parser.add_argument("--dry-run", action="store_true", help="report without writing files")
    parser.add_argument("--suggest-prefix", metavar="MOD_ROOT", help="list the commonest key prefixes")
    parser.add_argument("projects", nargs="*")
    args = parser.parse_args()
    if args.suggest_prefix:
        suggest_prefix(args.suggest_prefix)
        return
    if not args.projects:
        parser.error("give at least one project directory")

    for project in args.projects:
        project = os.path.normpath(project)
        version = args.version or latest_version(project)
        generated = generate(project, version)
        namespace, accessors, groups = parse_generated(generated)
        if not accessors:
            sys.exit(f"{project}: the generated LanguageData has no keys. Are there Keyed files in "
                     "LanguageDataDir?")
        report = {"translate": 0, "keys": 0, "groups": 0, "files": 0, "mismatches": [],
                  "grouped": [], "dynamic": []}
        for dirpath, dirnames, files in os.walk(project):
            dirnames[:] = [d for d in dirnames if d not in ("obj", "bin")]
            for name in files:
                if not name.endswith(".cs"):
                    continue
                path = os.path.join(dirpath, name)
                with open(path, "rb") as f:
                    data = f.read()
                bom = data.startswith(b"\xef\xbb\xbf")
                text = data.decode("utf-8-sig")
                converted = convert(text, accessors, groups, namespace, path, report)
                if converted != text:
                    report["files"] += 1
                    if not args.dry_run:
                        with open(path, "wb") as f:
                            f.write((b"\xef\xbb\xbf" if bom else b"") + converted.encode("utf-8"))
        print(f"{project}: {len(accessors)} keys, {len(groups)} key groups; "
              f"{report['translate']} Translate calls, {report['groups']} key group calls and "
              f"{report['keys']} other key literals replaced in {report['files']} files"
              + (" (dry run)" if args.dry_run else ""))
        for message in left_out_groups(generated):
            print(f"  left-out group: {message}")
        for mismatch in report["mismatches"]:
            print(f"  mismatch (left as LanguageData.Keys....Translate): {mismatch}")
        for grouped in report["grouped"]:
            print(f"  grouped key (left as LanguageData.Keys....Translate): {grouped}")
        for dynamic in report["dynamic"]:
            print(f"  dynamic key (left as is): {dynamic}")


if __name__ == "__main__":
    main()
