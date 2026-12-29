#!/usr/bin/env python3
"""Tests of convert_tests.py, run as a program on made-up DevTools test files."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "convert_tests.py"


class ConvertTestsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.target = self.root / "Sample.UnitTests"
        self.target.mkdir()

    def source(self, text, name="Sample.Tests/FooTests.cs", encoding="utf-8"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding=encoding)
        return path

    def run_script(self, *arguments):
        return subprocess.run([sys.executable, SCRIPT, *arguments], capture_output=True, text=True)

    def convert(self, text):
        """Returns the converted text and the lines printed for work by hand."""
        source = self.source(text)
        result = self.run_script(self.target, source)
        self.assertEqual((0, ""), (result.returncode, result.stderr))
        output = self.target / source.name
        converted = output.read_text(encoding="utf-8")
        output.unlink()
        *leftovers, summary = result.stdout.splitlines()
        self.assertEqual(f"Copied 1 file(s) to {self.target}.", summary)
        return converted, [line.removeprefix(f"{output}:") for line in leftovers]

    def assert_converted(self, expected, text):
        self.assertEqual((expected, []), self.convert(text))

    def assert_left_over(self, text):
        self.assertEqual((text, [f"1: {text.splitlines()[0]}"]), self.convert(text))

    def test_whole_file(self):
        self.assert_converted(
            """using System;

namespace Sample.UnitTests.Core;

public sealed class FooTests
{
    [Fact]
    public void Works() => Assert.True(Foo.Works);

    // Zero is special.
    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    public void Counts(int count)
    {
        Assert.Equal(count, Foo.Count(count));
    }

    [Fact]
    public void WorksAgain() => Assert.False(Foo.Fails);
}
""",
            """using System;
using DevTools;
using DevTools.Testing;

namespace Sample.Tests.Core;

[TestFixture(TestType.MainMenu)]
internal sealed class FooTests
{
    [Test]
    public void Works() => Expect.IsTrue(Foo.Works);

    [Test]
    // Zero is special.
    [TestCase(0)]
    [TestCase(1)]
    public void Counts(int count)
    {
        Expect.AreEqual(count, Foo.Count(count));
    }

