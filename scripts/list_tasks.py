#!/usr/bin/env python3
"""Lists the open tasks in Markdown task files, or with --completed the completed ones.

Usage: scripts/list_tasks.py [--completed] [FILE...]

With no FILE, reads the reports in the project root (.md files with a '<!-- report: ... -->' marker or with
entries like OPP-014), and the other files named *BUG*, *OPPORTUNIT*, *ISSUE*, *TODO*, *PERF* or *LOG*,
except README.md, CHANGELOG.md and CLAUDE*.md. It finds the project from its own path, so call it through
the project's scripts symlink (scripts/list_tasks.py).

A task is one of:
  a heading starting with an ID    ### OPP-014 [category] Title, ## BO-3: Title, ## 1. Title
  a table row starting with an ID  | BUG-2 | Medium | ... |
  a checkbox                       - [ ] Title

A task is completed if its ID is prefixed with ✅ or its box is ticked. One marked ❌ (declined) or
dismissed (under a 'Dismissed' heading, or in a table with a 'dismissed' column) is neither.

The parser is ~/.claude/scripts/report/reportlib.py, which this needs.

Exit codes: 0 success (also when nothing matches); 2 usage error, unreadable file or missing parser.
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.expanduser("~/.claude/scripts/report"))
try:
    import reportlib
except ImportError:
    sys.exit("error: ~/.claude/scripts/report/reportlib.py is missing (it is in the dot-claude repository)")

CHECKBOX_RE = re.compile(r"^[ \t]*[-*+][ \t]+\[(?P<box>[ xX])\][ \t]+(?P<rest>.*)")


def tasks(doc):
    """[(line number, state, text)] in file order; state is one of reportlib's or, for a box, open or completed."""
    found = []
    for e in doc.entries:
        category = f"[{e.category}] " if e.category else ""
        separator = " | " if e.kind == "table" else " "
        found.append((e.start + 1, e.state, f"{e.id}{separator}{category}{e.title} {e.flags}".strip()))
    for number, line in enumerate(doc.lines, 1):
        box = None if doc.fenced[number - 1] else CHECKBOX_RE.match(line)
        if box:
            found.append((number, "open" if box["box"] == " " else "completed", box["rest"].strip()))
    return sorted(found)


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
    try:
        for path in args.files or reportlib.task_files(root):
            found = [(n, text) for n, state, text in tasks(reportlib.Document.read(path)) if state == wanted]
            if not found:
                continue
            total += len(found)
            print(f"{os.path.relpath(path)} ({len(found)})")
            for number, text in found:
                print(f"  {number}: {text if len(text) <= 140 else text[:139] + '…'}")
    except reportlib.ReportError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(f"{total} {wanted} task{'' if total == 1 else 's'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
