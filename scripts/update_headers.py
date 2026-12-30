#!/usr/bin/env python3
"""Corrects the filename and the copyright years at the top of a mod's *.cs files, from the git history:

    // Foo.cs
    // Copyright (c) 2013–2015, 2017, 2019–2020 Alexander Krivács Schrøder

Usage: scripts/update_headers.py [--apply] [--update-missing] [--if-used]
       scripts/update_headers.py --check [--if-used]

  (no option)       List what is wrong and which files lack a line, and change nothing. Also list the files
                    that others have commits to and whose header names nobody else, with their names and
                    years, to decide by hand whom to name.
  --apply           Write the corrections.
  --update-missing  Also add the lines that are missing.
  --check           Fail if a header is wrong or lacks a line. Changes nothing.
  --if-used         Do nothing unless most of the *.cs files have the copyright line already.

It finds the project from its own path, so call it through the project's scripts symlink. It covers the files
that git tracks or would add. It skips other people's code that .gitattributes marks as linguist-vendored.

The years are those in which the author below committed changes to the file, renames followed. Commits listed
in .git-blame-ignore-revs don't count, and neither do changes to nothing but these header lines. Uncommitted
changes count as made this year. A file that only others have commits to needs no copyright line. The script
never adds or changes lines that name others.

Exit codes: 0 done, or nothing wrong; 1 --check found something, or a file couldn't be written; 4 usage
error, no git repository, or one without its whole history.

Tests: scripts/update-headers-tests/test_update_headers.py
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date

AUTHOR_NAME = "Alexander Krivács Schrøder"
AUTHOR_EMAIL = "alexschrod@gmail.com"

FILENAME_RE = re.compile(r"^// (\S+\.cs)$")
COPYRIGHT_RE = re.compile(
    rf"^(// Copyright \(c\) )(\d{{4}}(?:(?:[–-]|, ?)\d{{4}})*)( {re.escape(AUTHOR_NAME)})$"
)
ANY_COPYRIGHT_RE = re.compile(r"^//.*\bcopyright\b", re.IGNORECASE)

OPTIONS = ("--apply", "--update-missing", "--check", "--if-used")


class Failure(Exception):
    pass


@dataclass
class History:
    """The years of the changes to a file, by whether the author or someone else committed them."""

    own: set[int] = field(default_factory=set)
    others: dict[str, set[int]] = field(default_factory=dict)


@dataclass
class Result:
    text: str
    changes: list[str]
    has_filename: bool
    has_copyright: bool


def is_header_line(line):
    line = line.strip("\ufeff\r\n")
    return not line.strip() or bool(FILENAME_RE.match(line) or COPYRIGHT_RE.match(line))


def leading_comment(text):
    """The comment and empty lines before the code."""
    lines = []
    for line in text.lstrip("\ufeff").splitlines():
        if line.strip() and not line.startswith("//"):
            break
        lines.append(line)
    return lines


def without_header(text):
    """The file's lines, less line endings and the header lines that this script writes."""
    lines = text.lstrip("\ufeff").splitlines()
    count = len(leading_comment(text))
    return [line for line in lines[:count] if not is_header_line(line)] + lines[count:]


def has_own_copyright(text):
    return any(COPYRIGHT_RE.match(line) for line in leading_comment(text))


def names_others(text):
    return any(
        ANY_COPYRIGHT_RE.match(line) and not COPYRIGHT_RE.match(line) for line in leading_comment(text)
    )


def format_years(years):
    """Groups consecutive years: 2010–2013, 2016, 2018–2020."""
    ranges = []
    for year in sorted(years):
        if ranges and year == ranges[-1][1] + 1:
            ranges[-1][1] = year
        else:
            ranges.append([year, year])
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in ranges)


def update_header(text, name, years, update_missing):
    """Corrects the header of the file called name. Without years, the copyright line stays as it is."""
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    lines = text[len(bom) :].splitlines(keepends=True)
    if not lines:
        return Result(text, [], True, True)
    changes = []

    first_line = lines[0].rstrip("\r\n")
    eol = lines[0][len(first_line) :] or "\n"
    filename_line = f"// {name}{eol}"
    copyright_line = f"// Copyright (c) {years} {AUTHOR_NAME}{eol}"

    filename_match = FILENAME_RE.match(first_line)
    has_filename = filename_match is not None
    if filename_match and filename_match[1] != name:
        lines[0] = filename_line
        changes.append(f"filename: {filename_match[1]} -> {name}")

    has_copyright = False
    header_end = 0
    while header_end < len(lines) and lines[header_end].startswith("//"):
        line = lines[header_end].rstrip("\r\n")
        match = COPYRIGHT_RE.match(line)
        if match:
            has_copyright = True
            if years and match[2] != years:
                lines[header_end] = f"{match[1]}{years}{match[3]}{lines[header_end][len(line) :]}"
                changes.append(f"copyright: {match[2]} -> {years}")
            break
        header_end += 1

    if update_missing:
        if not has_filename and not has_copyright and years:
            lines[:0] = [filename_line, copyright_line, eol]
            changes.append(f"added header: filename + copyright ({years})")
        elif not has_filename:
            # Directly above an existing comment block, else separated from the code.
            lines[:0] = [filename_line] if header_end or has_copyright else [filename_line, eol]
            changes.append("added filename line")
        elif not has_copyright and years:
            if not lines[header_end - 1].endswith(("\r", "\n")):
                lines[header_end - 1] += eol
            lines.insert(header_end, copyright_line)
            changes.append(f"added copyright line ({years})")
        has_filename = True
        has_copyright = has_copyright or bool(years)

    # A file that only others have commits to needs no copyright line.
    return Result(bom + "".join(lines), changes, has_filename, has_copyright or not years)


