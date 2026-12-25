#!/usr/bin/env python3
"""Checks that every version in a mod's changelogs can be shown in the game's update popup.

Usage: scripts/changelog_lint.py [FILE...]

With no FILE, checks CHANGELOG.md in the project root and the translated changelogs that git doesn't
ignore (Languages/<language>/ChangeLogs/*.md in any load folder). It finds the project from its own
path, so call it through the project's scripts symlink (scripts/changelog_lint.py).

Reports each:
  second-level header that is neither '## [Unreleased]' nor a version with a date
  date that doesn't exist, such as 2025-02-30
  version listed more than once in the same file
  released version without entries, and subsection ('### Fixed') without entries
  subsection header without a space after '###'
  file without any version or Unreleased header

The accepted formats are those of ilyvion.Laboratory's ChangeLogParser, which skips what it can't read
without telling the author. Keep the patterns below the same as the ones there.

Exit codes: 0 no problems; 1 problems found; 2 usage error or unreadable file.
"""

import os
import re
import subprocess
import sys
from datetime import datetime

VERSION_HEADER_RE = re.compile(
    r"^##(?:\s*\[(?P<bracketed>[^\]]+)\]|\s+(?P<bare>v?\d\S*))"
    r"\s*-?\s*(?P<date>\d{4}-\d{2}-\d{2})?\s*(?:\[YANKED\]\s*)?$",
    re.IGNORECASE,
)
SUBSECTION_HEADER_RE = re.compile(r"^###\s+(?P<header>.+?)\s*$")
BULLET_RE = re.compile(r"^\s*[-*+]\s+(?P<text>.+?)\s*$")

# Wider than what the parser accepts, to find the headers that it would read as text.
SECTION_LIKE_RE = re.compile(r"^\s*##(?!#)")
SUBSECTION_LIKE_RE = re.compile(r"^\s*###(?!#)")
# The header that unreleased_changelog.sh looks for.
UNRELEASED_RE = re.compile(r"^## \[?Unreleased\]?\s*$")

TRANSLATED_PATHSPEC = ":(glob)**/Languages/*/ChangeLogs/*.md"


def lint(text):
    """Returns the problems in a changelog as (line number, message), in line order."""
    problems = []
    first_lines = {}
    has_section = False
    # The line and description of a header that has no entries below it so far.
    empty_section = None
    empty_subsection = None

    def end_subsection():
        nonlocal empty_subsection
        if empty_subsection:
            problems.append(empty_subsection)
        empty_subsection = None

    def end_section():
        nonlocal empty_section
        end_subsection()
        if empty_section:
            problems.append(empty_section)
        empty_section = None

    for number, line in enumerate(re.split(r"\r\n|\r|\n", text), start=1):
        if SECTION_LIKE_RE.match(line):
            end_section()
            has_section = True
            if UNRELEASED_RE.match(line):
                continue

            match = VERSION_HEADER_RE.match(line)
            if not match or not match["date"]:
                problems.append(
                    (
                        number,
                        f"'{line.strip()}' is neither '## [Unreleased]' nor a version with a date, "
                        "such as '## [1.0.0] - 2025-01-31'",
                    )
                )
                continue

            version = match["bracketed"] or match["bare"]
            try:
                datetime.strptime(match["date"], "%Y-%m-%d")
            except ValueError:
                problems.append((number, f"the date of {version}, {match['date']}, doesn't exist"))
            if version in first_lines:
                problems.append((number, f"{version} is already on line {first_lines[version]}"))
            first_lines.setdefault(version, number)
            empty_section = (number, f"{version} has no entries")
        elif SUBSECTION_LIKE_RE.match(line):
            end_subsection()
            match = SUBSECTION_HEADER_RE.match(line)
            if match:
                empty_subsection = (number, f"the subsection '{match['header']}' has no entries")
            else:
                problems.append(
                    (number, f"'{line.strip()}' isn't a subsection header, such as '### Fixed'")
                )
        elif BULLET_RE.match(line):
            empty_section = None
            empty_subsection = None
    end_section()

    if not has_section:
        problems.append((1, "there is no version or Unreleased header"))
    return sorted(problems)


def default_files():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    listed = subprocess.run(
        ["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
        + ["--deduplicate", "--", TRANSLATED_PATHSPEC],
        check=True,
        stdout=subprocess.PIPE,
    ).stdout
    names = ["CHANGELOG.md"]
    names += [
        name
        for name in sorted(os.fsdecode(listed).split("\0"))
        # A deleted file is listed until its removal is staged.
        if name and os.path.exists(os.path.join(root, name))
    ]
    return [os.path.relpath(os.path.join(root, name)) for name in names]


def main(args):
    if any(arg.startswith("-") for arg in args):
        print(__doc__.strip(), file=sys.stderr)
        return 0 if args[0] in ("-h", "--help") else 2

    found = False
    try:
        files = args or default_files()
        for file in files:
            with open(file, "rb") as stream:
                text = stream.read().decode("utf-8-sig", errors="replace")
            for number, message in lint(text):
                found = True
                print(f"{file}:{number}: {message}")
                if os.environ.get("GITHUB_ACTIONS") == "true":
                    print(f"::error file={file},line={number},title=Changelog::{message}")
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if not found:
        print(f"No problems found in {', '.join(files)}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
