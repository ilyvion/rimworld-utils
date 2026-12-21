#!/usr/bin/env python3
"""Lists the open tasks in Markdown task files, or with --completed the completed ones.

Usage: scripts/list_tasks.py [--completed] [FILE...]

With no FILE, reads the *BUG*, *OPPORTUNIT*, *ISSUE*, *TODO*, *PERF* and *LOG* .md files (except
CHANGELOG.md) in the project root. It finds the project from its own path, so call it through the
project's scripts symlink (scripts/list_tasks.py).

A task is one of:
  a heading starting with an ID    ### OPP-014 [category] Title, ## BO-3: Title, ## 1. Title
  a table row starting with an ID  | BUG-2 | Medium | ... |
  a checkbox                       - [ ] Title

A task is completed if its ID is prefixed with ✅ or its box is ticked. One marked ❌ (declined) is
neither open nor completed, and table rows under a 'Dismissed' heading are not tasks.

Exit codes: 0 success (also when nothing matches); 2 usage error or unreadable file.
"""

import argparse
import fnmatch
import os
import re
import sys

PATTERNS = ("*BUG*.md", "*OPPORTUNIT*.md", "*ISSUE*.md", "*TODO*.md", "*PERF*.md", "*LOG*.md")

MARKS = r"(?P<marks>(?:[✅❌]\ufe0f?\s*)*)"
# An ID, optionally wrapped in [], ** or backticks. A bare number needs a following '.', ':' or ')'.
ID = r"(?:\[|\*\*|`)?(?P<id>[A-Za-z][A-Za-z0-9]*-\d+|\d+(?=[.:)]))(?:\]|\*\*|`)?"

HEADING_TASK_RE = re.compile(rf"^#{{1,6}}[ \t]+{MARKS}{ID}(?=[\s:.)]|$)(?P<rest>.*)")
TABLE_TASK_RE = re.compile(rf"^\|[ \t]*{MARKS}{ID}[ \t]*\|(?P<rest>.*)")
CHECKBOX_RE = re.compile(r"^[ \t]*[-*+][ \t]+\[(?P<box>[ xX])\][ \t]+(?P<rest>.*)")
HEADING_RE = re.compile(r"^(?P<hashes>#{1,6})[ \t]+(?P<title>.*)")


def tasks(lines):
    """Yields (line number, state, text); state is 'open', 'completed' or 'declined'."""
    in_fence = False
    dismissed_level = None  # heading level of the enclosing 'Dismissed' section
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if in_fence:
            continue

        heading = HEADING_RE.match(line)
        if heading:
            level = len(heading["hashes"])
            if dismissed_level is not None and level <= dismissed_level:
                dismissed_level = None
            if dismissed_level is None and heading["title"].lower().startswith("dismissed"):
                dismissed_level = level

        checkbox = CHECKBOX_RE.match(line)
        if checkbox:
            state = "open" if checkbox["box"] == " " else "completed"
            yield number, state, checkbox["rest"].strip()
            continue

        match = HEADING_TASK_RE.match(line)
        if match:
            text = f"{match['id']} {match['rest'].lstrip(' \t:.)')}"
        elif dismissed_level is None and (match := TABLE_TASK_RE.match(line)):
            cells = (cell.strip() for cell in match["rest"].split("|"))
            text = " | ".join([match["id"], *(cell for cell in cells if cell)])
        else:
            continue

        if "✅" in match["marks"]:
            state = "completed"
        elif "❌" in match["marks"]:
            state = "declined"
        else:
            state = "open"
        yield number, state, text.strip()


def default_files(root):
    return sorted(
        os.path.join(root, name)
        for name in os.listdir(root)
        if name != "CHANGELOG.md"
        and any(fnmatch.fnmatchcase(name, pattern) for pattern in PATTERNS)
    )


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--completed", action="store_true", help="list completed tasks instead")
    parser.add_argument("files", nargs="*", metavar="FILE")
    args = parser.parse_args()

    wanted = "completed" if args.completed else "open"
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    total = 0
    for path in args.files or default_files(root):
        try:
            with open(path, encoding="utf-8") as file:
                lines = file.read().splitlines()
        except (OSError, UnicodeError) as error:
            print(f"error: {path}: {error}", file=sys.stderr)
            return 2

        found = [(number, text) for number, state, text in tasks(lines) if state == wanted]
        if not found:
            continue
        total += len(found)
        print(f"{os.path.relpath(path)} ({len(found)})")
        for number, text in found:
            if len(text) > 140:
                text = text[:139] + "…"
            print(f"  {number}: {text}")

    print(f"{total} {wanted} task{'' if total == 1 else 's'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
