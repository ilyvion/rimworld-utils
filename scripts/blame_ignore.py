#!/usr/bin/env python3
"""Keeps track of the mechanical commits, such as those that only format code, that belong in a mod's
.git-blame-ignore-revs. `git blame` can skip the commits listed there, and update_headers.py leaves them out of
the copyright years.

Usage: scripts/blame_ignore.py check [--summary]
       scripts/blame_ignore.py add <commit> "<reason>"
       scripts/blame_ignore.py reject <commit> "<reason>"

  check      List the commits that look mechanical and are in the file in neither form, oldest first, with what
             makes them look so. Also list the file's hashes that aren't in the current branch, such as after a
             rebase, or that are abbreviated, which git refuses. Changes nothing.
  --summary  Only print one line with the numbers, and nothing if there is nothing to list.
  add        List the commit, in the order of the history, below the reason as a comment.
  reject     The same with the hash commented out: the commit was looked at, and isn't to be ignored.

It finds the project from its own path, so call it through the project's scripts symlink. check only suggests:
whether a commit is purely mechanical takes a look at its diff. It can't suggest every mechanical commit, such
as one that renames something in a few files.

Exit codes: 0 done, or nothing to list; 1 check listed something; 4 usage error, a commit that isn't in the
current branch or is in the file already, no git repository, or one without its whole history.

Tests: scripts/blame-ignore-tests/test_blame_ignore.py
"""

import os
import re
import subprocess
import sys
import textwrap
from dataclasses import dataclass

from update_headers import is_header_line

FILE_NAME = ".git-blame-ignore-revs"
# git's own rule for the file: a hash, and maybe a comment after it.
LISTED_RE = re.compile(r"^\s*([0-9a-f]+)\s*(?:#.*)?$", re.IGNORECASE)
REJECTED_RE = re.compile(r"^\s*#\s*((?:[0-9a-f]{40}|[0-9a-f]{64}))\s*(?:#.*)?$", re.IGNORECASE)
WIDTH = 100

MECHANICAL_SUBJECT_RE = re.compile(
    r"\b(?:re-?)?format(?:s|ted|ter|ting)?\b|\b(?:csharpier|prettier|whitespace)\b"
    r"|\b(?:re-?)?indent|\blint|\b(?:copyright|file|licen[cs]e|source) headers?\b",
    re.IGNORECASE,
)
# The types of commits that change what something does or says, by their own account.
SUBSTANTIVE_TYPE_RE = re.compile(r"^(?:feat|fix|perf|docs|test|ci|revert)(?:\([^)]*\))?!?:", re.IGNORECASE)
MANY_FILES = 25


class Failure(Exception):
    pass


@dataclass
class Entry:
    revision: str
    line: int
    """The index of the line with the hash."""
    rejected: bool


@dataclass
class Commit:
    revision: str
    day: str
    subject: str
    files: list[tuple[list[str], list[str]]]
    """The removed and the added lines of each file."""


def parse_entries(text):
    entries = []
    for index, line in enumerate(text.splitlines()):
        if match := LISTED_RE.match(line):
            entries.append(Entry(match[1].lower(), index, False))
        elif match := REJECTED_RE.match(line):
            entries.append(Entry(match[1].lower(), index, True))
    return entries


def insert_entry(text, revision, reason, rejected, order):
    """Adds the entry before the first one that is later in the history, whose revisions are in order."""
    comment = textwrap.wrap(reason, WIDTH - 2, break_long_words=False, break_on_hyphens=False)
    block = [f"# {line}" for line in comment]
    if parse_entries("\n".join(block)):
        raise Failure("a line of the reason would be read as a rejected commit")
    block.append(f"# {revision}" if rejected else revision)

    lines = text.splitlines()
    entries = parse_entries(text)
    hash_lines = {entry.line for entry in entries}
    position = len(lines)
    for entry in entries:
        if order.get(entry.revision, -1) > order[revision]:
            position = entry.line
            # The comment of an entry is directly above its hash.
            while position and position - 1 not in hash_lines and lines[position - 1].startswith("#"):
                position -= 1
            break
    before, after = lines[:position], lines[position:]
    if before and before[-1].strip():
        block.insert(0, "")
    if after:
        block.append("")
    return "\n".join(before + block + after) + "\n"


def parse_log(log):
    for text in re.split(r"(?m)^\x01", log)[1:]:
        head, _, patch = text.partition("\n")
        revision, day, subject = head.split("\x1f", 2)
        commit = Commit(revision, day, subject, [])
        in_hunk = False
        for line in patch.split("\n"):
            if line.startswith("diff --git "):
                commit.files.append(([], []))
                in_hunk = False
            elif line.startswith("@@"):
                in_hunk = True
            elif in_hunk and line[:1] in ("-", "+"):
                commit.files[-1][line[0] == "+"].append(line[1:])
        # Files that were only renamed, and binary ones, have no lines.
        commit.files = [file for file in commit.files if file[0] or file[1]]
        yield commit


def without_layout(lines):
    # Formatters also add and remove the comma after a list's last item.
    return re.sub(r"[\s,]", "", "".join(lines))


def signs(commit):
    """What makes the commit look mechanical."""
    if not commit.files:
        return []
    if all(is_header_line(line) for removed, added in commit.files for line in removed + added):
        return ["changes only filename and copyright lines"]
    found = []
    if all(without_layout(removed) == without_layout(added) for removed, added in commit.files):
        found.append("changes only whitespace, line breaks, commas or the order of lines")
    # Only changed lines have an earlier commit that blame could show instead.
    changed = sum(1 for removed, added in commit.files if removed and added)
    if changed and not SUBSTANTIVE_TYPE_RE.match(commit.subject):
        if match := MECHANICAL_SUBJECT_RE.search(commit.subject):
            found.append(f"says '{match[0]}'")
        if changed >= MANY_FILES:
            found.append(f"changes lines in {changed} files")
    return found


