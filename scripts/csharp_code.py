"""Finds the parts of C# source text, for the scripts that rewrite it.

Literals, comments and preprocessor lines count as one piece, so the brackets, commas and names in them
are never taken for code. Something that is never closed reaches to the end of the text.
"""

import itertools
import re


def skip_line_comment(text, i):
    end = text.find("\n", i)
    return len(text) if end < 0 else end


def skip_block_comment(text, i):
    end = text.find("*/", i + 2)
    return len(text) if end < 0 else end + 2


def skip_char(text, i):
    i += 1
    while i < len(text) and text[i] != "'":
        i += 2 if text[i] == "\\" else 1
    return i + 1


def string_start(text, i):
    """If a string literal starts at i, returns (dollars, verbatim, quote_index); else None."""
    j, dollars, verbatim = i, 0, False
    while j < len(text) and text[j] in "$@":
        if text[j] == "$":
            dollars += 1
        else:
            verbatim = True
        j += 1
    if j < len(text) and text[j] == '"':
        return dollars, verbatim, j
    return None


def is_raw(text, q):
    """Whether the quote at q opens a raw string; behind an @, more quotes are escaped ones."""
    return text.startswith('"""', q) and "@" not in text[max(q - 2, 0):q]


def string_parts(text, q, dollars, verbatim):
    """q at the opening quote of a non-raw string; returns ([(is_hole, start, end)], index after it).

    Text parts span the characters between holes; a hole spans the code between its braces."""
    parts, seg, i = [], q + 1, q + 1
    while i < len(text):
        c = text[i]
        if c == "\\" and not verbatim:
            i += 2
        elif c == '"':
            if verbatim and text[i + 1:i + 2] == '"':
                i += 2
            else:
                parts.append((False, seg, i))
                return parts, i + 1
        elif c == "{" and dollars:
            if text[i + 1:i + 2] == "{":
                i += 2
            else:
                parts.append((False, seg, i))
                close = scan_code(text, i + 1, "}")[0]
                parts.append((True, i + 1, close))
                i = seg = close + 1
        else:
            i += 1
    parts.append((False, seg, len(text)))
    return parts, len(text)


def skip_string(text, i):
    """i at the start of a string literal (prefix included); returns the index after it."""
    dollars, verbatim, q = string_start(text, i)
    if is_raw(text, q):  # ends at the same run of quotes
        quotes = len(text[q:]) - len(text[q:].lstrip('"'))
        end = text.find('"' * quotes, q + quotes)
        return len(text) if end < 0 else end + quotes
    return string_parts(text, q, dollars, verbatim)[1]


def is_preprocessor_line(text, i):
    """Whether i is at the # that starts a preprocessor line."""
    return text[i] == "#" and not text[text.rfind("\n", 0, i) + 1:i].strip(" \t\ufeff")


def skip_trivia_or_literal(text, i):
    """Returns the index after a comment, preprocessor line, char or string starting at i, or None."""
    if text.startswith("//", i) or is_preprocessor_line(text, i):
        return skip_line_comment(text, i)
    if text.startswith("/*", i):
        return skip_block_comment(text, i)
    if text[i] == "'":
        return skip_char(text, i)
    if text[i] in '$@"' and string_start(text, i):
        return skip_string(text, i)
    return None


def scan_code(text, i, stops):
    """Scans code from i to the first depth-0 character in stops; returns (index, top-level commas)."""
    depth, commas = 0, []
    while i < len(text):
        skipped = skip_trivia_or_literal(text, i)
        if skipped is not None:
            i = skipped
            continue
        c = text[i]
        if depth == 0 and c in stops:
            return i, commas
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "," and depth == 0:
            commas.append(i)
        i += 1
    return i, commas


# What can hide code from a search: comments, literals and preprocessor lines.
HIDING_RE = re.compile(r"""//|/\*|[$@]*"|'|^[ \t]*\#""", re.M)


def search_code(pattern, text, i=0):
    """Returns the first match of the compiled pattern from i on that starts in code, or None."""
    while match := pattern.search(text, i):
        hiding = HIDING_RE.search(text, i)
        if not hiding or hiding.start() >= match.start():
            return match
        i = hiding.start()
        i = (skip_line_comment(text, i) if hiding.group().endswith("#")
             else skip_trivia_or_literal(text, i))
    return None


TYPE_ARGUMENTS = r"<[\w\s.,?\[\]:()]*>"
for _ in range(3):  # how deep they can be nested
    TYPE_ARGUMENTS = rf"<(?:[\w\s.,?\[\]:()]|{TYPE_ARGUMENTS})*>"
# The characters after it are those that C# itself tells `F(a<b, c>(d))` from two comparisons by.
TYPE_ARGUMENTS_RE = re.compile(rf"(?<=\w){TYPE_ARGUMENTS}(?=\s*(?:[(){{}}\[\],.;:?]|$))")


def ends_in_line_comment(code):
    """Whether code added behind it would be in a comment, or in a preprocessor line."""
    i = 0
    while i < len(code):
        end = skip_trivia_or_literal(code, i)
        if end is not None and end >= len(code):
            return code.startswith(("//", "#"), i)
        i = i + 1 if end is None else end
    return False


def split_arguments(text, i):
    """i after the opening parenthesis of a call; returns (arguments, index after the closing one),
    or None if it isn't closed.

    An argument that ends in a line comment or preprocessor line keeps the line break after it."""
    close, commas = scan_code(text, i, ")")
    if close >= len(text):
        return None
    generics = [m.span() for m in TYPE_ARGUMENTS_RE.finditer(text, i, close)]
    commas = [c for c in commas if not any(start < c < end for start, end in generics)]
    arguments = [text[start + 1:end].strip()
                 for start, end in itertools.pairwise([i - 1, *commas, close])]
    return [a + "\n" if ends_in_line_comment(a) else a for a in arguments if a], close + 1


def outer_code(code):
    """Returns the code without comments and preprocessor lines, and without what is in brackets and literals."""
    code, out, i = TYPE_ARGUMENTS_RE.sub("", code), [], 0
    while i < len(code):
        end = skip_trivia_or_literal(code, i)
        if end is not None:
            out.append(" " if code[i] in "/#" else '""')
            i = end
            continue
        out.append(code[i])
        i += 1
        if out[-1] in "([{":
            i = scan_code(code, i, ")]}")[0]
    return "".join(out).strip()


def as_operand(code):
    """Returns the expression in parentheses if a comparison next to it would split it."""
    return f"({code})" if re.search(r"\s\?\??\s|=>", outer_code(code)) else code


def as_receiver(code):
    """Returns the expression in parentheses if a member access behind it would split it."""
    outer = outer_code(code)
    is_cast = re.match(r"\(\)\s*[\w(\"]", outer)
    has_operator = not outer.startswith("new ") and re.search(r"\S\s+(?![\s.]|\?\.)", outer)
    return f"({code})" if is_cast or has_operator else code
