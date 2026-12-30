#!/usr/bin/env python3
"""Checks that players have had time to get the ilyvion's Laboratory version that a mod requires.

Usage: scripts/check_laboratory_release.py

The mod is the one whose scripts symlink it is called through, whatever the current folder. It reads the
version from the VersionCheckDef in Common/Defs or Defs, and looks up when it was released on GitHub. Steam takes a while to give players an update; until then, a mod
that requires it shows them the 'version check mismatch' dialog.

LABORATORY_RELEASES_URL in the environment replaces the URL that the version's tag is appended to.

Exit codes:
  0  the version was released at least 24 hours ago, or the mod doesn't require one
  1  it was released less than 24 hours ago, or isn't released
  2  the release couldn't be looked up
  4  usage error

Tests: scripts/bump-version-tests/laboratory.sh
"""

import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

RELEASES_URL = "https://api.github.com/repos/ilyvion/ilyvion-laboratory/releases/tags/"
WAIT = timedelta(hours=24)


def required_version(root):
    """The highest version that a VersionCheckDef asks for, by the rules of LaboratoryVersionAnalyzer."""
    versions = []
    for folder in ("Common/Defs", "Defs"):
        for file in sorted((root / folder).rglob("*.xml")):
            try:
                document = ET.parse(file)
            except ET.ParseError:
                continue
            for check in document.iter("ilyvion.Laboratory.VersionCheckDef"):
                mod_id = check.findtext("modId", "ilyvion.laboratory").strip().lower()
                if check.get("Abstract", "").strip().lower() == "true" or mod_id != "ilyvion.laboratory":
                    continue
                numbers = [check.findtext(f"{part}Version", "").strip() for part in ("major", "minor", "build")]
                numbers[2] = numbers[2] or "0"
                if all(number.isdecimal() for number in numbers):
                    versions.append(tuple(map(int, numbers)))
    return max(versions, default=None)


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    if len(sys.argv) > 1:
        print(f"Unknown argument: {sys.argv[1]}", file=sys.stderr)
        return 4
    # The folder that the scripts link is in: abspath doesn't follow links.
    mod = Path(os.path.abspath(__file__)).parent.parent
    if not (mod / "About/About.xml").is_file():
        print(
            f"{mod} isn't a mod (it has no About/About.xml). Call this script through the mod's link: "
            "<mod>/scripts/check_laboratory_release.py",
            file=sys.stderr,
        )
        return 4

    version = required_version(mod)
    if version is None:
        print("The mod doesn't require a version of ilyvion's Laboratory.")
        return 0
    name = f"ilyvion's Laboratory v{'.'.join(map(str, version))}, which the mod requires,"
    url = os.environ.get("LABORATORY_RELEASES_URL", RELEASES_URL) + f"v{'.'.join(map(str, version))}"
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            published = datetime.fromisoformat(json.load(response)["published_at"])
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"{name} isn't released.")
            return 1
        print(f"Couldn't look up when {name} was released: {e}")
        return 2
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"Couldn't look up when {name} was released: {e}")
        return 2

    ready = published + WAIT
    if datetime.now(timezone.utc) < ready:
        print(
            f"{name} was released less than 24 hours ago, on {published.astimezone():%Y-%m-%d at %H:%M}. Until "
            "Steam has updated it, players get the 'version check mismatch' dialog. The 24 hours are over on "
            f"{ready.astimezone():%Y-%m-%d at %H:%M}."
        )
        return 1
    print(f"{name} was released on {published.astimezone():%Y-%m-%d}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
