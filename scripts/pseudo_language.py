#!/usr/bin/env python3
"""Writes a pseudo-language into an installed mod: Languages/Pseudo next to every Languages/English.

Its texts are the English ones with accents, about 40% longer, and between « and ». Placeholders ({0}), tags
(<b>, (*Name)), line breaks and the symbols of grammar rules stay as they are. build.sh runs this script when
lang_pseudo.sh has selected the language.

Usage: pseudo_language.py <installed mod folder>

Exit codes: 0 done, 1 an English file isn't valid XML (the others are still written), 2 usage error.

Tests: scripts/lang-pseudo-tests/test_lang_pseudo.py
"""

import re
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NAME = "Pseudo"

# Letters of languages that RimWorld is translated into, so its fonts have them.
ACCENTS = str.maketrans(
    "acdegilnorstuyzACDEGILNORSTUYZ", "áčďéğíĺňóřšťúýžÁČĎÉĞÍĹŇÓŘŠŤÚÝŽ"
)

# What isn't text, besides placeholders: \n as the game's files write it, rich text and colored text tags,
# the symbols and rule names of grammar rules, and links.
SYNTAX = re.compile(
    r"\\n|<[^<>]*>|\([*/][^)]*\)|\[\w+\]|^\s*[\w.]+(?:\([^)]*\))?->|https?://\S+"
)


def split(text):
    """Yields the parts of a text, each with whether it is text to change."""
    start = i = 0
    while i < len(text):
        end = i
        if text[i] == "{":
            depth = 0
            for end in range(i, len(text)):
                depth += {"{": 1, "}": -1}.get(text[end], 0)
                if depth == 0:
                    break
            end += 1
        elif match := SYNTAX.match(text, i):
            end = match.end()
        if end == i:
            i += 1
            continue
        yield text[start:i], True
        yield text[i:end], False
        start = i = end
    yield text[start:], True


def pseudo(text):
    """The pseudo-language's version of an English text."""
    # The game takes TODO as a text that isn't translated.
    if not text.strip() or text == "TODO":
        return text
    result = []
    missing = 0.0
    for part, is_text in split(text):
        if not is_text:
            result.append(part)
            continue
        for char in part:
            result.append(char.translate(ACCENTS))
            missing += 0.4
            if char in "aeiouAEIOU":
                extra = min(2, round(missing))
                result.append(char.lower().translate(ACCENTS) * extra)
                missing -= extra
    # In a grammar rule, the text begins after the arrow.
    rule = re.match(r"\s*[\w.]+(?:\([^)]*\))?->", text)
    start = rule.group() if rule else ""
    return f"{start}«{''.join(result)[len(start) :]}»"


def convert(source, target):
    root = ET.parse(source).getroot()
    for element in root.iter():
        if element is not root and len(element) == 0 and element.text:
            element.text = pseudo(element.text)
    target.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(target, encoding="utf-8", xml_declaration=True)


def main(args):
    if len(args) != 1 or not Path(args[0]).is_dir():
        print("Usage: pseudo_language.py <installed mod folder>", file=sys.stderr)
        return 2
    failed = False
    for english in sorted(Path(args[0]).glob("**/Languages/English")):
        language = english.with_name(NAME)
        shutil.rmtree(language, ignore_errors=True)
        for kind in ("Keyed", "DefInjected"):
            for source in sorted((english / kind).glob("**/*.xml")):
                try:
                    convert(source, language / source.relative_to(english))
                except ET.ParseError as error:
                    print(f"{source}: {error}", file=sys.stderr)
                    failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
