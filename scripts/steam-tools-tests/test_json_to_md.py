#!/usr/bin/env python3
"""Tests for json_to_md.py. Run this file directly."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "json_to_md.py"
COMMENT = {
    "timestamp": "2026-12-01T10:00:00+00:00",
    "text": "Nice mød",
    "author": "Someone",
    "author_link": "https://steamcommunity.com/profiles/1",
}


class JsonToMdTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_script(self, *args):
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)

    def write(self, name, text):
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def assert_fails(self, message, *args):
        result = self.run_script(*args)
        self.assertEqual(result.returncode, 1)
        self.assertIn(message, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_comments_are_written_next_to_the_json_file(self):
        path = self.write("comments.json", json.dumps([COMMENT, {**COMMENT, "text": "Second"}]))
        self.assertEqual(self.run_script(path).returncode, 0)
        heading = "[Someone](https://steamcommunity.com/profiles/1) said @ 2026-12-01T10:00:00+00:00:  \n"
        self.assertEqual(
            path.with_suffix(".md").read_text("utf-8"), f"{heading}Nice mød\n\n{heading}Second\n\n"
        )

    def test_a_dot_in_the_folder_is_not_taken_for_the_extension(self):
        path = self.write("mod.v1/comments", json.dumps([COMMENT]))
        self.assertEqual(self.run_script(path).returncode, 0)
        self.assertTrue((self.folder / "mod.v1/comments.md").is_file())

    def test_unusable_files_are_reported_and_write_nothing(self):
        for text in ("not JSON", "{}", "[1]", json.dumps([COMMENT, {"text": "no author"}])):
            with self.subTest(text=text):
                path = self.write("comments.json", text)
                self.assert_fails(f"Error: {path}", path)
                self.assertFalse(path.with_suffix(".md").exists())

    def test_a_markdown_file_is_not_overwritten_with_itself(self):
        path = self.write("comments.md", json.dumps([COMMENT]))
        self.assert_fails("Error: ", path)
        self.assertEqual(json.loads(path.read_text("utf-8")), [COMMENT])

    def test_a_missing_file_and_a_missing_argument(self):
        path = self.folder / "missing.json"
        self.assert_fails(f"Error: {path}", path)
        self.assert_fails("Usage: ")


if __name__ == "__main__":
    unittest.main()