def parse_log(log):
    """Yields (hash, author's name, author's email, year, whether only header lines changed) per commit."""
    for commit in re.split(r"(?m)^\x01", log)[1:]:
        head, _, patch = commit.partition("\n")
        revision, name, email, year = head.split("\x1f")
        changed = []
        moved = False
        in_hunk = False
        for line in patch.split("\n"):
            if line.startswith("diff --git "):
                in_hunk = False
            elif line.startswith("@@"):
                in_hunk = True
            elif in_hunk and line[:1] in ("+", "-"):
                changed.append(line[1:])
            elif not in_hunk and line.startswith("rename "):
                moved = True
        header_only = bool(changed) and not moved and all(map(is_header_line, changed))
        yield revision, name, email, int(year), header_only


class Repository:
    def __init__(self, root):
        self.root = root
        try:
            top = self.git("rev-parse", "--show-toplevel").strip()
        except (OSError, subprocess.CalledProcessError):
            top = ""
        if not top or not os.path.samefile(top, root):
            raise Failure(f"{root} isn't the root of a git repository")
        if self.git("rev-parse", "--is-shallow-repository").strip() == "true":
            raise Failure(f"{root} doesn't have its whole git history, which the years come from")
        self.has_commits = (
            subprocess.run(
                ["git", "rev-parse", "-q", "--verify", "HEAD"], cwd=root, capture_output=True
            ).returncode
            == 0
        )
        self.ignored = self.read_ignored_revisions()

    def git(self, *args, stdin="", **env):
        result = subprocess.run(
            ["git", *args],
            cwd=self.root,
            input=os.fsencode(stdin),
            capture_output=True,
            check=True,
            env={**os.environ, "GIT_LITERAL_PATHSPECS": "1", **env},
        )
        return result.stdout.decode("utf-8", "surrogateescape")

    def read_ignored_revisions(self):
        try:
            with open(os.path.join(self.root, ".git-blame-ignore-revs"), encoding="utf-8") as file:
                return {line.partition("#")[0].strip() for line in file} - {""}
        except FileNotFoundError:
            return set()

    def read(self, path):
        # Bytes that aren't UTF-8 are written back as they were.
        with open(os.path.join(self.root, path), encoding="utf-8", errors="surrogateescape", newline="") as file:
            return file.read()

    def write(self, path, text):
        with open(
            os.path.join(self.root, path), "w", encoding="utf-8", errors="surrogateescape", newline=""
        ) as file:
            file.write(text)

    def files(self):
        listed = self.git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        paths = sorted({path for path in listed.split("\0") if path.endswith(".cs")})
        # A deleted file is listed until its removal is staged. A link's target has a header of its own.
        paths = [
            path
            for path in paths
            if os.path.isfile(full := os.path.join(self.root, path)) and not os.path.islink(full)
        ]
        attributes = self.git(
            "check-attr", "-z", "--stdin", "linguist-vendored", stdin="\0".join(paths)
        ).split("\0")
        vendored = {
            path
            for path, value in zip(attributes[::3], attributes[2::3])
            if value not in ("unspecified", "unset", "false")
        }
        return [path for path in paths if path not in vendored]

    def uncommitted(self, paths):
        """Returns the files with uncommitted changes to more than the header, and the path in the last
        commit of each file that has been renamed since."""
        if not self.has_commits:
            return set(paths), {}
        with tempfile.TemporaryDirectory() as folder:
            # git only finds renames to files that are in the index. The user's own index stays as it is.
            index = os.path.join(folder, "index")
            original = os.path.join(self.root, self.git("rev-parse", "--git-path", "index").strip())
            if os.path.exists(original):
                shutil.copyfile(original, index)
            untracked = self.git("ls-files", "-z", "--others", "--exclude-standard").split("\0")
            untracked = [path for path in untracked if path.endswith(".cs")]
            if untracked:
                self.git(
                    "add",
                    "--intent-to-add",
                    "--pathspec-from-file=-",
                    "--pathspec-file-nul",
                    stdin="\0".join(untracked),
                    GIT_INDEX_FILE=index,
                )
            fields = iter(
                self.git(
                    "diff", "--name-status", "-z", "-M", "--no-ext-diff", "HEAD", GIT_INDEX_FILE=index
                ).split("\0")
            )
        wanted = set(paths)
        changed = set()
        renamed = {}
        for status in fields:
            if not status:
                break
            path = next(fields)
            if status[0] == "R":
                old, path = path, next(fields)
                renamed[path] = old
            if path not in wanted:
                continue
            if status[0] == "M":
                committed = self.git("show", f"HEAD:{path}")
                if without_header(committed) == without_header(self.read(path)):
                    continue
            changed.add(path)
        return changed, renamed

    def history(self, path):
        if not self.has_commits:
            return History()
        log = self.git(
            "log",
            # Not with --reverse: git then stops following the file at its last rename.
            "--follow",
            "--no-show-signature",
            "--format=%x01%H%x1f%aN%x1f%aE%x1f%cd",
            "--date=format:%Y",
            "--patch",
            "--unified=0",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            "--",
            path,
        )
        commits = list(parse_log(log))
        counted = [commit for commit in commits if commit[0] not in self.ignored and not commit[4]]
        history = History()
        # A file has an author even if every commit to it is ignored.
        for _, name, email, year, _ in counted or commits:
            if email.lower() == AUTHOR_EMAIL:
                history.own.add(year)
            else:
                history.others.setdefault(name, set()).add(year)
        return history


