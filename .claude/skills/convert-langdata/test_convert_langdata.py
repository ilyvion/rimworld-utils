#!/usr/bin/env python3
"""Tests of convert_langdata.py's main, with the project build replaced by made-up generated source."""

import contextlib
import io
import sys
import tempfile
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


class MainTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name, "C.cs")
        self.source.write_text(SOURCE, encoding="utf-8")

    def run_main(self, generated):
        argv = ["convert_langdata.py", "--version", "1.7", str(self.source.parent)]
        with mock.patch.object(convert_langdata, "generate", return_value=generated), \
                mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(io.StringIO()):
            convert_langdata.main()

    def test_key_literal_is_replaced(self):
        self.run_main(ONE_KEY)
        self.assertIn("S => LanguageData.A;", self.source.read_text(encoding="utf-8"))

    def test_generated_class_without_keys_is_an_error(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_main(EMPTY)
        self.assertIn("has no keys", str(raised.exception.code))
        self.assertEqual(SOURCE, self.source.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
