#!/usr/bin/env python3
"""Tests of convert_langdata.py, with the project build replaced by made-up generated source."""

import contextlib
import fcntl
import io
import os
import select
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.dont_write_bytecode = True
import convert_langdata  # noqa: E402

GENERATED = """namespace Sample
{{
    internal static partial class LanguageData
    {{
        internal static class Keys
        {{
{keys}
        }}
{members}
    }}
}}
"""

EMPTY = GENERATED.format(keys="", members="")
ONE_KEY = GENERATED.format(
    keys='internal const string A = "My.A";',
    members="internal static global::Verse.TaggedString A { get => "
            "global::Verse.Translator.Translate(global::Sample.LanguageData.Keys.A); }")

SOURCE = 'namespace Sample;\nclass C { string S => "My.A".Translate(); }\n'


class ScriptTestCase(unittest.TestCase):
    """Runs the script on a project with one source file."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name, "C.cs")
        self.source.write_text(SOURCE, encoding="utf-8")

    def run_script(self, *arguments):
        with mock.patch.object(sys, "argv", ["convert_langdata.py", *arguments]), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            convert_langdata.main()
        return output.getvalue()

    def run_main(self, generated, *options):
        with mock.patch.object(convert_langdata, "generate", return_value=generated):
            return self.run_script("--version", "1.7", *options, str(self.source.parent))


class MainTests(ScriptTestCase):
    def test_key_literal_is_replaced(self):
        self.run_main(ONE_KEY)
        self.assertIn("S => LanguageData.A;", self.source.read_text(encoding="utf-8"))

    def test_each_left_out_group_is_printed_with_its_reason(self):
        messages = ["Key group 'My.{a: Gone}' is left out of this project: no type 'Gone' was found",
                    "Key group 'My.{b: C}' is left out of this project: 'Sample.C' is not an enum"]
        comments = "".join(f"// LanguageData left out: {message}\n" for message in messages)
        output = self.run_main(comments + ONE_KEY)
        self.assertIn("1 keys, 0 key groups", output)
        self.assertEqual([f"  left-out group: {message}" for message in messages],
                         output.splitlines()[1:])
        self.assertIn("S => LanguageData.A;", self.source.read_text(encoding="utf-8"))

    def test_generated_class_without_keys_is_an_error(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_main(EMPTY)
        self.assertIn("has no keys", str(raised.exception.code))
        self.assertEqual(SOURCE, self.source.read_text(encoding="utf-8"))


# The members that LanguageDataEmitter.cs writes for these keys, without their documentation.
TRANSLATE = "global::Verse.Translator.Translate"
TRANSLATE_WITH = "global::Verse.TranslatorFormattedStringExtensions.Translate"
SEVERAL_KEYS = GENERATED.format(
    keys="""internal const string A = "My.A";
internal const string One = "My.One";
internal const string Two = "My.Two";
internal static class Menu
{
internal const string Self = "My.Menu";
internal const string Open = "My.Menu.Open";
}
internal static class Mode
{
internal const string First = "My.Mode.First";
internal const string Second = "My.Mode.Second";
}
internal static class Tip
{
internal const string First = "My.Tip.First";
internal const string Second = "My.Tip.Second";
}""",
    members=f"""internal static global::Verse.TaggedString A {{ get => {TRANSLATE}(global::Sample.LanguageData.Keys.A); }}
