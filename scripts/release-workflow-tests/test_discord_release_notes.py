#!/usr/bin/env python3
"""Tests the messages that discord_release_notes.sh makes of a changelog entry, and how it posts them.

Nothing is sent: curl is replaced by a stand-in, as are date, which gives a fixed day, and sleep.

Usage: scripts/release-workflow-tests/test_discord_release_notes.py
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent.parent / "discord_release_notes.sh"
LIMIT = 2000
HEADER = "**Updated 2026-01-02** (v1.2.3)\nRelease notes:\n\n"
SEPARATOR = "\n\n---\n\n"

# Saves each payload, and answers with the next of the statuses in $FAKE/statuses, or else with 200.
CURL = """\
while [ "$#" -gt 0 ]; do
  if [ "$1" = -o ]; then response=$2; fi
  url=$1
  shift
done
count=$(find "$FAKE" -name 'payload-*' | wc -l)
cat >"$FAKE/payload-$count"
echo "$url" >>"$FAKE/urls"
status=$(sed -n "$((count + 1))p" "$FAKE/statuses")
echo '{"retry_after": 7, "message": "from Discord"}' >"$response"
printf '%s' "${status:-200}"
"""


class DiscordTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.add_command("date", f'exec {shutil.which("date")} -d 2026-01-02 "$@"')
        self.add_command("sleep", 'echo "$1" >>"$FAKE/sleeps"')
        self.add_command("curl", CURL)

    def add_command(self, name, script):
        path = self.folder / name
        path.write_text(f"#!/usr/bin/env bash\n{script}\n", encoding="utf-8")
        path.chmod(0o755)

    def run_script(self, *args, statuses=(), **variables):
        """Runs the script with only the given ones of its environment variables."""
        (self.folder / "statuses").write_text("".join(f"{s}\n" for s in statuses), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("CHANGELOG_CONTENT", "VERSION", "DISCORD_WEBHOOK_URL")}
        env |= {"PATH": f"{self.folder}:{env['PATH']}", "FAKE": str(self.folder), **variables}
        return subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, encoding="utf-8")

    def output(self, changelog, *args):
        result = self.run_script(*args, CHANGELOG_CONTENT=changelog, VERSION="v1.2.3")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return result.stdout

    def body(self, changelog):
        """What the script makes of a changelog entry, without the header lines."""
        output = self.output(changelog)
        self.assertEqual(output[: len(HEADER)], HEADER)
        return output[len(HEADER) :].removesuffix("\n")

    def lines(self, name):
        path = self.folder / name
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


class Formatting(DiscordTestCase):
    def test_whole_entry(self):
        changelog = """\
### Added

