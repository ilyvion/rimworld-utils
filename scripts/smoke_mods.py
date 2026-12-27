#!/usr/bin/env python3
"""Works out the mod list of a smoke run, and finds the tested mod's own About.xml errors in its log.

Usage:
  smoke_mods.py id <mod>
      Prints the package ID in the mod folder's About/About.xml.
  smoke_mods.py config <mod> <helper-id> <version> <game> <folder>...
      Prints a ModsConfig.xml for RimWorld <version> with, in load order: the mods that <mod> needs and
      that load before Core, the helper mod, Core and the expansions in <game>/Data, the other mods
      <mod> needs, and <mod>. The mods it needs are its About.xml's dependencies, and theirs, looked
      up in each <folder> in turn.
  smoke_mods.py about-errors <Player.log> <package-id>
      Prints each error the game logged about a field in the About.xml of the mod with that ID.

Exit codes: 0 done, 1 a mod can't be found or used (the reason is on stderr), 2 usage error.
"""

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

CORE = "ludeon.rimworld"
# In load order, which is also the order they were released in.
EXPANSIONS = ["royalty", "ideology", "biotech", "anomaly", "odyssey"]


class ModError(Exception):
    pass


def read_about(folder):
    """The root of a mod's About.xml, or None if it has none that can be read."""
    try:
        return ET.parse(folder / "About/About.xml").getroot()
    except (OSError, ET.ParseError):
        return None


def package_id(about):
    return (about.findtext("packageId") or "").strip().lower()


def ids(element):
    return (
        [] if element is None else [(li.text or "").strip().lower() for li in element]
    )


def dependencies(about, version):
    """The package IDs a mod says it needs. A list for the version replaces the general one."""
    found = about.find(f"modDependenciesByVersion/v{version}")
    if found is None:
        found = about.find("modDependencies")
    return [] if found is None else [package_id(li) for li in found]


def missing_version(folder, version):
    """Whether none of the version folders that LoadFolders.xml names for this version exist."""
    try:
        load_folders = ET.parse(folder / "LoadFolders.xml").getroot()
    except (OSError, ET.ParseError):
        return False
    named = [
        li.text.strip().strip("/")
        for li in load_folders.iterfind(f"v{version}/li")
        if li.text and not li.attrib
    ]
    versions = [name for name in named if re.fullmatch(r"\d+\.\d+", name)]
    return bool(versions) and not any((folder / name).is_dir() for name in versions)


def installed_mods(folders):
    """Every mod in the folders, by package ID. The first folder that has a mod wins."""
    mods = {}
    for folder in folders:
        for about_file in sorted(Path(folder).glob("*/About/About.xml")):
            mod = about_file.parent.parent
            about = read_about(mod)
            if about is not None and package_id(about):
                mods.setdefault(package_id(about), (mod, about))
    return mods


def official_content(game):
    """The package IDs of Core and the expansions the game has, in load order."""
    found = {
        package_id(about)
        for about_file in (game / "Data").glob("*/About/About.xml")
        if (about := read_about(about_file.parent.parent)) is not None
    }
    if CORE not in found:
        raise ModError(f"No Core in {game}/Data")
    ordered = [CORE] + [f"{CORE}.{name}" for name in EXPANSIONS]
    return [name for name in ordered if name in found] + sorted(found - set(ordered))


def mod_list(mod, helper, version, game, folders):
    about = read_about(mod)
    if about is None or not package_id(about):
        raise ModError(f"No About/About.xml with a packageId in {mod}")
    tested = package_id(about)
    official = official_content(game)
    installed = installed_mods(folders)
    before_core, after_core, visited = [], [], {tested}

    def add_dependencies(of_about, of_name):
        for name in dependencies(of_about, version):
            if name in visited or name in official:
                continue
            visited.add(name)
            if name.startswith(f"{CORE}."):
                raise ModError(
                    f"{of_name} needs {name}, which RimWorld {version} doesn't have here"
                )
            if name not in installed:
                raise ModError(f"{of_name} needs {name}, which isn't installed")
            folder, dependency = installed[name]
            if missing_version(folder, version):
                raise ModError(
                    f"{of_name} needs {name}, but {folder} was installed without its files for"
                    f" RimWorld {version}. If it is one of your own mods, running"
                    " `OBJ_DIR=obj/agent scripts/build_all.sh` in it installs every version."
                )
            add_dependencies(dependency, name)
            early = CORE in ids(dependency.find("loadBefore"))
            (before_core if early else after_core).append(name)

    add_dependencies(about, tested)
    return [*before_core, helper.lower(), *official, *after_core, tested], official[1:]


def mods_config(game, active, expansions):
    # Without the byte order mark and carriage return. The game resets a config of another version.
    version = (game / "Version.txt").read_text(encoding="utf-8-sig").strip()
    root = ET.Element("ModsConfigData")
    ET.SubElement(root, "version").text = version
    for tag, names in (("activeMods", active), ("knownExpansions", expansions)):
        element = ET.SubElement(root, tag)
        for name in names:
            ET.SubElement(element, "li").text = name
    ET.indent(root)
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(
        root, encoding="unicode"
    )


def about_errors(log, tested):
    """The first line of each different error about a field in the tested mod's About.xml."""
    errors = {}
    for match in re.finditer(
        r"^(XML error: .*? in type ModMetaData\w*)\. Context: (.*?</ModMetaData>)",
        log,
        re.S | re.M,
    ):
        # The first <packageId> can be a dependency's.
        metadata = re.sub(r"<(modDependencies\w*)>.*?</\1>", "", match[2], flags=re.S)
        found = re.search(r"<packageId>\s*(.*?)\s*</packageId>", metadata, re.S)
        if found and found[1].lower() == tested.lower():
            errors.setdefault(match[1])
    return list(errors)


def main(args):
    try:
        match args:
            case ["id", mod]:
                about = read_about(Path(mod))
                if about is None or not package_id(about):
                    raise ModError(f"No About/About.xml with a packageId in {mod}")
                print(package_id(about))
            case ["config", mod, helper, version, game, *folders] if folders:
                game = Path(game)
                print(
                    mods_config(
                        game, *mod_list(Path(mod), helper, version, game, folders)
                    )
                )
            case ["about-errors", log, tested]:
                text = Path(log).read_text(encoding="utf-8", errors="replace")
                for error in about_errors(text, tested):
                    print(error)
            case _:
                print(__doc__.strip(), file=sys.stderr)
                return 2
    except ModError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