internal static global::Verse.TaggedString One(global::Verse.NamedArgument name) => {TRANSLATE_WITH}(global::Sample.LanguageData.Keys.One, name);
internal static global::Verse.TaggedString Two(global::Verse.NamedArgument param1, global::Verse.NamedArgument pawn) => {TRANSLATE_WITH}(global::Sample.LanguageData.Keys.Two, param1, new global::Verse.NamedArgument(pawn.arg, "PAWN"));
internal static class Menu
{{
internal static global::Verse.TaggedString Self {{ get => {TRANSLATE}(global::Sample.LanguageData.Keys.Menu.Self); }}
internal static global::Verse.TaggedString Open {{ get => {TRANSLATE}(global::Sample.LanguageData.Keys.Menu.Open); }}
}}
// LanguageData group: My.Mode.{{}}
internal static global::Verse.TaggedString Mode(global::Sample.Mode mode) => {TRANSLATE}(mode switch {{ global::Sample.Mode.First => global::Sample.LanguageData.Keys.Mode.First, global::Sample.Mode.Second => global::Sample.LanguageData.Keys.Mode.Second, _ => "My.Mode." + mode.ToString() }});
// LanguageData group: My.Tip.{{}}
internal static global::Verse.TaggedString Tip(global::Sample.Mode mode, global::Verse.NamedArgument name) => {TRANSLATE_WITH}(mode switch {{ global::Sample.Mode.First => global::Sample.LanguageData.Keys.Tip.First, global::Sample.Mode.Second => global::Sample.LanguageData.Keys.Tip.Second, _ => "My.Tip." + mode.ToString() }}, name);""")


class ConversionTests(ScriptTestCase):
    """Converts code in a class of the project's root namespace, with the keys of SEVERAL_KEYS."""

    PREFIX = "namespace Sample;\n"

    def convert(self, code):
        """Returns the converted code and the printed lines after the summary, without the file's path."""
        self.source.write_text(self.PREFIX + code, encoding="utf-8", newline="")
        _, *lines = self.run_main(SEVERAL_KEYS).splitlines()
        converted = self.source.read_bytes().decode("utf-8")
        self.assertTrue(converted.startswith(self.PREFIX))
        return converted.removeprefix(self.PREFIX), [
            line.strip().replace(f"{self.source}:", "") for line in lines]

    def assert_converted(self, *cases):
        for code, expected in cases:
            with self.subTest(code):
                self.assertEqual((expected, []), self.convert(code))

    def assert_unchanged(self, *cases):
        self.assert_converted(*((code, code) for code in cases))

    def test_call_with_the_keys_number_of_arguments_becomes_its_member(self):
        self.assert_converted(
            ('F("My.A".Translate());', "F(LanguageData.A);"),
            ('F("My.A" . Translate ( ));', "F(LanguageData.A);"),
            ('F("My.Menu".Translate(), "My.Menu.Open".Translate());',
             "F(LanguageData.Menu.Self, LanguageData.Menu.Open);"),
            ('F("My.One".Translate(x));', "F(LanguageData.One(x));"),
            ('F("My.Two".Translate(x, pawn.Named("PAWN")));', 'F(LanguageData.Two(x, pawn.Named("PAWN")));'),
            ('F("My.Two"\n    .Translate(\n        x,\n        y // why\n    ));',
             "F(LanguageData.Two(\n        x,\n        y // why\n    ));"),
            ('F("My.A".Translate().CapitalizeFirst());', "F(LanguageData.A.CapitalizeFirst());"))

    def test_only_the_commas_between_arguments_count(self):
        self.assert_converted(
            ('"My.One".Translate(G(x, y));', "LanguageData.One(G(x, y));"),
            ('"My.One".Translate("a, b)");', 'LanguageData.One("a, b)");'),
            ('"My.One".Translate(x /* a, b) */);', "LanguageData.One(x /* a, b) */);"),
            ("\"My.Two\".Translate(',', x[1, 2]);", "LanguageData.Two(',', x[1, 2]);"),
            ('"My.One".Translate($"{x:0,0} {G(y, "z")}, b");',
             'LanguageData.One($"{x:0,0} {G(y, "z")}, b");'))

    def test_comma_between_type_arguments_does_not_count(self):
        self.assert_converted(
            ('"My.One".Translate(G<int, string>(x));', "LanguageData.One(G<int, string>(x));"),
            ('"My.Two".Translate(new Dictionary<int, List<string>>(), x);',
             "LanguageData.Two(new Dictionary<int, List<string>>(), x);"),
            ('$"My.Tip.{mode}".Translate(G<int, string>(x));',
             "LanguageData.Tip(mode, G<int, string>(x));"))

    def test_keys_in_the_arguments_of_a_call_are_replaced(self):
        self.assert_converted(
            ('"My.Two".Translate("My.A".Translate(), "My.One".Translate("My.A"));',
             "LanguageData.Two(LanguageData.A, LanguageData.One(LanguageData.Keys.A));"))

    def test_call_with_another_number_of_arguments_keeps_its_arguments_and_is_printed(self):
        for code, expected, counts in (
            ('"My.A".Translate(x);', "LanguageData.Keys.A.Translate(x);", "1 argument(s), 0"),
            ('"My.Two".Translate();', "LanguageData.Keys.Two.Translate();", "0 argument(s), 2"),
            ('"My.One".Translate(x, "My.A".Translate());',
             "LanguageData.Keys.One.Translate(x, LanguageData.A);", "2 argument(s), 1"),
        ):
            with self.subTest(code):
                key = code.split('"')[1]
                self.assertEqual(
                    (f"\n{expected}", [f"mismatch (left as LanguageData.Keys....Translate): 3: {key}: "
                                       f"{counts} placeholder slot(s)"]),
                    self.convert(f"\n{code}"))

    def test_other_key_literals_become_the_keys_constant(self):
        self.assert_converted(
            ('const string K = "My.A";', "const string K = LanguageData.Keys.A;"),
            ('F("My.Menu", @"My.Menu.Open", $"My.One");',
             "F(LanguageData.Keys.Menu.Self, LanguageData.Keys.Menu.Open, LanguageData.Keys.One);"),
            ('"My.One".TranslateSimple();', "LanguageData.Keys.One.TranslateSimple();"))

    def test_other_text_is_left_alone(self):
        self.assert_unchanged(
            '"Other.A".Translate(); "My.a".Translate(); "";',
            '// "My.A".Translate()\n/* "My.A".Translate() */ x();',
            'F("say \\"My.A\\"", "My\\u002EA", @"say ""My.A""");',
            'F("""My.A""", """"\n    "My.A" """\n    """", $$"""{"My.A"} {{x}}""");',
            "F('\"', '\\'', x); // \"My.A\"",
            'F("{", $"{{My.A}}");')

    def test_literals_around_a_key_do_not_hide_it(self):
        self.assert_converted(
            ("F('\"', \"My.A\", '\\'', \"My.A\");", "F('\"', LanguageData.Keys.A, '\\'', LanguageData.Keys.A);"),
            ('F(@"C:\\", "My.A", @"""", "My.A");',
             'F(@"C:\\", LanguageData.Keys.A, @"""", LanguageData.Keys.A);'),
            ('F("""a "quoted" word""", "My.A");', 'F("""a "quoted" word""", LanguageData.Keys.A);'),
            ('F("//", "/*", "My.A"); // it\'s\nF("My.A");',
             'F("//", "/*", LanguageData.Keys.A); // it\'s\nF(LanguageData.Keys.A);'),
            ('@class.F("My.A");', "@class.F(LanguageData.Keys.A);"))

    def test_verbatim_string_that_starts_with_a_quote_does_not_hide_a_key(self):
        self.assert_converted(
            ('F(@"""a"" b", "My.A");', 'F(@"""a"" b", LanguageData.Keys.A);'),
            ('F($@"""{"My.A".Translate()}"" b");', 'F($@"""{LanguageData.A}"" b");'))

    def test_apostrophe_in_a_preprocessor_line_does_not_hide_a_key(self):
        self.assert_converted(
            ('#region The mod\'s keys\nF("My.A");\n  #endregion that\'s all\nF("My.A");',
             "#region The mod's keys\nF(LanguageData.Keys.A);\n  #endregion that's all\n"
             "F(LanguageData.Keys.A);"),
            ('"My.One".Translate(\n#region it\'s, one\n    x\n#endregion\n);',
             "LanguageData.One(\n#region it's, one\n    x\n#endregion\n);"))

    def test_keys_in_the_holes_of_an_interpolated_string_are_replaced(self):
        self.assert_converted(
            ('$"{"My.A".Translate()}: {x}"', '$"{LanguageData.A}: {x}"'),
            ('$"{(b ? "My.A".Translate() : "My.One".Translate("}")),5}"',
             '$"{(b ? LanguageData.A : LanguageData.One("}")),5}"'),
            ('$@"C:\\{F("My.A")}""{{x}}"', '$@"C:\\{F(LanguageData.Keys.A)}""{{x}}"'),
            ('@$"{$"{"My.A".Translate()}"}"', '@$"{$"{LanguageData.A}"}"'),
            ('$"My.A {x} \\"{"My.A"}\\""', '$"My.A {x} \\"{LanguageData.Keys.A}\\""'))

    def test_interpolated_string_of_a_group_becomes_its_method(self):
        self.assert_converted(
            ('$"My.Mode.{mode}".Translate()', "LanguageData.Mode(mode)"),
            ('$"My.Mode.{ G(x, "a:b") }".Translate().Resolve()',
             'LanguageData.Mode(G(x, "a:b")).Resolve()'),
            ('$"My.Tip.{(b ? x : y)}".Translate("My.A".Translate())',
             "LanguageData.Tip((b ? x : y), LanguageData.A)"))

    def test_comment_after_the_argument_of_a_group_does_not_swallow_the_code_behind_it(self):
        self.assert_converted(
            ('F($"My.Tip.{mode}".Translate(\n    x // why\n));', "F(LanguageData.Tip(mode, x // why\n));"),
            ('F($"My.Tip.{mode}".Translate(x\n#pragma warning restore\n));',
             "F(LanguageData.Tip(mode, x\n#pragma warning restore\n));"))

    def test_interpolated_string_that_is_no_call_of_its_group_is_left_and_printed(self):
        for code, group in (
            ('$"My.Mode.{mode}".Translate(x)', "Mode"),
            ('$"My.Tip.{mode}".Translate()', "Tip"),
            ('F($"My.Mode.{mode}")', "Mode"),
            ('$"My.Mode.{mode:G}".Translate()', "Mode"),
            ('$"My.Mode.{mode,5}".Translate()', "Mode"),
        ):
            with self.subTest(code):
                literal = code[code.index("$"):code.rindex('"') + 1]
                self.assertEqual(
                    (code, [f"dynamic key (left as is): 2: {literal}: 2 key(s): "
                            f"My.{group}.First, My.{group}.Second"]),
                    self.convert(code))

    def test_literal_of_a_groups_key_becomes_the_constant_and_its_call_is_printed(self):
        self.assert_converted(('F("My.Mode.First");', "F(LanguageData.Keys.Mode.First);"))
        self.assertEqual(
            ("LanguageData.Keys.Mode.First.Translate();",
             ["grouped key (left as LanguageData.Keys....Translate): 2: My.Mode.First: "
              "translated by a key group's method"]),
            self.convert('"My.Mode.First".Translate();'))

    def test_key_built_at_runtime_is_left_and_printed_with_the_keys_it_can_be(self):
        for code, message in (
            ('$"My.{x}".Translate()', '$"My.{x}": 4 key(s): My.A, My.Menu, My.One, My.Two'),
            ('$"My.{x}.First".Translate()', '$"My.{x}.First": 2 key(s): My.Mode.First, My.Tip.First'),
            # No single part of a key fits, so the hole can stand for several.
            ('$"My.M{x}First".Translate()', '$"My.M{x}First": 1 key(s): My.Mode.First'),
            ('("My.Menu." + x).Translate()', '"My.Menu.": prefix of 1 key(s): My.Menu.Open'),
            ('("My." + x).Translate()', '"My.": prefix of 9 key(s): My.A, My.Menu, My.Menu.Open, '
                                        "My.Mode.First, My.Mode.Second, My.One, +3 more"),
        ):
            with self.subTest(code):
                self.assertEqual((code, [f"dynamic key (left as is): 2: {message}"]), self.convert(code))
        self.assert_unchanged('$"Other.{x}".Translate()', '("Other." + x).Translate()', '$"{x}.First"')

    def test_line_endings_and_byte_order_mark_are_kept(self):
        for mark in (b"", b"\xef\xbb\xbf"):
            with self.subTest(mark):
                self.source.write_bytes(mark + b'namespace Sample;\r\n// \xc3\xa9\r\nF("My.A");\r\n')
                self.run_main(SEVERAL_KEYS)
                self.assertEqual(mark + b"namespace Sample;\r\n// \xc3\xa9\r\nF(LanguageData.Keys.A);\r\n",
                                 self.source.read_bytes())

    def test_class_is_qualified_outside_the_root_namespace(self):
        for namespace, name in (("namespace Sample.Deep\n{", "LanguageData"),
                                ("namespace Samples;", "global::Sample.LanguageData"),
                                ("", "global::Sample.LanguageData")):
            with self.subTest(namespace):
                self.source.write_text(f'{namespace}\nF("My.A".Translate(), "My.A");', encoding="utf-8")
                self.run_main(SEVERAL_KEYS)
                self.assertEqual(f"{namespace}\nF({name}.A, {name}.Keys.A);",
                                 self.source.read_text(encoding="utf-8"))

    def test_summary_counts_what_was_replaced(self):
        self.source.write_text(
            'namespace Sample;\nF("My.A".Translate(), "My.A", "My.One", $"My.Mode.{x}".Translate());',
            encoding="utf-8")
        self.source.with_name("Without.cs").write_text("class D;\n", encoding="utf-8")
        self.assertEqual(
            f"{self.source.parent}: 9 keys, 2 key groups; 1 Translate calls, 1 key group calls and "
            "2 other key literals replaced in 1 files\n",
            self.run_main(SEVERAL_KEYS))

    def test_dry_run_prints_the_same_without_writing(self):
        text = 'namespace Sample;\nF("My.A".Translate(), "My.A".Translate(x), $"My.{x}");'
        self.source.write_text(text, encoding="utf-8")
        dry = self.run_main(SEVERAL_KEYS, "--dry-run")
        self.assertEqual(text, self.source.read_text(encoding="utf-8"))
        self.assertIn("replaced in 1 files (dry run)\n", dry)
        self.assertEqual(self.run_main(SEVERAL_KEYS), dry.replace(" (dry run)", ""))
        self.assertNotEqual(text, self.source.read_text(encoding="utf-8"))

    def test_build_output_and_other_files_are_left_alone(self):
        paths = [self.source.parent / name for name in ("obj/C.cs", "Deep/bin/C.cs", "C.txt")]
        nested = self.source.parent / "Deep/D.cs"
        for path in (*paths, nested):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(SOURCE, encoding="utf-8")
        self.run_main(SEVERAL_KEYS)
        for path in paths:
            self.assertEqual(SOURCE, path.read_text(encoding="utf-8"), path)
        self.assertIn("LanguageData.A", nested.read_text(encoding="utf-8"))