def parse_options(args):
    options = set(args)
    unknown = [arg for arg in args if arg not in OPTIONS]
    if unknown:
        raise Failure(f"unknown argument: {unknown[0]} (--help lists the options)")
    if "--check" in options and options & {"--apply", "--update-missing"}:
        raise Failure("--check changes nothing, so it can't be combined with --apply or --update-missing")
    return options


def print_files(heading, files):
    if files:
        print(f"\n{len(files)} {heading}:")
        for file in files:
            print(f"  {file}")


def run(root, options):
    repository = Repository(root)
    paths = repository.files()
    texts = {path: repository.read(path) for path in paths}

    if "--if-used" in options:
        used = sum(map(has_own_copyright, texts.values()))
        if used * 2 <= len(paths):
            print(f"Most of the .cs files have no copyright line ({used} of {len(paths)} do); not checking them.")
            return 0

    changed, renamed = repository.uncommitted(paths)
    with ThreadPoolExecutor() as executor:
        histories = list(executor.map(lambda path: repository.history(renamed.get(path, path)), paths))

    check = "--check" in options
    update_missing = check or "--update-missing" in options
    all_changes = []
    no_filename = []
    no_copyright = []
    by_others = []
    unwritable = []
    for path, history in zip(paths, histories):
        text = texts[path]
        years = set(history.own)
        if path in changed or not (history.own or history.others):
            years.add(date.today().year)
        result = update_header(text, os.path.basename(path), format_years(years), update_missing)
        if not result.has_filename:
            no_filename.append(path)
        if not result.has_copyright:
            no_copyright.append(path)
        if history.others and not names_others(text):
            names = (f"{name} ({format_years(years)})" for name, years in sorted(history.others.items()))
            by_others.append(f"{path}: {', '.join(names)}")
        if result.changes and "--apply" in options:
            try:
                repository.write(path, result.text)
            except OSError as error:
                unwritable.append(f"{path}: {error.strerror}")
                continue
        all_changes += [f"{path}: {change}" for change in result.changes]

    if check:
        if not all_changes:
            print(f"The headers of all {len(paths)} .cs files are right.")
            return 0
        print(f"{len(all_changes)} problem(s) with the headers of .cs files, and what would correct them:")
        for change in all_changes:
            print(f"  {change}")
        print("Correct them with: scripts/update_headers.py --apply --update-missing")
        return 1

    for change in all_changes:
        print(change)
    if "--apply" in options:
        print(f"{len(all_changes)} change(s) made in {len(paths)} .cs files.")
    else:
        print(f"{len(all_changes)} change(s) to make in {len(paths)} .cs files (--apply makes them).")
    print_files("file(s) without their name in the first line (--update-missing adds it)", no_filename)
    print_files(f"file(s) without {AUTHOR_NAME}'s copyright line (--update-missing adds it)", no_copyright)
    if "--apply" not in options:
        print_files("file(s) that others have commits to, and whose header names nobody else", by_others)
    print_files("file(s) that couldn't be written, and are unchanged", unwritable)
    return 1 if unwritable else 0


def main(args):
    if "-h" in args or "--help" in args:
        print(__doc__.strip())
        return 0
    try:
        # Not resolved, so that a mod's scripts link leads to that mod.
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return run(root, parse_options(args))
    except Failure as error:
        print(f"update_headers.py: {error}", file=sys.stderr)
    except subprocess.CalledProcessError as error:
        message = os.fsdecode(error.stderr).strip()
        print(f"update_headers.py: {' '.join(error.cmd[:2])} failed: {message}", file=sys.stderr)
    return 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
