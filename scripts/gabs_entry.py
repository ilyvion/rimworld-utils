#!/usr/bin/env python3
"""Adds or updates the entries in GABS's config (~/.gabs/config.json) that agents start live sessions of the mods
with.

Usage: scripts/gabs_entry.py [--apply]         the entry of the mod whose scripts link it is called through
       scripts/gabs_entry.py --all [--apply]   every entry there is for a mod that uses rimworld-utils

Without --apply, it only shows what would change. With it, it also writes the config, and keeps the previous one
next to it as config.json.bak-<time>.

What the entries have in common is in gabs-entry.json in rimworld-utils. A mod that differs has a
.vscode/gabs.json with only the differences, which are laid over the shared settings: an object is merged, null
removes a field, and any other value replaces the shared one. For example, for a mod whose ID isn't its folder's
name and that has no DevTools tests:

  {
    "id": "MyModRedux",
    "launchInputs": { "runTests": null, "testFilter": null, "testPlan": null }
  }

Without an "id" there, an entry keeps the ID it has, and a new one gets the folder's name. launchInputs is replaced
as a whole, so an input of a single mod has to be in its gabs.json. Fields that neither file names stay as they are.

--all finds the mods through the entries' workingDir. It leaves alone every entry whose target isn't
<workingDir>/scripts/gabs-launch.sh, or whose scripts folder isn't rimworld-utils'.

Exit codes: 0 nothing to change, or written; 1 there are changes, and --apply wasn't given; 2 usage error, or a file
that can't be used. Nothing is written then.

Tests: scripts/gabs-entry-tests/test_gabs_entry.py
"""

import argparse
import difflib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
SHARED = SCRIPTS.parent / "gabs-entry.json"
LAUNCHER = "scripts/gabs-launch.sh"
MOD_SETTINGS = ".vscode/gabs.json"


class Failure(Exception):
    pass


def load_object(path):
    try:
        value = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError) as error:
        raise Failure(f"can't read {path}: {error}") from error
    if not isinstance(value, dict):
        raise Failure(f"{path} isn't a JSON object")
    return value


def merge(base, changes):
    """A JSON merge patch (RFC 7386)."""
    if not isinstance(changes, dict):
        return changes
    result = dict(base) if isinstance(base, dict) else {}
    for key, value in changes.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = merge(result.get(key), value)
    return result


def in_order_of(value, old):
    """The value with its keys in the order they have in old, so that a diff shows only real changes."""
    if not isinstance(value, dict) or not isinstance(old, dict):
        return value
    keys = [key for key in old if key in value] + [key for key in value if key not in old]
    return {key: in_order_of(value[key], old.get(key)) for key in keys}


def uses_this_repository(mod):
    launcher = mod / LAUNCHER
    return (mod / "About/About.xml").is_file() and launcher.exists() and launcher.samefile(SCRIPTS / "gabs-launch.sh")


def entry_mod(entry):
    """The folder of the mod that the entry is for, or None if the entry isn't managed here."""
    folder = entry.get("workingDir") if isinstance(entry, dict) else None
    if not isinstance(folder, str) or not os.path.isabs(folder):
        return None
    mod = Path(os.path.normpath(folder))
    return mod if entry.get("target") == str(mod / LAUNCHER) and uses_this_repository(mod) else None


def wanted_entry(mod, old_id, old):
    path = mod / MOD_SETTINGS
    differences = load_object(path) if path.exists() else {}
    for field in ("target", "workingDir"):
        if field in differences:
            raise Failure(f"{path} can't set {field}, which follows from the mod's folder")
    game_id = differences.get("id", old_id or mod.name)
    if not isinstance(game_id, str) or not game_id:
        raise Failure(f"the id in {path} isn't a name")

    managed = merge(load_object(SHARED), differences)
    kept = {field: value for field, value in old.items() if (field, value) != ("name", old_id)}
    entry = {"id": game_id, "name": game_id, **kept, **managed}
    for field, value in differences.items():
        if value is None:
            entry.pop(field, None)
    entry |= {"id": game_id, "target": str(mod / LAUNCHER), "workingDir": str(mod)}
    return in_order_of(entry, old)