    [Test]
    public void WorksAgain() => Expect.IsFalse(Foo.Fails);
}
""")

    def test_each_assertion(self):
        for expect, xunit in {
            "IsTrue(a)": "True(a)",
            "IsFalse(a)": "False(a)",
            "IsNull(a)": "Null(a)",
            "IsNotNull(a)": "NotNull(a)",
            "IsEmpty(a)": "Empty(a)",
            "IsNotEmpty(a)": "NotEmpty(a)",
            "AreEqual(a, b)": "Equal(a, b)",
            "AreNotEqual(a, b)": "NotEqual(a, b)",
            "AreApproximatelyEqual(a, b)": "Equal(a, b, 1E-4f)",
            "AreNotApproximatelyEqual(a, b)": "NotEqual(a, b, 1E-4f)",
            "ReferencesAreEqual(a, b)": "Same(a, b)",
            "ReferencesAreNotEqual(a, b)": "NotSame(a, b)",
            "GreaterThan(a, b)": "True(a > b)",
            "GreaterThanOrEqualTo(a, b)": "True(a >= b)",
            "LessThan(a, b)": "True(a < b)",
            "LessThanOrEqualTo(a, b)": "True(a <= b)",
            "All(a, x => x > 1)": "True(a.All(x => x > 1))",
            "Any(a, x => x > 1)": "True(a.Any(x => x > 1))",
            "None(a, x => x > 1)": "False(a.Any(x => x > 1))",
            "DoesNotThrow(() => F())": "Null(Record.Exception(() => F()))",
            "Throws<E>(() => F())": "ThrowsAny<E>(() => F())",
            "That(() => a.SequenceEqual(b))": "True(a.SequenceEqual(b))",
        }.items():
            with self.subTest(expect):
                self.assert_converted(f"Assert.{xunit};\n", f"Expect.{expect};\n")

    def test_message_is_kept_where_xunit_takes_one(self):
        self.assert_converted('Assert.True(a, "why");\n', 'Expect.IsTrue(a, "why");\n')
        self.assert_converted('Assert.True(a > b, $"{a}, {b}");\n',
                              'Expect.GreaterThan(a, b, $"{a}, {b}");\n')
        self.assert_converted("Assert.Equal(a, b);\n", 'Expect.AreEqual(a, b, "why");\n')

    def test_message_can_be_any_expression(self):
        self.assert_converted("Assert.True(error is null, error);\n",
                              "Expect.IsTrue(error is null, error);\n")

    def test_interpolated_message_can_contain_a_string_with_a_comma(self):
        self.assert_converted('Assert.True(a, $"{string.Join(", ", b)}");\n',
                              'Expect.IsTrue(a, $"{string.Join(", ", b)}");\n')

    def test_punctuation_in_literals_does_not_end_an_argument(self):
        for literal in ('"a, (\\""', '@"a, (\\"', '@"a "", ("', '"""a "b", ("""', "'\"'", "'\\''",
                        "','", "'('"):
            with self.subTest(literal):
                self.assert_converted(f"Assert.Equal({literal}, a);\n",
                                      f"Expect.AreEqual({literal}, a);\n")

    def test_punctuation_in_comments_does_not_end_an_argument(self):
        self.assert_converted("Assert.Equal(a, // it's (\n    b);\n",
                              "Expect.AreEqual(a, // it's (\n    b);\n")
        self.assert_converted("Assert.True(a /* it's ( */);\n", "Expect.IsTrue(a /* it's ( */);\n")

    def test_comment_after_the_last_argument_does_not_swallow_the_code_behind_it(self):
        self.assert_converted("Assert.True(a // why\n);\n", "Expect.IsTrue(\n    a // why\n);\n")

    def test_comma_between_type_arguments_does_not_end_an_argument(self):
        self.assert_converted('Assert.Equal(1, Get<A, B>("k"));\n',
                              'Expect.AreEqual(1, Get<A, B>("k"));\n')
        self.assert_converted("Assert.Equal(new Map<int, List<(A, B)>>(), a);\n",
                              "Expect.AreEqual(new Map<int, List<(A, B)>>(), a);\n")
        self.assert_converted("Assert.Equal(a < b, c > d);\n", "Expect.AreEqual(a < b, c > d);\n")

    def test_operands_keep_their_meaning(self):
        self.assert_converted("Assert.True((a ? 1 : 2) > (b ?? 3));\n",
                              "Expect.GreaterThan(a ? 1 : 2, b ?? 3);\n")
        self.assert_converted("Assert.True(a + 1 > F(b ?? 3));\n",
                              "Expect.GreaterThan(a + 1, F(b ?? 3));\n")
        self.assert_converted("Assert.True((a ?? b).All(f));\n", "Expect.All(a ?? b, f);\n")
        self.assert_converted("Assert.True(((List<int>)a).Any(f));\n",
                              "Expect.Any((List<int>)a, f);\n")
        self.assert_converted("Assert.False(a\n    .Where(x => x).Any(f));\n",
                              "Expect.None(a\n    .Where(x => x), f);\n")
        self.assert_converted("Assert.True(new List<int> { 1 }.Any(f));\n",
                              "Expect.Any(new List<int> { 1 }, f);\n")

    def test_nested_expects_are_converted(self):
        self.assert_converted("Assert.Null(Record.Exception(() => Assert.True(a)));\n",
                              "Expect.DoesNotThrow(() => Expect.IsTrue(a));\n")

    def test_calls_without_an_equivalent_are_left_and_printed(self):
        self.assert_left_over("Expect.AreEqual<bool?>(true, a);\n")
        self.assert_left_over("Expect.Unknown(a);\n")
        self.assert_left_over("Expect.That(() => { return a; });\n")
        self.assert_left_over("Expect.That(validator);\n")

    def test_expects_in_comments_and_strings_are_left_and_printed(self):
        self.assert_left_over("// Expect.IsTrue(isn't closed\n")
        self.assert_left_over('var a = "Expect.IsTrue(a";\n')

    def test_apostrophe_in_a_preprocessor_line_does_not_hide_the_code_after_it(self):
        self.assert_converted("    #region What doesn't work\nAssert.True(a);\n",
                              "    #region What doesn't work\nExpect.IsTrue(a);\n")

    def test_test_attribute_is_dropped_wherever_it_is_among_the_test_cases(self):
        expected = "[Theory]\n[InlineData(1)]\npublic void A(int a) { }\n"
        self.assert_converted(expected, "[Test]\n[TestCase(1)]\npublic void A(int a) { }\n")
        self.assert_converted(expected, "[TestCase(1)]\n[Test]\npublic void A(int a) { }\n")
        self.assert_converted(
            f"[Obsolete]\n{expected}",
            "[Test]\n[Obsolete]\n[TestCase(1)]\npublic void A(int a) { }\n")

    def test_each_method_with_test_cases_is_a_theory(self):
        self.assert_converted(
            "[Theory]\n[InlineData(\n    1\n)]\n// Two.\n[InlineData(2)]\nvoid A(int a) { }\n\n"
            "[Theory]\n[InlineData(3)]\nvoid B(int a) { }\n\n[Fact]\nvoid C() { }\n",
            "[TestCase(\n    1\n)]\n// Two.\n[TestCase(2)]\nvoid A(int a) { }\n\n"
            "[TestCase(3)]\nvoid B(int a) { }\n\n[Test]\nvoid C() { }\n")

    def test_what_xunit_lacks_is_printed_with_its_line(self):
        _, leftovers = self.convert(
            "using DevTools.Testing;\n[SetUp]\npublic void A() { }\n    [Test, Order(1)]\n")
        self.assertEqual(["1: [SetUp]", "3: [Test, Order(1)]"], leftovers)

    def test_byte_order_mark_is_dropped_and_the_original_is_kept(self):
        source = self.source("[Test]\n", encoding="utf-8-sig")
        self.assertEqual(0, self.run_script(self.target, source).returncode)
        self.assertEqual(b"[Fact]\n", (self.target / source.name).read_bytes())
        self.assertEqual(b"\xef\xbb\xbf[Test]\n", source.read_bytes())

    def test_existing_file_is_an_error_and_nothing_is_written(self):
        (self.target / "FooTests.cs").write_text("mine", encoding="utf-8")
        result = self.run_script(self.target, self.source("[Test]\n", "BarTests.cs"),
                                 self.source("[Test]\n"))
        self.assertEqual(1, result.returncode)
        self.assertIn("FooTests.cs", result.stderr)
        self.assertEqual(["FooTests.cs"], [path.name for path in self.target.iterdir()])
        self.assertEqual("mine", (self.target / "FooTests.cs").read_text(encoding="utf-8"))

    def test_files_with_the_same_name_are_an_error_and_nothing_is_written(self):
        result = self.run_script(self.target, self.source("[Test]\n", "A/FooTests.cs"),
                                 self.source("[Test]\n", "B/FooTests.cs"))
        self.assertEqual(1, result.returncode)
        self.assertIn("FooTests.cs", result.stderr)
        self.assertEqual([], list(self.target.iterdir()))

    def test_missing_arguments_print_the_usage(self):
        result = self.run_script(self.target)
        self.assertEqual(2, result.returncode)
        self.assertIn("Usage:", result.stderr)


if __name__ == "__main__":
    unittest.main()
