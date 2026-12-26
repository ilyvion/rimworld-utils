#!/usr/bin/env python3
"""List what ilyvion's Laboratory has added since the version a mod's VersionCheckDef asks for.

Usage: laboratory_features.py [--since VERSION] [MOD_ROOT]

Prints, per released version, the changelog entries and the new public API ([SinceVersion]).
Exit codes: 0 listed (or nothing newer), 1 the mod's declared version is missing or too low,
2 usage error or a mod that doesn't use the library.
"""

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

DEF = "ilyvion.Laboratory.VersionCheckDef"
NAMESPACE = "ilyvion.Laboratory."
LABORATORY = Path(__file__).resolve().parents[4] / "ilyvion.Laboratory"

SINCE = re.compile(r"\[SinceVersion\((\d+), (\d+), (\d+)\)\]")
TYPE = re.compile(r"\b(?:class|struct|enum|interface|record(?: struct| class)?) (\w+)|^(extension)\b")


def parse_version(text):
    if not re.fullmatch(r"v?\d+(\.\d+){1,2}", text):
        raise argparse.ArgumentTypeError(f"not a version: {text!r}")
    parts = [int(part) for part in text.lstrip("v").split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def show(version):
    return ".".join(map(str, version))


# --- the mod


def uses_laboratory(root):
    projects = [root / "Directory.Build.props", *root.glob("Source/*/*.csproj")]
    for path in projects:
        if path.stem.endswith((".Tests", ".UnitTests", ".BridgeTools")) or not path.is_file():
            continue
        text = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8-sig"), flags=re.S)
        if re.search(r"<UseLaboratory\b[^>]*>\s*true\s*<", text, re.I):
            return True
    return False


def xml_files(root):
    folders = ["Common", "Defs", "Patches", "Integrations", *(p.name for p in root.glob("[0-9].[0-9]*"))]
    for folder in folders:
        for path in sorted((root / folder).rglob("*.xml")):
            try:
                yield path, ET.parse(path).getroot()
            except ET.ParseError:
                pass  # the game reports malformed files itself


def declared_version(files):
    """The highest version the mod's defs ask for, and its file, like the LAB0001 analyzer."""
    best = None
    for path, tree in files:
        for check in tree.iter(DEF):
            if check.get("Abstract", "").strip().lower() == "true":
                continue
            if (check.findtext("modId") or "ilyvion.laboratory").strip().lower() != "ilyvion.laboratory":
                continue
            numbers = [(check.findtext(n) or "").strip() for n in ("majorVersion", "minorVersion", "buildVersion")]
            if not (numbers[0].isdigit() and numbers[1].isdigit()):
                continue
            version = tuple(int(n) if n.isdigit() else 0 for n in numbers)
            if best is None or version > best[0]:
                best = (version, path)
    return best


def xml_needs(files, api):
    """(version, file, name) of each Laboratory class or field that the mod's XML uses."""
    versions = {name: version for version, name, *_ in api}
    for path, tree in files:
        for element in tree.iter():
            for used in {element.tag, element.get("Class", "")}:
                if not isinstance(used, str) or not used.startswith(NAMESPACE):
                    continue
                name = used[len(NAMESPACE):].split(".")[-1]
                if name in versions:
                    yield versions[name], path, name
                for child in element:
                    member = f"{name}.{child.tag}"
                    if member in versions:
                        yield versions[member], path, member


# --- the library


def read_api(source):
    """(version, dotted name, declaration, path, line) of everything with [SinceVersion]."""
    api = []
    for path in sorted(source.rglob("*.cs")):
        if "obj" in path.relative_to(source).parts:
            continue
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        containers = []  # (indent, name)
        version = None
        i = 0
        while i < len(lines):
            line = lines[i]
            text = line.strip()
            i += 1
            if not text or text.startswith(("//", "#", "{", "}", ")")):
                continue
            if text.startswith("["):
                match = SINCE.match(text)
                version = tuple(map(int, match.groups())) if match else version
                while text.count("[") > text.count("]") and i < len(lines):
                    text += lines[i]
                    i += 1
                continue
            indent = len(line) - len(line.lstrip())
            kind = TYPE.search(re.split(r"[({:]", text)[0]) if text.startswith(
                ("public", "internal", "protected", "private", "extension", "static", "sealed", "abstract", "partial")
            ) else None
            if version is None and not kind:
                continue
            while containers and containers[-1][0] >= indent:
                containers.pop()
            start = i
            declaration = text
            while declaration.count("(") > declaration.count(")") and i < len(lines) and i < start + 25:
                declaration += " " + lines[i].strip()
                i += 1
            declaration = signature(declaration)
            name = member_name(declaration, kind)
            if version is not None:
                outer = [n for _, n in containers if n != "extension"]
                api.append((version, ".".join([*outer, name]), declaration, path, start))
            if kind:
                containers.append((indent, name))
            version = None
    return api


def signature(declaration):
    """The declaration without attributes, body and initializer."""
    depth = 0
    for i, char in enumerate(declaration):
        depth += (char == "(") - (char == ")")
        if depth == 0 and re.match(r"=|\{|;", declaration[i:]):
            declaration = declaration[:i]
            break
    declaration = re.sub(r"(?<![\w\]>?])\[\w[^\]]*\] ?", "", declaration.strip().rstrip(","))
    return re.sub(r"(?<=\() | (?=\))", "", declaration)


def member_name(declaration, kind):
    if kind:
        return kind[1] or "extension"
    head = re.split(r"\(|\bthis\[", declaration, maxsplit=1)[0]
    head = re.sub(r"<[^<>]*(?:<[^<>]*>[^<>]*)*>\??", "", head)
    words = re.findall(r"\w+", head)
    return words[-1] if words else declaration


def read_changelog(path):
    """[(version, text)] of the released versions, newest first."""
    sections = re.split(r"^## ", path.read_text(encoding="utf-8-sig"), flags=re.M)[1:]
    found = []
    for section in sections:
        match = re.match(r"\[(\d+\.\d+\.\d+)\][^\n]*\n", section)
        if match:
            found.append((parse_version(match[1]), section[match.end():].strip()))
    return found


def api_lines(api, version, base):
    """New API of a version; members of a type that is itself new are only counted."""
    since = {name: v for v, name, *_ in api}
    hidden = {}
    shown = []
    for v, name, declaration, path, line in api:
        if v != version:
            continue
        outer = name.rpartition(".")[0]
        while outer and since.get(outer) != version:
            outer = outer.rpartition(".")[0]
        if outer:
            hidden[outer] = hidden.get(outer, 0) + 1
        else:
            shown.append((name, declaration, path, line))
    for name, declaration, path, line in shown:
        more = f" (+{hidden[name]} members)" if name in hidden else ""
        owner = name.rpartition(".")[0]
        yield f"- {path.relative_to(base)}:{line}: {owner + ': ' if owner else ''}`{declaration}`{more}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mod_root", nargs="?", default=".", type=Path)
    parser.add_argument("--since", type=parse_version, help="look back to this version instead of the declared one")
    parser.add_argument("--laboratory", type=Path, default=LABORATORY, help=argparse.SUPPRESS)
    args = parser.parse_args()

    root = args.mod_root.resolve()
    if not uses_laboratory(root):
        print(f"{root.name} doesn't set <UseLaboratory>true</UseLaboratory> outside its test projects")
        return 2
    source = args.laboratory / "Source" / "ilyvion.Laboratory"
    if not source.is_dir():
        print(f"the library's source isn't at {args.laboratory}")
        return 2

    api = read_api(source)
    changelog = read_changelog(args.laboratory / "CHANGELOG.md")
    released = changelog[0][0]
    files = list(xml_files(root))
    declared = declared_version(files)
    needs = sorted(set(xml_needs(files, api)), key=lambda need: (need[0], str(need[1]), need[2]), reverse=True)

    if declared is None:
        print("PROBLEM: no VersionCheckDef checks the version of ilyvion's Laboratory (LAB0002)")
    else:
        print(f"Declared: {show(declared[0])} ({declared[1].relative_to(root)})")
    too_new = [need for need in needs if declared is None or need[0] > declared[0]]
    for version, path, name in too_new:
        print(f"{'PROBLEM: ' if declared else ''}{path.relative_to(root)} uses {name}, which needs {show(version)}")
    print(f"Released: {show(released)}")
    if declared is None or too_new:
        return 1

    base = args.since or declared[0]
    versions = [(version, text) for version, text in changelog if version > base]
    if not versions:
        print(f"Nothing newer than {show(base)} has been released")
        return 0
    print(f"Looking at: everything after {show(base)}")
    print(f"API paths are relative to {source}")
    for version, text in versions:
        print(f"\n## {show(version)}\n\n{text}")
        lines = list(api_lines(api, version, source))
        if lines:
            print("\n### New API\n\n" + "\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