class Repository:
    def __init__(self, root):
        self.root = root
        self.path = os.path.join(root, FILE_NAME)
        try:
            top = self.git("rev-parse", "--show-toplevel").strip()
        except (OSError, subprocess.CalledProcessError):
            top = ""
        if not top or not os.path.samefile(top, root):
            raise Failure(f"{root} isn't the root of a git repository")
        if self.git("rev-parse", "--is-shallow-repository").strip() == "true":
            raise Failure(f"{root} doesn't have its whole git history")
        if not self.resolve("HEAD"):
            raise Failure(f"{root} has no commits")
        revisions = self.git("rev-list", "--topo-order", "--reverse", "HEAD").split()
        self.order = {revision: index for index, revision in enumerate(revisions)}

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=self.root, capture_output=True, check=True)
        return result.stdout.decode("utf-8", "replace")

    def resolve(self, name):
        """The full hash of the commit, or an empty string."""
        try:
            return self.git(
                "rev-parse", "-q", "--verify", "--end-of-options", f"{name}^{{commit}}"
            ).strip()
        except subprocess.CalledProcessError:
            return ""

    def read(self):
        try:
            with open(self.path, encoding="utf-8") as file:
                return file.read()
        except FileNotFoundError:
            return ""

    def commits(self):
        log = self.git(
            "log",
            "--no-merges",
            "--topo-order",
            "--reverse",
            "--no-show-signature",
            "--format=%x01%H%x1f%cs%x1f%s",
            "--patch",
            "--unified=0",
            "--find-renames",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
        )
        return parse_log(log)


def check(repository, summary):
    entries = parse_entries(repository.read())
    known = {entry.revision for entry in entries}
    problems = []
    for entry in entries:
        if entry.revision in repository.order:
            continue
        full = repository.resolve(entry.revision)
        if full in repository.order:
            problems.append(f"line {entry.line + 1}: {entry.revision} is abbreviated; its full hash is {full}")
            known.add(full)
        else:
            problems.append(f"line {entry.line + 1}: {entry.revision} isn't in the current branch")
    candidates = [
        (commit, found)
        for commit in repository.commits()
        if commit.revision not in known and (found := signs(commit))
    ]
    if not candidates and not problems:
        if not summary:
            print(f"No commit looks like it is missing in {FILE_NAME}.")
        return 0

    if summary:
        parts = []
        if candidates:
            parts.append(f"{len(candidates)} commit(s) that look mechanical aren't in it")
        if problems:
            parts.append(f"{len(problems)} of its hashes are wrong")
        print(f"{FILE_NAME}: {', and '.join(parts)} (scripts/blame_ignore.py check lists them).")
        return 1
    if candidates:
        print(f"{len(candidates)} commit(s) that look mechanical and aren't in {FILE_NAME}:")
        for commit, found in candidates:
            print(f"  {commit.revision[:12]} {commit.day} {commit.subject}")
            print(f"      {'; '.join(found)}")
        print("Look at each one's diff, and then run scripts/blame_ignore.py add or reject with it and the reason.")
    if problems:
        print(f"{len(problems)} wrong hash(es) in {FILE_NAME}, to correct or delete by hand:")
        for problem in problems:
            print(f"  {problem}")
    return 1


def add(repository, name, reason, rejected):
    revision = repository.resolve(name)
    if not revision:
        raise Failure(f"there is no commit {name}")
    if revision not in repository.order:
        raise Failure(f"{name} isn't in the current branch")
    reason = " ".join(reason.split())
    if not reason:
        raise Failure("the reason is empty")
    text = repository.read()
    for entry in parse_entries(text):
        if entry.revision == revision:
            form = "rejected" if entry.rejected else "listed"
            raise Failure(
                f"{name} is {form} already, in line {entry.line + 1} of {FILE_NAME}. "
                "To change that, delete its entry first."
            )
    text = insert_entry(text, revision, reason, rejected, repository.order)
    with open(repository.path, "w", encoding="utf-8") as file:
        file.write(text)
    print(f"{'Rejected' if rejected else 'Added'} {revision} in {FILE_NAME}.")
    if not rejected:
        print(
            "Once all are added, run scripts/update_headers.py --apply --if-used: the commit's year no longer "
            "counts for the copyright lines."
        )
    return 0


def main(args):
    if "-h" in args or "--help" in args:
        print(__doc__.strip())
        return 0
    try:
        # Not resolved, so that a mod's scripts link leads to that mod.
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        match args:
            case ["check"]:
                return check(Repository(root), False)
            case ["check", "--summary"]:
                return check(Repository(root), True)
            case ["add" | "reject" as command, commit, reason]:
                return add(Repository(root), commit, reason, command == "reject")
        raise Failure('expected check [--summary], add <commit> "<reason>" or reject <commit> "<reason>"')
    except Failure as error:
        print(f"blame_ignore.py: {error}", file=sys.stderr)
    except subprocess.CalledProcessError as error:
        message = os.fsdecode(error.stderr).strip()
        print(f"blame_ignore.py: {' '.join(error.cmd[:2])} failed: {message}", file=sys.stderr)
    return 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
