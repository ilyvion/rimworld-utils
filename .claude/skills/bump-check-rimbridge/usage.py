#!/usr/bin/env python3
"""Lists what an in-game check's calls to the game cost, from Claude Code's transcript of the check.

Usage: usage.py [--costly] [<transcript.jsonl>]

Without a transcript, it takes the one of the current Claude Code session, or of one of its
subagents, that last started a check and called a tool of the game in it. Only the calls of the last
check count. It starts with the first 'rimbridge.sh context' after the previous check's 'finish' or
'partial', since an agent can run 'context' again during a check. It prints names of tools and numbers, and nothing else from the
transcript.

  --costly   Print only the steps that are costly: GABS tools, and images read, with at least
             20 calls or 40000 characters of results.

Exit codes: 0 printed, also if nothing is costly; 2 usage error, or no transcript of a check found.
"""

import argparse
import collections
import json
import os
import re
import sys
from pathlib import Path

COSTLY_CALLS = 20
COSTLY_CHARACTERS = 40_000
SEQUENCE_LENGTH = 3
MIN_SEQUENCE_REPEATS = 5
COMMAND_RE = re.compile(r"rimbridge\.sh\b[^\n;|&]*?\b(context|finish|partial)\b")
# A transcript also has copies of the requests to the model, which repeat earlier entries.
ENTRY_TYPES = ("assistant", "user", "system")
IMAGES = "images read"


def read_entries(path):
    with path.open(encoding="utf-8") as file:
        for line in file:
            try:
                entry = json.loads(line)
            except ValueError:
                continue  # The last line can be incomplete while the session is running.
            if isinstance(entry, dict) and entry.get("type") in ENTRY_TYPES:
                yield entry


def blocks(entry):
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def game_tool_name(tool_input):
    """The tool's name as 'rimworld/close_window', however the call wrote it."""
    name = str(tool_input.get("tool", "?"))
    if "/" in name:
        return name
    if "." in name:
        return "/".join(name.split(".")[-2:])
    words = [re.escape(word) for word in re.split(r"[^A-Za-z0-9]+", str(tool_input.get("gameId", "")))]
    return re.sub(f"^{'_'.join(words)}_", "", name).replace("_", "/", 1)


def step_name(block):
    """What a call counts as, or None if it has nothing to do with the game."""
    tool_input = block.get("input") or {}
    name = str(block.get("name"))
    if name.endswith("games_call_tool"):
        return game_tool_name(tool_input)
    if name == "Read" and re.search(r"\.(png|jpe?g)$", str(tool_input.get("file_path")), re.I):
        return IMAGES
    return None


def result_size(block):
    content = block.get("content")
    if isinstance(content, str):
        return len(content)
    return sum(len(part.get("text", "")) for part in content or [] if isinstance(part, dict))


class Usage:
    """The calls of the last check in a transcript."""

    def __init__(self, path):
        self.started = None
        self._is_running = False
        self._restart()
        for entry in read_entries(path):
            self._add(entry)

    def _restart(self):
        self.steps = []
        self.calls = 0
        self.characters = collections.Counter()
        self.compactions = 0
        self._names = {}

    def _add(self, entry):
        if entry.get("subtype") == "compact_boundary":
            self.compactions += 1
        for block in blocks(entry):
            if block.get("type") == "tool_use":
                command = self._check_command(block)
                if command == "context" and not self._is_running:
                    self.started = str(entry.get("timestamp", ""))
                    self._is_running = True
                    self._restart()
                    continue
                if command in ("finish", "partial"):
                    self._is_running = False
                self.calls += 1
                if name := step_name(block):
                    self._names[block.get("id")] = name
                    self.steps.append(name)
            elif block.get("type") == "tool_result":
                if name := self._names.get(block.get("tool_use_id")):
                    self.characters[name] += result_size(block)

    @staticmethod
    def _check_command(block):
        if block.get("name") != "Bash":
            return None
        match = COMMAND_RE.search(str((block.get("input") or {}).get("command", "")))
        return match and match[1]

    @property
    def is_check(self):
        return self.started is not None and any(step != IMAGES for step in self.steps)

    def rows(self):
        """The name, calls and characters of each step, the largest first."""
        counts = collections.Counter(self.steps)
        rows = [(name, count, self.characters[name]) for name, count in counts.items()]
        return sorted(rows, key=lambda row: (-row[2], -row[1], row[0]))

    def costly(self):
        return [r for r in self.rows() if r[1] >= COSTLY_CALLS or r[2] >= COSTLY_CHARACTERS]

    def sequences(self):
        """The most repeated sequences of calls to the game that aren't all the same call."""
        game = [step for step in self.steps if step != IMAGES]
        windows = zip(*(game[i:] for i in range(SEQUENCE_LENGTH)))
        counts = collections.Counter(window for window in windows if len(set(window)) > 1)
        return [item for item in counts.most_common(5) if item[1] >= MIN_SEQUENCE_REPEATS]


def find_check():
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not session:
        return None
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    projects = config / "projects"
    paths = [
        *projects.glob(f"*/{session}.jsonl"),
        *projects.glob(f"*/{session}/subagents/**/*.jsonl"),
    ]
    checks = [usage for usage in map(Usage, paths) if usage.is_check]
    return max(checks, key=lambda usage: usage.started, default=None)


def print_rows(rows):
    for name, calls, characters in rows:
        print(f"- {name}: {calls} calls, {characters} characters back")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--costly", action="store_true")
    parser.add_argument("transcript", nargs="?", type=Path)
    options = parser.parse_args()

    if options.transcript and not options.transcript.is_file():
        parser.error(f"no such file: {options.transcript}")
    usage = Usage(options.transcript) if options.transcript else find_check()
    if usage is None or not usage.is_check:
        print("No transcript of an in-game check found.", file=sys.stderr)
        return 2
    if options.costly:
        print_rows(usage.costly())
        return 0

    print(f"Since the check began: {usage.calls} calls, {usage.compactions} compaction(s)")
    print("\n== Calls to the game, and images read ==")
    print_rows(usage.rows())
    print(f"\n== Costly: {COSTLY_CALLS} calls or {COSTLY_CHARACTERS} characters, or more ==")
    print_rows(usage.costly())
    print("\n== Most repeated sequences of calls to the game ==")
    for sequence, count in usage.sequences():
        print(f"- {count} times: {' -> '.join(sequence)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
