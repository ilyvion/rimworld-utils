#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["beautifulsoup4==4.15.0"]
# ///
"""Converts HTML to Steam's BBCode-like markup and prints it.

It's useful for converting the HTML version of a mod's Workshop description back into a format that can
be used in Steam's text fields. Tags that Steam's markup has no equivalent for are replaced with their
content.

Usage: scripts/html_to_steam.py <HTML file>

Exits with 1 on a usage error and with 2 if the file can't be read.

Tests: scripts/steam-tools-tests/test_html_to_steam.py
"""

import re
import sys

from bs4 import BeautifulSoup
from bs4.element import PreformattedString

MARKUP_TAGS = {
    "b": "b",
    "strong": "b",
    "i": "i",
    "em": "i",
    "u": "u",
    "s": "strike",
    "strike": "strike",
    "h1": "h1",
    "h2": "h2",
    "h3": "h3",
    "ul": "list",
    "ol": "olist",
    "table": "table",
    "tr": "tr",
    "th": "th",
    "td": "td",
    "code": "code",
    "blockquote": "quote",
}
# Stands for the start or end of a paragraph until the whole text is there. HTML can't contain it.
PARAGRAPH = "\0"


def convert(node):
    if isinstance(node, PreformattedString):  # comments, doctypes and the like
        return ""
    if node.name is None:  # text node
        return str(node)
    if node.name == "br":
        return "\n"
    if node.name == "hr":
        return "[hr][/hr]"
    if node.name == "img":
        return f"[img]{node['src']}[/img]" if node.get("src") else ""

    content = "".join(convert(child) for child in node.children)
    if node.name == "p":
        return f"{PARAGRAPH}{content}{PARAGRAPH}"
    if node.name == "a" and node.has_attr("href"):
        return f"[url={node['href']}]{content}[/url]"
    if node.name == "li":
        return f"[*]{content.strip(PARAGRAPH)}"
    if node.name in MARKUP_TAGS:
        tag = MARKUP_TAGS[node.name]
        return f"[{tag}]{content.strip(PARAGRAPH)}[/{tag}]"
    return content


def html_to_steam(html):
    markup = "".join(convert(child) for child in BeautifulSoup(html, "html.parser").contents)
    return re.sub(rf"\s*{PARAGRAPH}[\s{PARAGRAPH}]*", "\n\n", markup).strip()


def main():
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <HTML file>", file=sys.stderr)
        return 1

    path = sys.argv[1]
    try:
        with open(path, encoding="utf-8") as f:
            html = f.read()
    except (OSError, UnicodeDecodeError) as error:
        print(f"Error reading {path}: {error}", file=sys.stderr)
        return 2

    print(html_to_steam(html))
    return 0


if __name__ == "__main__":
    sys.exit(main())
