#!/usr/bin/env python3
"""Finds the user's own mods that another mod needs or is launched with, so build.sh can install them.

Usage: own_mods.py <mod> <version> [--mod-list <ModsConfig.xml>] [--plan <name>]...

Own mods are the git repositories next to <mod> that are built with these scripts. Prints one line
for each that supports RimWorld <version>, as `<kind><tab><folder>`:

  needed   one of <mod>'s own dependencies in its About.xml (not the dependencies' dependencies)
  listed   any other that is named in the --mod-list file or in a DevTools test plan <name>

Exit codes: 0 done, 2 usage error.
"""

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from smoke_mods import dependencies, ids, package_id, read_about


def own_mods(mod):
    """The own mods next to a mod, as {package ID: (folder, root of About.xml)}."""
    found = {}
    for folder in sorted(mod.parent.iterdir()):
        # In a linked git worktree, a second copy of a mod, .git is a file.
        if folder == mod or not (folder / ".git").is_dir():
            continue
        if not all(
            (folder / name).is_file()
            for name in ("scripts/build.sh", ".vscode/build_config.sh")
        ):
            continue
        about = read_about(folder)
        if about is not None and package_id(about):
            found.setdefault(package_id(about), (folder, about))
    return found


def names_in(file):
    """The text of every <li> in a mod list or test plan, in lower case."""
    try:
        return [(li.text or "").strip().lower() for li in ET.parse(file).iter("li")]
    except (OSError, ET.ParseError):
        return []


def plan_file(mod, name):
    """The file of the test plan with a name, which DevTools matches in any case."""
    for file in sorted((mod / "TestPlans").rglob("*.xml")):
        try:
            found = ET.parse(file).getroot().find(".//name")
        except (OSError, ET.ParseError):
            continue
        if found is not None and (found.text or "").strip().lower() == name.lower():
            return file
    return None


def main():
    parser = argparse.ArgumentParser(usage=__doc__)
    parser.add_argument("mod", type=lambda text: Path(text).resolve())
    parser.add_argument("version")
    parser.add_argument("--mod-list", type=Path)
    parser.add_argument("--plan", action="append", default=[])
    args = parser.parse_args()

    about = read_about(args.mod)
    if about is None:
        return 0
    wanted = dict.fromkeys(dependencies(about, args.version), "needed")
    listed = names_in(args.mod_list) if args.mod_list else []
    for plan in args.plan:
        if file := plan_file(args.mod, plan):
            listed += names_in(file)
    for name in listed:
        wanted.setdefault(name, "listed")
    wanted.pop(package_id(about), None)

    available = own_mods(args.mod)
    for name, kind in wanted.items():
        if name in available:
            folder, its_about = available[name]
            if args.version in ids(its_about.find("supportedVersions")):
                print(f"{kind}\t{folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
