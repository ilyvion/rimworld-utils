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

Only plain string literals in code are touched: comments, interpolated, verbatim and raw strings
are left alone. Prints a summary and every argument-count mismatch; nothing else.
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
    errors = "\n".join(l for l in result.stdout.splitlines() if " error " in l)
    sys.exit(f"{project_dir}: no LanguageData.g.cs was generated. Is UseLanguageData on, and are "
             f"there Keyed files?\n{errors}")


Accessor = collections.namedtuple("Accessor", "key_path member_path params")

CLASS_RE = re.compile(r"^(?:\w+ )*class (\w+)$")
CONST_RE = re.compile(r'^internal const string (\w+) = "(.*)";$')
MEMBER_RE = re.compile(r"^internal static global::Verse\.TaggedString (\w+)( \{|\()")
KEYREF_RE = re.compile(r"LanguageData\.Keys\.([\w.]+)[,)]")


def parse_generated(source):
    """Returns (root namespace or None, {key: Accessor})."""
    namespace = None
    stack, pending = [], None
    key_paths, members = {}, {}
    for raw in source.splitlines():
        line = raw.strip()
        if line.startswith("namespace "):
            namespace = line.split()[1]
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
            members[KEYREF_RE.search(line).group(1)] = (path, params)
    accessors = {}
    for key_path, key in key_paths.items():
        path, params = members[key_path]
        accessors[key] = Accessor(key_path, path, params)
    return namespace, accessors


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


def skip_string(text, i):
    """i at the start of a string literal (prefix included); returns the index after it."""
    dollars, verbatim, q = string_start(text, i)
    quotes = len(text[q:]) - len(text[q:].lstrip('"'))
    if quotes >= 3:  # raw string: ends at the same run of quotes
        end = text.find('"' * quotes, q + quotes)
        return len(text) if end < 0 else end + quotes
    i = q + 1
    while i < len(text):
        c = text[i]
        if c == "\\" and not verbatim:
            i += 2
        elif c == '"':
            if verbatim and text[i + 1:i + 2] == '"':
                i += 2
            else:
                return i + 1
        elif c == "{" and dollars:
            if text[i + 1:i + 2] == "{":
                i += 2
            else:
                i = scan_code(text, i + 1, "}")[0] + 1
        else:
            i += 1
    return i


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


def convert(text, accessors, root_namespace, path, report):
    namespace = NAMESPACE_RE.search(text)
    in_root = root_namespace and namespace and (
        namespace.group(1) == root_namespace or namespace.group(1).startswith(root_namespace + "."))
    ld = "LanguageData" if in_root or not root_namespace else f"global::{root_namespace}.LanguageData"

    out, i, last = [], 0, 0
    while i < len(text):
        start = i
        if text[i] in '$@"' and (s := string_start(text, i)):
            dollars, verbatim, q = s
            end = skip_string(text, i)
            value = text[q + 1:end - 1]
            if dollars or verbatim or q != start or "\\" in value or value not in accessors:
                i = end
                continue
            accessor = accessors[value]
            line = text.count("\n", 0, start) + 1
            m = TRANSLATE_RE.match(text, end)
            if m:
                close, commas = scan_code(text, m.end(), ")")
                inner = text[m.end():close]
                args = 0 if not inner.strip() else len(commas) + 1
                if args == accessor.params:
                    replacement = f"{ld}.{accessor.member_path}"
                    if accessor.params:
                        replacement += f"({inner})"
                    out.append(text[last:start] + replacement)
                    report["translate"] += 1
                    i = last = close + 1
                    continue
                report["mismatches"].append(
                    f"{path}:{line}: {value}: {args} argument(s), {accessor.params} placeholder slot(s)")
            out.append(text[last:start] + f"{ld}.Keys.{accessor.key_path}")
            report["keys"] += 1
            i = last = end
            continue
        skipped = skip_trivia_or_literal(text, i)
        i = skipped if skipped is not None else i + 1
    out.append(text[last:])
    return "".join(out)


# --- Main -----------------------------------------------------------------------------------------


def suggest_prefix(root):
    keyed = os.path.join(root, "Common", "Languages", "English", "Keyed")
    counts, total = collections.Counter(), 0
    for dirpath, _, files in os.walk(keyed):
        for name in files:
            if name.endswith(".xml"):
                for element in ET.parse(os.path.join(dirpath, name)).getroot():
                    total += 1
                    if "." in element.tag:
                        counts[element.tag.split(".")[0] + "."] += 1
    print(f"{total} keys in {keyed}")
    for prefix, n in counts.most_common(5):
        print(f"  {prefix}  {n} keys ({100 * n // max(total, 1)}%)")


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
        namespace, accessors = parse_generated(generate(project, version))
        report = {"translate": 0, "keys": 0, "files": 0, "mismatches": []}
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
                converted = convert(text, accessors, namespace, path, report)
                if converted != text:
                    report["files"] += 1
                    if not args.dry_run:
                        with open(path, "wb") as f:
                            f.write((b"\xef\xbb\xbf" if bom else b"") + converted.encode("utf-8"))
        print(f"{project}: {len(accessors)} keys; {report['translate']} Translate calls and "
              f"{report['keys']} other key literals replaced in {report['files']} files"
              + (" (dry run)" if args.dry_run else ""))
        for mismatch in report["mismatches"]:
            print(f"  mismatch (left as LanguageData.Keys....Translate): {mismatch}")


if __name__ == "__main__":
    main()
