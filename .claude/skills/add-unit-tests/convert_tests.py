#!/usr/bin/env python3
"""Copies DevTools test files into a unit test project, rewritten for xunit.

Usage: convert_tests.py <unit test project folder> <DevTools test file>...

The originals are left alone, and a file that already exists in the unit test project is an error.
Rewrites namespaces, fixture and test attributes, and Expect calls. Each line that still needs work
by hand is printed as <file>:<line>: <text>.
"""

import re
import sys
from pathlib import Path

# Expect method -> (number of arguments without the message, xunit code).
# {m} is the message as an extra argument, for the assertions that take one.
ASSERTIONS = {
    "IsTrue": (1, "Assert.True({0}{m})"),
    "IsFalse": (1, "Assert.False({0}{m})"),
    "IsNull": (1, "Assert.Null({0})"),
    "IsNotNull": (1, "Assert.NotNull({0})"),
    "IsEmpty": (1, "Assert.Empty({0})"),
    "IsNotEmpty": (1, "Assert.NotEmpty({0})"),
    "AreEqual": (2, "Assert.Equal({0}, {1})"),
    "AreNotEqual": (2, "Assert.NotEqual({0}, {1})"),
    "AreApproximatelyEqual": (2, "Assert.Equal({0}, {1}, 1E-4f)"),
    "AreNotApproximatelyEqual": (2, "Assert.NotEqual({0}, {1}, 1E-4f)"),
    "ReferencesAreEqual": (2, "Assert.Same({0}, {1})"),
    "ReferencesAreNotEqual": (2, "Assert.NotSame({0}, {1})"),
    "GreaterThan": (2, "Assert.True({0} > {1}{m})"),
    "GreaterThanOrEqualTo": (2, "Assert.True({0} >= {1}{m})"),
    "LessThan": (2, "Assert.True({0} < {1}{m})"),
    "LessThanOrEqualTo": (2, "Assert.True({0} <= {1}{m})"),
    "All": (2, "Assert.True({0}.All({1}){m})"),
    "Any": (2, "Assert.True({0}.Any({1}){m})"),
    "None": (2, "Assert.False({0}.Any({1}){m})"),
    "DoesNotThrow": (1, "Assert.Null(Record.Exception({0}))"),
    # Expect.Throws accepts subclasses of the exception, which Assert.Throws doesn't.
    "Throws": (1, "Assert.ThrowsAny{g}({0})"),
}
LEFTOVERS = re.compile(
    r"\bExpect\.|\[(SetUp|TearDown|OneTime\w+|Test\b|TestCase|TestFixture|ErrorsAllowed|Values|"
    r"Parameters|Repeat|Order|Category|WarningsAllowed)|\bExpectedResult\b|\bDevTools\b|\bTestKit\b|IEnumerator\b"
)


def skip_literal(text: str, i: int) -> int:
    """Returns the index after the string or char literal that starts at i, or i if none does."""
    match = re.compile(r'[$@]*"""+|[$@]*"|\'').match(text, i)
    if not match:
        return i
    opening = match.group()
    if '"""' in opening:
        quotes = opening.lstrip("$@")
        return text.index(quotes, match.end()) + len(quotes)
    verbatim, quote = "@" in opening, opening[-1]
    i = match.end()
    while text[i] != quote or (verbatim and text[i + 1 : i + 2] == quote):
        i += 2 if verbatim and text[i] == quote or not verbatim and text[i] == "\\" else 1
    return i + 1


def skip_blank(text: str, i: int) -> int:
    """Returns the index after the comment or literal that starts at i, or i if none does."""
    if text.startswith("//", i):
        end = text.find("\n", i)
        return len(text) if end < 0 else end
    return skip_literal(text, i)


def arguments(text: str, start: int) -> tuple[list[str], int]:
    """Splits the argument list whose first character is at start; also returns its end."""
    parts, depth, i, begin = [], 0, start, start
    while True:
        after = skip_blank(text, i)
        if after != i:
            i = after
            continue
        char = text[i]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            if depth == 0:
                parts.append(text[begin:i].strip())
                return [part for part in parts if part], i + 1
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[begin:i].strip())
            begin = i + 1
        i += 1


def convert_expects(text: str) -> str:
    pattern = re.compile(r"\bExpect\.(\w+)(<[^()]*?>)?\(")
    position = 0
    while match := pattern.search(text, position):
        position = match.end()
        name, generic = match.group(1), match.group(2) or ""
        args, end = arguments(text, match.end())
        if name == "That" and args and args[0].startswith("() =>"):
            args[0] = args[0].removeprefix("() =>").strip()
            count, code = ASSERTIONS["IsTrue"]
        elif name in ASSERTIONS:
            count, code = ASSERTIONS[name]
        else:
            continue
        message = ""
        if len(args) == count + 1 and ('"' in args[-1] or args[-1].endswith(".ToString()")):
            message = ", " + args.pop()
        # A comma in a generic argument list also splits an argument; such calls are left over.
        if len(args) != count or generic and "{g}" not in code:
            continue
        code = code.replace("{g}", generic)
        replacement = re.sub(
            r"\{(\d|m)\}", lambda m: message if m[1] == "m" else args[int(m[1])], code
        )
        text = text[: match.start()] + replacement + text[end:]
        # Continue inside the replacement, whose arguments can contain further Expect calls.
        position = match.start() + 1
    return text


def convert_test_cases(text: str) -> str:
    lines, in_theory = [], False
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("[TestCase("):
            if not in_theory:
                lines.append(line[: line.index("[")] + "[Theory]\n")
            in_theory = True
            line = line.replace("[TestCase(", "[InlineData(", 1)
        elif re.match(r"\s*(public|private|internal|static|async)\b", line):
            in_theory = False
        lines.append(line)
    return "".join(lines)


def convert(text: str) -> str:
    text = re.sub(r"^using DevTools[\w.]*;\n", "", text, flags=re.M)
    text = re.sub(r"^(namespace [\w.]+)\.Tests\b", r"\1.UnitTests", text, flags=re.M)
    text = re.sub(r"[ \t]*\[TestFixture(\([^)]*\))?\]\n", "", text)
    text = re.sub(r"\binternal ((?:static |sealed )*class \w+Tests)\b", r"public \1", text)
    text = re.sub(
        r"^([ \t]*\[Test\]\n)?((?:[ \t]*(?://.*)?\n)*)([ \t]*)(?=\[TestCase\()",
        r"\2\3",
        text,
        flags=re.M,
    )
    text = convert_test_cases(text).replace("[Test]", "[Fact]")
    return convert_expects(text)


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    target = Path(sys.argv[1])
    sources = [Path(arg) for arg in sys.argv[2:]]
    if existing := [s.name for s in sources if (target / s.name).exists()]:
        print(f"Already in {target}: {', '.join(existing)}", file=sys.stderr)
        return 1
    for source in sources:
        text = convert(source.read_text(encoding="utf-8-sig"))
        output = target / source.name
        output.write_text(text, encoding="utf-8")
        for number, line in enumerate(text.splitlines(), 1):
            if LEFTOVERS.search(line):
                print(f"{output}:{number}: {line.strip()}")
    print(f"Copied {len(sources)} file(s) to {target}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
