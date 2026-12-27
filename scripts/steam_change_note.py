#!/usr/bin/env python3
"""The parts of making a Steam Workshop change note that release_mod.yml and the local scripts share.

Usage: scripts/steam_change_note.py prepare|finish|check

Each command reads stdin:
  prepare  prints changelog Markdown made ready for steamdown, which converts it to Steam markup
  finish   prints steamdown's markup without the indentation it puts before each [*]
  check    prints the finished markup's size, and a warning to stderr for each reason why Steam would
           reject it as a change note

Exit codes:
  0  no problems
  1  check found a problem
  2  usage error
"""

import re
import sys

# Steam's limit on a change note, in bytes.
LIMIT = 8000


def bold(match: re.Match[str]) -> str:
    escaped = re.sub(r"([\\`*_{}\[\]()#+\-.!|~<>:@])", r"\\\1", match.group(2))
    return f"[b]{escaped}[/b]"


def prepare(markdown: str) -> str:
    """Turns inline code into [b]...[/b].

    steamdown turns inline code into a block-level [code] element, which breaks the surrounding
    sentence onto separate lines on Steam. Steam has no inline code, and steamdown passes [b] through
    as text. Markdown punctuation inside is backslash-escaped so steamdown keeps it literal instead of
    parsing it (e.g. __result) or autolinking it (e.g. http://localhost).
    """
    return re.sub(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", bold, markdown)


def finish(markup: str) -> str:
    """Drops the indentation before each [*], which counts toward the limit."""
    return re.sub(r"(?m)^[^\S\n]+\[\*\]", "[*]", markup)


def check(markup: str) -> bool:
    size = len(markup.encode())
    print(f"{size} bytes (limit {LIMIT})")
    ok = True
    if size > LIMIT:
        print(f"warning: {size - LIMIT} bytes over Steam's change note limit", file=sys.stderr)
        ok = False
    if '"' in markup:
        print(
            "warning: the markup contains a double quote, which would fail the Steam upload",
            file=sys.stderr,
        )
        ok = False
    return ok


def main() -> int:
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command not in ("prepare", "finish", "check"):
        print(__doc__, file=sys.stderr)
        return 2
    text = sys.stdin.buffer.read().decode()
    if command == "check":
        return 0 if check(text) else 1
    converted = prepare(text) if command == "prepare" else finish(text)
    sys.stdout.buffer.write(converted.encode())
    return 0


if __name__ == "__main__":
    sys.exit(main())
