#!/usr/bin/env python3
"""Copies DevTools test files into a unit test project, rewritten for xunit.

Usage: convert_tests.py <unit test project folder> <DevTools test file>...

The originals are left alone. A file that already exists in the unit test project, or two files with
the same name, are an error, and nothing is written. Rewrites namespaces, fixture and test
attributes, and Expect calls, whose messages are kept only where xunit's assertion takes one. Each
line that still needs work by hand is printed as <file>:<line>: <text>.
"""

import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from csharp_code import (  # noqa: E402
    as_operand, as_receiver, scan_code, search_code, skip_line_comment, skip_trivia_or_literal,
    split_arguments)

# Expect method -> (number of arguments without the message, xunit code).
# {m} is the message as an extra argument, for the assertions that take one. {o0} is argument 0 as an
# operand, {r0} as what a method is called on, both in parentheses if they need them.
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
    "GreaterThan": (2, "Assert.True({o0} > {o1}{m})"),
    "GreaterThanOrEqualTo": (2, "Assert.True({o0} >= {o1}{m})"),
    "LessThan": (2, "Assert.True({o0} < {o1}{m})"),
    "LessThanOrEqualTo": (2, "Assert.True({o0} <= {o1}{m})"),
    "All": (2, "Assert.True({r0}.All({1}){m})"),
    "Any": (2, "Assert.True({r0}.Any({1}){m})"),
    "None": (2, "Assert.False({r0}.Any({1}){m})"),
    "DoesNotThrow": (1, "Assert.Null(Record.Exception({0}))"),
    # Expect.Throws accepts subclasses of the exception, which Assert.Throws doesn't.
    "Throws": (1, "Assert.ThrowsAny{g}({0})"),
}
LEFTOVERS = re.compile(
    r"\bExpect\.|\[(SetUp|TearDown|OneTime\w+|Test\b|TestCase|TestFixture|ErrorsAllowed|Values|"
    r"Parameters|Repeat|Order|Category|WarningsAllowed)|\bExpectedResult\b|\bDevTools\b|\bTestKit\b|IEnumerator\b"
)


EXPECT = re.compile(r"\bExpect\.(\w+)(<[^()]*?>)?\(")
PLACEHOLDER = re.compile(r"\{(?:([or]?)(\d)|m)\}")
TEST_ATTRIBUTE = re.compile(r"\[(?:Test\]|TestCase\()")


def convert_expects(text: str) -> str:
    position = 0
    while match := search_code(EXPECT, text, position):
        position = match.end()
        name, generic = match.group(1), match.group(2) or ""
        if not (split := split_arguments(text, match.end())):
            continue
        args, end = split
        if name == "That" and args and re.match(r"\(\) =>\s*[^\s{]", args[0]):
            args[0] = args[0].removeprefix("() =>").lstrip()
            count, code = ASSERTIONS["IsTrue"]
        elif name in ASSERTIONS:
            count, code = ASSERTIONS[name]
        else:
            continue
        # The only optional argument that any Expect method has is the message.
        message = ", " + args.pop() if len(args) == count + 1 else ""
        if len(args) != count or generic and "{g}" not in code:
            continue

        def fill(placeholder: re.Match) -> str:
            kind, index = placeholder.groups()
            if index is None:
                return message
            wrap = {"o": as_operand, "r": as_receiver}.get(kind, str)
            return wrap(args[int(index)])

        replacement = PLACEHOLDER.sub(fill, code.replace("{g}", generic))
        text = text[: match.start()] + replacement + text[end:]
        # Continue inside the replacement, whose arguments can contain further Expect calls.
        position = match.start() + 1
    return text


def attributes_end(text: str, i: int) -> int:
    """Returns the index after the attributes that start at i and the comments between them."""
    while i < len(text):
        if text[i].isspace():
            i += 1
        elif text[i] == "[":
            i = scan_code(text, i + 1, "]")[0] + 1
        elif text[i] == "#":
            i = skip_line_comment(text, i)
        elif text.startswith(("//", "/*"), i):
            i = skip_trivia_or_literal(text, i)
        else:
            break
    return min(i, len(text))


def convert_test_attributes(text: str) -> str:
    position = 0
    while match := search_code(TEST_ATTRIBUTE, text, position):
        start, end = match.start(), attributes_end(text, match.start())
        attributes = text[start:end]
        if "[TestCase(" in attributes:
            attributes = re.sub(r"\[Test\]\s*", "", attributes, count=1)
            line = text[text.rfind("\n", 0, start) + 1 : start]
            indent = line[: len(line) - len(line.lstrip())]
            attributes = attributes.replace("[TestCase(", f"[Theory]\n{indent}[TestCase(", 1)
            attributes = attributes.replace("[TestCase(", "[InlineData(")
        else:
            attributes = attributes.replace("[Test]", "[Fact]")
        text = text[:start] + attributes + text[end:]
        position = start + len(attributes)
    return text


def convert(text: str) -> str:
    text = re.sub(r"^using DevTools[\w.]*;\n", "", text, flags=re.M)
    text = re.sub(r"^(namespace [\w.]+)\.Tests\b", r"\1.UnitTests", text, flags=re.M)
    text = re.sub(r"[ \t]*\[TestFixture(\([^)]*\))?\]\n", "", text)
    text = re.sub(r"\binternal ((?:static |sealed )*class \w+Tests)\b", r"public \1", text)
    return convert_expects(convert_test_attributes(text))


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    target = Path(sys.argv[1])
    sources = [Path(arg) for arg in sys.argv[2:]]
    if existing := [s.name for s in sources if (target / s.name).exists()]:
        print(f"Already in {target}: {', '.join(existing)}", file=sys.stderr)
        return 1
    names = collections.Counter(source.name for source in sources)
    if repeated := [name for name, count in names.items() if count > 1]:
        print(
            f"More than one file is named {', '.join(repeated)}: convert each into a folder of its own",
            file=sys.stderr,
        )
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
