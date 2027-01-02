#!/usr/bin/env python3
"""Tests usage.py, which lists what an in-game check's calls to the game cost."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("usage.py")
SCRIPT_IN_MOD = ".claude/skills/bump-check-rimbridge/rimbridge.sh"


class Transcript:
    """Makes the lines of a transcript."""

    def __init__(self, day=1):
        self.day = day
        self.lines = []

    def call(self, name, tool_input, result="ok"):
        call_id = f"call-{len(self.lines)}"
        self._add("assistant", {"type": "tool_use", "id": call_id, "name": name, "input": tool_input})
        self._add("user", {"type": "tool_result", "tool_use_id": call_id, "content": result})
        return self

    def check_command(self, command):
        return self.call("Bash", {"command": f"cd /mod && {SCRIPT_IN_MOD} {command}; git status"})

    def context(self):
        return self.check_command("context")

    def game(self, tool, result="ok", times=1):
        for _ in range(times):
            self.call("mcp__gabs__games_call_tool", {"gameId": "My.Mod", "tool": tool}, result)
        return self

    def compaction(self):
        self.lines.append({"type": "system", "subtype": "compact_boundary"})
        self.lines.append({"type": "user", "isCompactSummary": True, "message": {"content": "…"}})
        return self

    def write(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(line) + "\n" for line in self.lines), encoding="utf-8")
        return path

    def _add(self, role, block):
        self.lines.append(
            {
                "type": role,
                "timestamp": f"2027-01-{self.day:02}T00:00:00.000Z",
                "message": {"role": role, "content": [block]},
            }
        )


class UsageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = Path(folder.name)
        self.session = self.config / "projects" / "-mod" / "session-1"

    def run_script(self, *arguments, session="session-1"):
        environment = {**os.environ, "CLAUDE_CONFIG_DIR": str(self.config)}
        environment.pop("CLAUDE_CODE_SESSION_ID", None)
        if session:
            environment["CLAUDE_CODE_SESSION_ID"] = session
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, arguments)],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    def usage(self, transcript, *options):
        result = self.run_script(*options, transcript.write(self.config / "t.jsonl"))
        self.assertEqual(0, result.returncode, result.stderr)
        return result.stdout

    def test_only_calls_of_the_last_check_count(self):
        transcript = Transcript().context().game("rimworld/old").check_command("partial <<<x")
        output = self.usage(transcript.context().game("rimworld/new", times=2))
        self.assertIn("- rimworld/new: 2 calls, 4 characters back", output)
        self.assertNotIn("rimworld/old", output)
        self.assertIn(": 2 calls, 0 compaction(s)", output)

    def test_looking_at_the_context_again_does_not_start_a_new_check(self):
        transcript = Transcript().context().game("rimworld/a").context().game("rimworld/a")
        self.assertIn("- rimworld/a: 2 calls", self.usage(transcript))

    def test_copies_of_calls_in_requests_to_the_model_do_not_count(self):
        transcript = Transcript().context().game("rimworld/a", "1234")
        transcript.lines += [{**line, "type": "api-request-blob"} for line in transcript.lines]
        self.assertIn("- rimworld/a: 1 calls, 4 characters back", self.usage(transcript))

    def test_a_tool_is_counted_once_however_its_name_is_written(self):
        transcript = Transcript().context()
        for name in ("rimworld/go_to", "My.Mod.rimworld.go_to", "My_Mod_rimworld_go_to"):
            transcript.game(name)
        transcript.call("mcp__gabs__games_call_tool", {"tool": "My.Mod.rimworld.go_to"})
        self.assertIn("- rimworld/go_to: 4 calls", self.usage(transcript))

    def test_steps_are_costly_by_their_number_or_their_size(self):
        transcript = (
            Transcript()
            .context()
            .game("rimworld/often", times=20)
            .game("rimworld/large", "x" * 40_000)
            .game("rimworld/cheap", "x" * 100, times=19)
        )
        for _ in range(20):
            transcript.call("Read", {"file_path": "/shot.png"}, [{"type": "image"}])
        self.assertEqual(
            [
                "- rimworld/large: 1 calls, 40000 characters back",
                "- rimworld/often: 20 calls, 40 characters back",
                "- images read: 20 calls, 0 characters back",
            ],
            self.usage(transcript, "--costly").splitlines(),
        )

    def test_nothing_is_printed_when_nothing_is_costly(self):
        self.assertEqual("", self.usage(Transcript().context().game("rimworld/a"), "--costly"))

    def test_repeated_sequences_are_listed(self):
        transcript = Transcript().context()
        for _ in range(6):
            transcript.game("rimworld/open").game("rimworld/shot").game("rimworld/close")
        self.assertIn(
            "- 6 times: rimworld/open -> rimworld/shot -> rimworld/close", self.usage(transcript)
        )

    def test_a_compaction_is_counted_once(self):
        transcript = Transcript().context().game("rimworld/a").compaction()
        self.assertIn("1 compaction(s)", self.usage(transcript))

    def test_the_text_of_results_is_not_printed(self):
        self.assertNotIn("secret", self.usage(Transcript().context().game("rimworld/a", "secret")))

    def test_the_subagent_with_the_latest_check_is_found(self):
        folder = self.session / "subagents"
        Transcript(day=1).context().game("rimworld/first").write(folder / "agent-a.jsonl")
        Transcript(day=2).context().game("rimworld/second").write(folder / "agent-b.jsonl")
        # The session that started them looked at the check's mode, which isn't a check.
        Transcript(day=3).context().write(self.session.with_suffix(".jsonl"))
        # Another session's check.
        other = self.session.with_name("session-2.jsonl")
        Transcript(day=4).context().game("rimworld/other").write(other)

        output = self.run_script().stdout
        self.assertIn("rimworld/second", output)
        self.assertNotIn("rimworld/first", output)
        self.assertNotIn("rimworld/other", output)

    def test_without_a_check_it_says_so(self):
        for session in ("session-1", None):
            result = self.run_script(session=session)
            self.assertEqual(2, result.returncode)
            self.assertIn("No transcript", result.stderr)


if __name__ == "__main__":
    unittest.main()