- A [guide][docs] for [#12].

> [!IMPORTANT]
> Update [Laboratory](https://example.com/lab) first.

### Fixed

- An error.

[docs]: https://example.com/docs 'The guide'
[#12]: https://example.com/issues/12
"""
        self.assertEqual(
            self.output(changelog, "--title", "Test Mod Updated", "--pre-header", "<@&5>"),
            """\
<@&5>
**Test Mod Updated 2026-01-02** (v1.2.3)
Release notes:

**Added**

- A [guide](<https://example.com/docs>) for [#12](<https://example.com/issues/12>).

> ‼️IMPORTANT‼️
> Update [Laboratory](<https://example.com/lab>) first.

**Fixed**

- An error.
""",
        )

    def test_subheader(self):
        self.assertIn("(v1.2.3)\nWithdrawn:\n\nIt breaks", self.output("It breaks", "--subheader", "Withdrawn:"))

    def test_links(self):
        definitions = "\n\n[Label]: <https://example.com/a>\n[p]: https://example.com/a_(b)\n"
        for markdown, expected in {
            "[text][label]": "[text](<https://example.com/a>)",
            "[label][]": "[label](<https://example.com/a>)",
            "[LABEL]": "[LABEL](<https://example.com/a>)",
            "[p]": "[p](<https://example.com/a_(b)>)",
            "[text](https://example.com/a)": "[text](<https://example.com/a>)",
            "[text](<https://example.com/a>)": "[text](<https://example.com/a>)",
            "([text](https://example.com/a))": "([text](<https://example.com/a>))",
            "[a](https://example.com/a), [b](https://example.com/b)": (
                "[a](<https://example.com/a>), [b](<https://example.com/b>)"
            ),
            "[text][missing] and [missing]": "[text][missing] and [missing]",
        }.items():
            with self.subTest(markdown):
                self.assertEqual(self.body(markdown + definitions), expected)

    def test_link_with_parentheses_in_its_address(self):
        self.assertEqual(
            self.body("See [text](https://example.com/a_(b)_c) (or [this](https://example.com/(d)))."),
            "See [text](<https://example.com/a_(b)_c>) (or [this](<https://example.com/(d)>)).",
        )


class Splitting(DiscordTestCase):
    def messages(self, changelog, *args):
        messages = self.output(changelog, *args).removesuffix("\n").split(SEPARATOR)
        for message in messages:
            self.assertLessEqual(len(message), LIMIT)
        return messages

    def test_a_message_can_be_exactly_as_long_as_the_limit(self):
        line = "x" * (LIMIT - len(HEADER))
        self.assertEqual(self.messages(line), [HEADER + line])

    def test_a_line_that_does_not_fit_starts_the_next_message(self):
        line = "x" * (LIMIT - len(HEADER))
        self.assertEqual(self.messages(f"{line}\ny\nz"), [HEADER + line, "y\nz"])

    def test_characters_are_counted_instead_of_bytes(self):
        line = "é" * (LIMIT - len(HEADER))
        self.assertEqual(self.messages(line), [HEADER + line])

    def test_a_long_line_is_broken_at_a_space(self):
        words = " ".join(["word"] * 900)
        messages = self.messages(words)
        self.assertEqual(messages[0] + "\n", HEADER)
        self.assertEqual(" ".join(messages[1:]), words)
        self.assertGreater(len(messages[1]), LIMIT - len(" word"))

    def test_a_long_line_without_spaces_is_broken_at_the_limit(self):
        messages = self.messages("x" * (LIMIT + 5))
        self.assertEqual(messages[1:], ["x" * LIMIT, "x" * 5])


class Arguments(DiscordTestCase):
    def check(self, message, *args, **variables):
        result = self.run_script(*args, **variables)
        self.assertEqual((result.returncode, result.stdout), (2, ""), result.stderr)
        self.assertEqual(result.stderr, message + "\n")
        self.assertEqual(self.lines("urls"), [])

    def test_version_is_required(self):
        self.check("VERSION must be set.", CHANGELOG_CONTENT="- An entry.")
        self.check("VERSION must be set.", CHANGELOG_CONTENT="- An entry.", VERSION="")

    def test_changelog_is_required(self):
        self.check("CHANGELOG_CONTENT must be set.", VERSION="v1.2.3")
        self.check("CHANGELOG_CONTENT must be set.", VERSION="v1.2.3", CHANGELOG_CONTENT="")

    def test_options_need_their_value(self):
        for option in ("--title", "--subheader", "--pre-header"):
            with self.subTest(option):
                self.check(f"{option} needs a value.", option, CHANGELOG_CONTENT="- An entry.", VERSION="v1.2.3")

    def test_unknown_option(self):
        self.check("Unknown argument: --help-me", "--help-me")

    def test_posting_needs_a_webhook(self):
        self.check(
            "--post requires DISCORD_WEBHOOK_URL to be set.",
            "--post",
            CHANGELOG_CONTENT="- An entry.",
            VERSION="v1.2.3",
        )


class Posting(DiscordTestCase):
    def post(self, changelog, *statuses):
        return self.run_script(
            "--post",
            statuses=statuses,
            CHANGELOG_CONTENT=changelog,
            VERSION="v1.2.3",
            DISCORD_WEBHOOK_URL="https://discord.invalid/hook",
        )

    def payloads(self):
        return [
            json.loads((self.folder / f"payload-{i}").read_text(encoding="utf-8"))
            for i in range(len(self.lines("urls")))
        ]

    def test_messages_are_posted_in_order(self):
        long = "x" * LIMIT
        result = self.post(f'- "Quoted" \\ é\n{long}')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual([p["content"] for p in self.payloads()], [f'{HEADER}- "Quoted" \\ é', long])
        self.assertEqual(self.payloads()[0]["allowed_mentions"], {"parse": ["roles"]})
        self.assertEqual(set(self.lines("urls")), {"https://discord.invalid/hook?wait=true"})

    def test_a_rate_limited_message_is_posted_again_after_the_wait(self):
        result = self.post("- An entry.", 429)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual([p["content"] for p in self.payloads()], [f"{HEADER}- An entry."] * 2)
        self.assertEqual(self.lines("sleeps"), ["7"])

    def test_a_server_error_is_tried_five_times(self):
        result = self.post("- An entry.", *[503] * 9)
        self.assertEqual(result.returncode, 1)
        self.assertIn("HTTP 503", result.stdout)
        self.assertEqual(len(self.payloads()), 5)

    def test_a_refused_message_stops_the_rest(self):
        result = self.post(f"- An entry.\n{'x' * LIMIT}", 400)
        self.assertEqual(result.returncode, 1)
        self.assertIn("::error title=Discord Post Failed::Discord responded with HTTP 400", result.stdout)
        self.assertIn("from Discord", result.stdout)
        self.assertEqual(len(self.payloads()), 1)


if __name__ == "__main__":
    unittest.main()
