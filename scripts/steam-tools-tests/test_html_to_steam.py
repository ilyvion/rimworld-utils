#!/usr/bin/env python3
"""Tests for html_to_steam.py. Run this file directly. Needs uv, which provides the script's packages."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "html_to_steam.py"


class HtmlToSteamTests(unittest.TestCase):
    def run_script(self, *args):
        return subprocess.run(
            ["uv", "run", "--quiet", "--script", SCRIPT, *args], capture_output=True, text=True, encoding="utf-8"
        )

    def convert(self, html):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "description.html"
            path.write_text(html, encoding="utf-8")
            result = self.run_script(path)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return result.stdout

    def test_tags(self):
        self.assertEqual(
            self.convert('<h1>Å</h1><b>b</b> <em>i</em><br><a href="https://a.example/">link</a><ul><li>x</li></ul>'),
            "[h1]Å[/h1][b]b[/b] [i]i[/i]\n[url=https://a.example/]link[/url][list][*]x[/list]\n",
        )

    def test_paragraphs_are_separated_by_an_empty_line(self):
        self.assertEqual(self.convert("<p>One</p><p>Two <b>b</b></p>Three"), "One\n\nTwo [b]b[/b]\n\nThree\n")

    def test_line_breaks_in_the_source_do_not_add_to_the_paragraphs(self):
        self.assertEqual(self.convert("Zero\n<p>One</p>\n<p>\n  Two\n</p>\n"), "Zero\n\nOne\n\nTwo\n")

    def test_an_image_without_an_address_is_left_out(self):
        self.assertEqual(self.convert('a<img alt="x"><img src="https://a.example/i.png">b'),
                         "a[img]https://a.example/i.png[/img]b\n")  # fmt: skip

    def test_errors(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Usage: ", result.stderr)
        result = self.run_script("/nonexistent/description.html")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Error reading /nonexistent/description.html", result.stderr)


if __name__ == "__main__":
    unittest.main()