def with_entry(games, old_id, entry):
    """The games with the entry added, or in the place of the one with the old ID."""
    new_id = entry["id"]
    for other, game in games.items():
        # GABS refuses a config with IDs that differ only in case.
        if other != old_id and other.lower() == new_id.lower():
            raise Failure(
                f"the ID {new_id} of {entry['workingDir']} is taken by the entry {other}, for {game.get('target')}"
            )
    if old_id is None:
        return {**games, new_id: entry}
    return {new_id if key == old_id else key: entry if key == old_id else game for key, game in games.items()}


def show_change(old_id, old, entry):
    new_id = entry["id"]
    print(f"== {f'new entry {new_id}' if old_id is None else new_id if old_id == new_id else f'{old_id} -> {new_id}'}")
    before, after = (
        [] if value is None else json.dumps(value, indent=2, ensure_ascii=False).splitlines()
        for value in (old, entry)
    )
    for line in list(difflib.unified_diff(before, after, lineterm="", n=2))[2:]:
        print(line)


def write(path, text, previous):
    """Replaces the config in one step, since GABS may read it at any time. Returns the backup's path, if any."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".config-", suffix=".tmp")
    try:
        with open(handle, "w", encoding="utf-8") as file:
            file.write(text)
        backup = None
        if previous is not None:
            if path.read_bytes() != previous:
                raise Failure(f"{path} was changed in the meantime; run this again")
            shutil.copymode(path, temporary)
            name = f"{path.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
            backup = path.with_name(name)
            number = 1
            while backup.exists():
                number += 1
                backup = path.with_name(f"{name}-{number}")
            shutil.copy2(path, backup)
        os.replace(temporary, path)
        return backup
    finally:
        Path(temporary).unlink(missing_ok=True)


def run(mod, apply):
    """Updates the entry of the mod, or with None, all that there are."""
    path = (Path.home() / ".gabs/config.json").resolve()
    previous = path.read_bytes() if path.exists() else None
    config = {"version": "1.0", "games": {}} if previous is None else load_object(path)
    old = config.get("games") or {}
    if not isinstance(old, dict) or not all(isinstance(game, dict) for game in old.values()):
        raise Failure(f"{path} has no usable games")

    entries = [(key, folder) for key, game in old.items() if (folder := entry_mod(game))]
    if mod:
        entries = [(key, folder) for key, folder in entries if folder.samefile(mod)]
        if len(entries) > 1:
            raise Failure(f"{path} has several entries for {mod}: {', '.join(key for key, _ in entries)}")
        entries = entries or [(None, mod)]
    else:
        unmanaged = [key for key in old if key not in dict(entries)]
        if unmanaged:
            print(f"Left alone, since they aren't for a mod that uses rimworld-utils: {', '.join(unmanaged)}")

    new = old
    added = []
    changes = []
    for key, folder in entries:
        entry = wanted_entry(folder, key, old.get(key, {}))
        new = with_entry(new, key, entry)
        if entry != old.get(key):
            changes.append((key, old.get(key), entry))
        if entry["id"] not in old:
            added.append(entry["id"])
    if not changes:
        print("Nothing to change.")
        return 0
    for change in changes:
        show_change(*change)
    if not apply:
        print(f"Nothing was written. --apply writes this to {path}.")
        return 1
    config["games"] = new
    backup = write(path, json.dumps(config, indent=2, ensure_ascii=False) + "\n", previous)
    print(f"Wrote {path}." + (f" The previous one is {backup}." if backup else ""))
    if added:
        print(
            f"A GABS server that is already running can start {', '.join(added)}, but its games_tool_detail says "
            "that the game isn't found until the server is restarted."
        )
    return 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, usage=argparse.SUPPRESS
    )
    parser.add_argument("--all", action="store_true", help="update every entry of a mod that uses rimworld-utils")
    parser.add_argument("--apply", action="store_true", help="write the changes")
    args = parser.parse_args()
    # Not resolved, so that a mod's scripts link leads to that mod.
    mod = Path(os.path.abspath(__file__)).parent.parent
    try:
        if not args.all and not uses_this_repository(mod):
            raise Failure(f"{mod} isn't a mod. Call this script through the mod's scripts link, or with --all")
        return run(None if args.all else mod, args.apply)
    except (Failure, OSError) as error:
        print(f"gabs_entry.py: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
