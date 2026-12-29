#!/usr/bin/env python3
"""Mechanical RimTest Redux -> DevTools rewrite of C# test sources.

Usage: convert_rimtest_asserts.py [--dry-run] <file-or-dir>... (dirs are searched for *.cs)

Rewrites in place (BOMs and line endings preserved), or with --dry-run only prints which files it
would rewrite:
- `using RimTestRedux;`                       -> `using DevTools.Testing;`
- `[TestSuite] [internal|public] static class` -> `[TestFixture(TestType.MainMenu)] ... sealed class`
- `[BeforeEach]` / `[AfterEach]`               -> `[SetUp]` / `[TearDown]`
- Assert.That / Assert.ThatCollection chains (multi-line safe, operands swapped where DevTools
  takes `expected` first) -> Expect.* (see devtools/rimtest-translation.md).

Anything it cannot translate (ThatFunc, Between*, ShouldThrow, Null, SameReferenceAs, ...) is
left untouched and listed on stderr with file:line for manual conversion; exit status is 1 then.
The lines are those of the rewritten file, also with --dry-run. Asserts in comments and strings are
left untouched and not listed.
Run csharpier afterwards, since rewritten statements can exceed the line width.
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from csharp_code import as_receiver, search_code, split_arguments  # noqa: E402


START = re.compile(r"(?<![\w.])Assert\s*\.\s*(That|ThatCollection)\s*\(")
GRAMMAR = re.compile(r"\s*\.\s*(Is|Not|Has|Does)\b")
METHOD = re.compile(r"\s*\.\s*(\w+)\s*\(")
WITHOUT_ARGUMENT = {"True", "False", "Empty"}


def build(kind, name, neg, subj, arg):
    if kind == "That":
        table = {
            ("True", False): f"Expect.IsTrue({subj})",
            ("False", False): f"Expect.IsFalse({subj})",
            ("True", True): f"Expect.IsFalse({subj})",
            ("False", True): f"Expect.IsTrue({subj})",
            ("EqualTo", False): f"Expect.AreEqual({arg}, {subj})",
            ("EqualTo", True): f"Expect.AreNotEqual({arg}, {subj})",
            ("GreaterThan", False): f"Expect.GreaterThan({subj}, {arg})",
            ("GreaterThan", True): f"Expect.LessThanOrEqualTo({subj}, {arg})",
            ("LessThan", False): f"Expect.LessThan({subj}, {arg})",
            ("LessThan", True): f"Expect.GreaterThanOrEqualTo({subj}, {arg})",
        }
    else:
        receiver = as_receiver(subj)
        table = {
            # `.Count()` needs System.Linq; prefer `.Count` for lists (CA1829), fix per build warning.
            ("Count", False): f"Expect.AreEqual({arg}, {receiver}.Count())",
            ("Empty", False): f"Expect.IsEmpty({subj})",
            ("Empty", True): f"Expect.IsNotEmpty({subj})",
            ("Contain", False): f"Expect.IsTrue({receiver}.Contains({arg}))",
            ("Contain", True): f"Expect.IsFalse({receiver}.Contains({arg}))",
        }
    return table.get((name, neg))


def translate(src, m):
    """Returns (the Expect call for the assert chain that starts at m, index after the chain), or None."""
    if not (split := split_arguments(src, m.end())) or len(split[0]) != 1:
        return None
    (subject,), k = split
    neg = False
    while g := GRAMMAR.match(src, k):
        neg ^= g.group(1) == "Not"
        k = g.end()
    method = METHOD.match(src, k)
    if not method or not (split := split_arguments(src, method.end())):
        return None
    args, end = split
    if len(args) != (0 if method.group(1) in WITHOUT_ARGUMENT else 1):
        return None
    replacement = build(m.group(1), method.group(1), neg, subject, "".join(args))
    return replacement and (replacement, end)


def convert_asserts(src, fname, problems):
    out, pos = "", 0
    while m := search_code(START, src, pos):
        out += src[pos : m.start()]
        if translated := translate(src, m):
            replacement, pos = translated
            out += replacement
            continue
        line = out.count("\n") + 1
        text = src[m.start() :].splitlines()[0][:80]
        problems.append((line, f"{fname}:{line}: unsupported {text!r}"))
        out += m.group()
        pos = m.end()
    return out + src[pos:]


def convert(src, fname):
    """Returns the rewritten source and the problems in it, in the order of their lines."""
    problems = []
    t = convert_asserts(src, fname, problems)
    t = t.replace("using RimTestRedux;", "using DevTools.Testing;")
    t = re.sub(
        r"\[TestSuite\](\s*\n\s*(?:public |internal )?)static class",
        r"[TestFixture(TestType.MainMenu)]\1sealed class",
        t,
    )
    t = t.replace("[BeforeEach]", "[SetUp]").replace("[AfterEach]", "[TearDown]")
    for hit in re.finditer(r"ShouldThrow|ThatFunc|BetweenInclusive|BetweenExclusive|\bTestSuite\b", t):
        line = t.count("\n", 0, hit.start()) + 1
        problems.append((line, f"{fname}:{line}: manual: {hit.group()}"))
    return t, [problem for _, problem in sorted(problems, key=lambda p: p[0])]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="report without writing files")
    parser.add_argument("paths", nargs="+", type=Path, metavar="file-or-dir")
    args = parser.parse_args()
    files = []
    for p in args.paths:
        files += sorted(p.rglob("*.cs")) if p.is_dir() else [p]
    problems = []
    for f in files:
        raw = f.read_bytes()
        bom = raw.startswith(b"\xef\xbb\xbf")
        s = raw.decode("utf-8-sig")
        t, found = convert(s, f)
        problems += found
        if t != s and args.dry_run:
            print(f"Would rewrite {f}")
        elif t != s:
            f.write_bytes((b"\xef\xbb\xbf" if bom else b"") + t.encode("utf-8"))
    for p in problems:
        print(p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
