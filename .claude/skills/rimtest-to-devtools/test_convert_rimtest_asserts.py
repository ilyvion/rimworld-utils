#!/usr/bin/env python3
"""Tests of convert_rimtest_asserts.py, run as a program on made-up RimTest Redux test files."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "convert_rimtest_asserts.py"
BOM = b"\xef\xbb\xbf"


class ConvertRimTestAssertsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.file = self.root / "FooTests.cs"

    def run_script(self, *arguments):
        return subprocess.run([sys.executable, SCRIPT, *arguments], capture_output=True, text=True)

    def convert(self, text):
        """Returns the converted text and the problems, without the file's name."""
        self.file.write_text(text, encoding="utf-8")
        result = self.run_script(self.file)
        problems = [line.removeprefix(f"{self.file}:") for line in result.stderr.splitlines()]
        self.assertEqual(1 if problems else 0, result.returncode, result.stderr)
        return self.file.read_text(encoding="utf-8"), problems

    def assert_converted(self, expected, text):
        self.assertEqual((expected, []), self.convert(text))

    def assert_unsupported(self, text):
        converted, problems = self.convert(text)
        self.assertEqual(text, converted)
        self.assertRegex(problems[0], "^1: unsupported ")

    def test_whole_file(self):
        self.assert_converted(
            """using DevTools.Testing;

[TestFixture(TestType.MainMenu)]
internal sealed class FooTests
{
    [SetUp]
    public static void Before() { }

    [TearDown]
    public static void After() { }

    [Test]
    public static void Works() => Expect.IsTrue(Foo.Works);
}
""",
            """using RimTestRedux;

[TestSuite]
internal static class FooTests
{
    [BeforeEach]
    public static void Before() { }

    [AfterEach]
    public static void After() { }

    [Test]
    public static void Works() => Assert.That(Foo.Works).Is.True();
}
""")

    def test_each_assertion(self):
        for rimtest, expect in {
            "That(a).Is.True()": "IsTrue(a)",
            "That(a).Not.True()": "IsFalse(a)",
            "That(a).Is.False()": "IsFalse(a)",
            "That(a).Is.Not.False()": "IsTrue(a)",
            "That(a).Is.EqualTo(b)": "AreEqual(b, a)",
            "That(a).Not.EqualTo(b)": "AreNotEqual(b, a)",
            "That(a).Is.GreaterThan(b)": "GreaterThan(a, b)",
            "That(a).Not.GreaterThan(b)": "LessThanOrEqualTo(a, b)",
            "That(a).Is.LessThan(b)": "LessThan(a, b)",
            "That(a).Not.LessThan(b)": "GreaterThanOrEqualTo(a, b)",
            "ThatCollection(a).Has.Count(2)": "AreEqual(2, a.Count())",
            "ThatCollection(a).Is.Empty()": "IsEmpty(a)",
            "ThatCollection(a).Is.Not.Empty()": "IsNotEmpty(a)",
            "ThatCollection(a).Does.Contain(b)": "IsTrue(a.Contains(b))",
            "ThatCollection(a).Does.Not.Contain(b)": "IsFalse(a.Contains(b))",
        }.items():
            with self.subTest(rimtest):
                self.assert_converted(f"Expect.{expect};\n", f"Assert.{rimtest};\n")

    def test_call_over_several_lines(self):
        self.assert_converted("Expect.AreEqual(F(1, 2), a.B(c));\n",
                              "Assert\n    .That(\n        a.B(c)\n    )\n    .Is.EqualTo(F(1, 2));\n")

    def test_punctuation_in_literals_does_not_end_an_operand(self):
        for literal in ('"a) (\\""', '@"a) (\\"', '@"a "") ("', '"""a "b") ("""', "'\"'", "'\\''",
                        "'('"):
            with self.subTest(literal):
                self.assert_converted(f"Expect.AreEqual(a, {literal});\n",
                                      f"Assert.That({literal}).Is.EqualTo(a);\n")
                self.assert_converted(f"Expect.AreEqual({literal}, a);\n",
                                      f"Assert.That(a).Is.EqualTo({literal});\n")

    def test_comment_after_an_operand_does_not_swallow_the_code_behind_it(self):
        self.assert_converted("Expect.IsTrue(a // it's (\n);\n",
                              "Assert.That(\n    a // it's (\n).Is.True();\n")

    def test_url_earlier_on_the_line_does_not_hide_an_assert(self):
        self.assert_converted('var a = "http://b"; Expect.AreEqual(b, a);\n',
                              'var a = "http://b"; Assert.That(a).Is.EqualTo(b);\n')

    def test_asserts_in_comments_and_strings_are_left_alone(self):
        for text in ("// Assert.That(isn't closed\n", "/* Assert.That(a).Is.True(); */\n",
                     'var a = "Assert.That(a).Is.True()";\n'):
            with self.subTest(text):
                self.assert_converted(text, text)

    def test_other_classes_with_a_similar_name_are_left_alone(self):
        for text in ("MyAssert.That(a).Is.True();\n", "Other.Assert.That(a).Is.True();\n"):
            with self.subTest(text):
                self.assert_converted(text, text)

    def test_receivers_keep_their_meaning(self):
        self.assert_converted("Expect.AreEqual(2, (a ?? b).Count());\n",
                              "Assert.ThatCollection(a ?? b).Has.Count(2);\n")
        self.assert_converted("Expect.IsTrue(((List<int>)a).Contains(b));\n",
                              "Assert.ThatCollection((List<int>)a).Does.Contain(b);\n")

    def test_what_has_no_translation_is_left_and_reported(self):
        self.assert_unsupported("Assert.That(a).Is.Null();\n")
        self.assert_unsupported("Assert.That(a).Is.BetweenInclusive(1, 2);\n")
        self.assert_unsupported("Assert.ThatCollection(a).Does.Not.Count(2);\n")
        self.assertEqual(["1: manual: ThatFunc"],
                         self.convert("Assert.ThatFunc(() => F()).Does.Throw();\n")[1])
        self.assertEqual(["1: manual: ShouldThrow"], self.convert("[ShouldThrow]\n")[1])

    def test_suite_that_is_not_rewritten_is_reported(self):
        text = "[TestSuite]\n[Obsolete]\ninternal static class FooTests { }\n"
        self.assertEqual((text, ["1: manual: TestSuite"]), self.convert(text))

    def test_problems_name_the_line_in_the_rewritten_file(self):
        converted, problems = self.convert(
            "Assert.That(\n    a\n).Is.True();\nAssert.That(a).Is.Null();\n[ShouldThrow]\n")
        self.assertEqual("Expect.IsTrue(a);\nAssert.That(a).Is.Null();\n[ShouldThrow]\n", converted)
        self.assertEqual(["2: unsupported 'Assert.That(a).Is.Null();'", "3: manual: ShouldThrow"],
                         problems)

    def test_unparseable_assert_is_reported_and_the_rest_is_converted(self):
        good = "Assert.That(a).Is.True();\n"
        for name in ("A.cs", "C.cs"):
            (self.root / name).write_text(good, encoding="utf-8")
        (self.root / "B.cs").write_text(good + "Assert.That(a;\n", encoding="utf-8")
        result = self.run_script(self.root)
        self.assertEqual((1, f"{self.root / 'B.cs'}:2: unsupported 'Assert.That(a;'\n"),
                         (result.returncode, result.stderr))
        for name in ("A.cs", "C.cs"):
            self.assertEqual("Expect.IsTrue(a);\n", (self.root / name).read_text(encoding="utf-8"))
        self.assertEqual("Expect.IsTrue(a);\nAssert.That(a;\n",
                         (self.root / "B.cs").read_text(encoding="utf-8"))

    def test_byte_order_mark_and_line_endings_are_kept(self):
        self.file.write_bytes(BOM + b"[TestSuite]\r\nstatic class A { }\r\n[BeforeEach]\r\n")
        self.assertEqual(0, self.run_script(self.file).returncode)
        self.assertEqual(BOM + b"[TestFixture(TestType.MainMenu)]\r\nsealed class A { }\r\n[SetUp]\r\n",
                         self.file.read_bytes())

    def test_dry_run_lists_the_files_and_problems_without_writing(self):
        (self.root / "Same.cs").write_text("class Same { }\n", encoding="utf-8")
        text = "Assert.That(a).Is.True();\nAssert.That(a).Is.Null();\n"
        self.file.write_text(text, encoding="utf-8")
        result = self.run_script("--dry-run", self.root)
        self.assertEqual(1, result.returncode)
        self.assertEqual(f"Would rewrite {self.file}\n", result.stdout)
        self.assertEqual(f"{self.file}:2: unsupported 'Assert.That(a).Is.Null();'\n", result.stderr)
        self.assertEqual(text, self.file.read_text(encoding="utf-8"))

    def test_missing_path_is_a_usage_error(self):
        self.assertEqual(2, self.run_script().returncode)


if __name__ == "__main__":
    unittest.main()
