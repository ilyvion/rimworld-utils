#!/usr/bin/env python3
"""Replaces the Lib.GAB.dll in the 1.6 files of the installed RimBridgeServer with a fixed version.

The one it ships for 1.6 counts a message's length in characters where GABS counts bytes, so a tool call with
non-ASCII arguments gets no answer, and later calls can get lost. gabs-launch.sh runs this script before every
live session on 1.6, because an update from the Workshop can bring the broken file back.

It changes the Workshop's copy and the one in the Mods folder, and only if the file is exactly the known broken
one. The fixed file is the netstandard2.0 build of Lib.GAB 1.0.7, from the NuGet package folder or else
downloaded from nuget.org.

Usage: fix_rimbridge.py <steamapps/common folder>

Exit codes: 0 done or nothing to do, 1 a broken file couldn't be replaced, 2 usage error.

Tests: scripts/fix-rimbridge-tests/test_fix_rimbridge.py
"""

import hashlib
import io
import os
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

COPIES = ("../workshop/content/294100/3727949765", "RimWorld/Mods/RimBridgeServer")
LIBRARY = "1.6/Assemblies/Lib.GAB.dll"

BROKEN = "c06a5e04c12a477b8a0f7301178547e3ffad1e481e45ab8c0e840eaec95f70ee"
FIXED = "4fa45b6ee319093548cb66621e456143ecadb68f81773705550e328633570fc6"
FIXED_VERSION = "1.0.7"
FIXED_FILE = "lib/netstandard2.0/Lib.GAB.dll"
URL = f"https://api.nuget.org/v3-flatcontainer/lib.gab/{FIXED_VERSION}/lib.gab.{FIXED_VERSION}.nupkg"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def fixed_library():
    """Returns the fixed file's contents."""
    packages = Path(os.environ.get("NUGET_PACKAGES") or Path.home() / ".nuget/packages")
    cached = packages / "lib.gab" / FIXED_VERSION / FIXED_FILE
    if cached.is_file() and sha256(data := cached.read_bytes()) == FIXED:
        return data
    with urllib.request.urlopen(URL, timeout=20) as response:
        package = response.read()
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        data = archive.read(FIXED_FILE)
    if sha256(data) != FIXED:
        raise ValueError(f"{URL} doesn't have the expected {FIXED_FILE}")
    return data


def replace(path, data):
    """Replaces a file in one step, so that a game never reads half of it."""
    mode = path.stat().st_mode
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".Lib.GAB-", delete=False) as file:
        try:
            file.write(data)
            file.close()
            os.chmod(file.name, mode)
            os.replace(file.name, path)
        except BaseException:
            os.unlink(file.name)
            raise


def fix(common):
    broken = []
    for copy in COPIES:
        path = Path(os.path.normpath(common / copy / LIBRARY))
        if not path.is_file():
            continue
        found = sha256(path.read_bytes())
        if found == BROKEN:
            broken.append(path)
        elif found != FIXED:
            print(f"Left an unknown version of Lib.GAB alone: {path}")
    if broken:
        data = fixed_library()
        for path in broken:
            replace(path, data)
            print(f"Replaced RimBridgeServer's Lib.GAB with {FIXED_VERSION}: {path}")


def main():
    if len(sys.argv) != 2:
        print("Usage: fix_rimbridge.py <steamapps/common folder>", file=sys.stderr)
        return 2
    try:
        fix(Path(sys.argv[1]))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(
            f"Could not fix RimBridgeServer's Lib.GAB for 1.6, so use only ASCII in tool arguments: {error}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
