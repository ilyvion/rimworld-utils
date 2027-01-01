#!/usr/bin/env python3
"""The parts of making a Steam Workshop change note that release_mod.yml and the local scripts share,
and the check of a Workshop description's size. steam_workshop_update.py imports the latter.

Usage: scripts/steam_change_note.py prepare|finish [<tag>]|check|check-description

Each command reads stdin:
  prepare            prints changelog Markdown made ready for steamdown, which converts it to Steam markup
  finish             prints steamdown's markup without the indentation it puts before each [*], below a
                     header with the release's tag if one is given
  check              prints the finished markup's size, and a warning to stderr for each reason why Steam
                     would reject it as a change note
  check-description  prints the size of a SteamDescription.txt as steam_workshop_update.py sends it, and
                     a warning to stderr if it is over Steam's limit

Exit codes:
  0  no problems
  1  a check found a problem
  2  usage error
"""

import re
import sys

# The most bytes of UTF-8 that a change note or a description can have. Steamworks' limit for both is
# 8000 (k_cchPublishedDocumentChangeDescriptionMax and k_cchPublishedDocumentDescriptionMax), and the
# buffer of that size that it returns a description in also holds a terminating null.
LIMIT = 7999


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


def finish(markup: str, tag: str = "") -> str:
    """Drops the indentation before each [*], which counts toward the limit, and puts the tag above the notes."""
    header = f"[h2]{tag}[/h2]\n\n" if tag else ""
    return header + re.sub(r"(?m)^[^\S\n]+\[\*\]", "[*]", markup)


def fits(text: str, kind: str) -> bool:
    size = len(text.encode())
    print(f"{size} bytes (limit {LIMIT})")
    if size > LIMIT:
        print(f"warning: {size - LIMIT} bytes over Steam's {kind} limit", file=sys.stderr)
        return False
    return True


def normalize_description(text: str) -> str:
    """Returns the description as steam_workshop_update.py sends and compares it.

    Steam can return a description with LF or CRLF line endings, and without trailing whitespace.
    """
    return text.replace("\r\n", "\n").rstrip()


def check_description(text: str) -> bool:
    return fits(normalize_description(text), "description")


def check(markup: str) -> bool:
    # The line break that ends the input isn't part of the change note.
    ok = fits(markup.removesuffix("\n"), "change note")
    if '"' in markup:
        print(
            "warning: the markup contains a double quote, which would fail the Steam upload",
            file=sys.stderr,
        )
        ok = False
    return ok


def main() -> int:
    command, *arguments = sys.argv[1:] or [""]
    known = command in ("prepare", "finish", "check", "check-description")
    if not known or len(arguments) > (command == "finish"):
        print(__doc__, file=sys.stderr)
        return 2
    text = sys.stdin.buffer.read().decode()
    if command == "check":
        return 0 if check(text) else 1
    if command == "check-description":
        return 0 if check_description(text) else 1
    converted = prepare(text) if command == "prepare" else finish(text, *arguments)
    sys.stdout.buffer.write(converted.encode())
    return 0


if __name__ == "__main__":
    sys.exit(main())