class SuggestPrefixTests(ScriptTestCase):
    def test_longest_shared_prefix_of_each_group_is_printed(self):
        folder = self.source.parent / "Common/Languages/English/Keyed"
        folder.mkdir(parents=True)
        (folder / "A.xml").write_text(
            "<LanguageData><My.Mod.A>a</My.Mod.A><My.Mod.B.C>b</My.Mod.B.C><Plain>c</Plain></LanguageData>",
            encoding="utf-8")
        (folder / "B.xml").write_text("<LanguageData><Other.A>a</Other.A></LanguageData>", encoding="utf-8")
        output = self.run_script("--suggest-prefix", str(self.source.parent))
        self.assertEqual(
            [f"4 keys in {folder}", "  My.Mod.  2 keys (50%)", "  Other.  1 keys (25%)"], output.splitlines())


FAKE_DOTNET = """#!/usr/bin/env bash
echo "$*" >>"$CALLS"
for argument; do
    [[ "$argument" != -p:CompilerGeneratedFilesOutputPath=* ]] || folder=${argument#*=}
done
mkdir -p "$folder"
cp "$GENERATED" "$folder/LanguageData.g.cs"
"""


class BuildTests(unittest.TestCase):
    """Runs the script with a fake dotnet command that writes the generated source."""

    def test_the_build_waits_for_another_scripts_build(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        for name, text in (("bin/dotnet", FAKE_DOTNET), ("LanguageData.g.cs", ONE_KEY), ("calls", ""),
                           ("project/Sample.csproj", ""), ("project/C.cs", SOURCE),
                           ("home/.cache/rimworld-utils/build-lock", "/another/mod\n")):
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        (base / "bin/dotnet").chmod(0o755)

        with open(base / "home/.cache/rimworld-utils/build-lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            process = subprocess.Popen(
                [sys.executable, convert_langdata.__file__, "--version", "1.7", base / "project"],
                env={**os.environ, "PATH": f"{base}/bin:{os.environ['PATH']}", "HOME": f"{base}/home",
                     "CALLS": f"{base}/calls", "GENERATED": f"{base}/LanguageData.g.cs"},
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.addCleanup(process.communicate)
            self.addCleanup(process.kill)
            # Also ready when the script exits, and then without a line.
            ready, _, _ = select.select([process.stderr], [], [], 60)
            self.assertTrue(ready, "the script neither waited nor exited")
            self.assertEqual("Waiting for another build to finish: /another/mod\n", process.stderr.readline())
            time.sleep(0.5)  # Time for a build that doesn't wait after all.
            self.assertEqual("", (base / "calls").read_text())
        _, stderr = process.communicate()
        self.assertEqual(0, process.returncode, stderr)
        self.assertIn("S => LanguageData.A;", (base / "project/C.cs").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
