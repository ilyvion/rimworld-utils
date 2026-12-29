#!/usr/bin/env python3
"""Lists what changed in DevTools since the files in devtools/ were last compared with its source.

Usage: scripts/check_devtools_docs.py [--mark-checked]

  --mark-checked  record that devtools/ matches the commit that is checked out in ../Third-Party/DevTools.
                  Only for after comparing them.

The commit that devtools/ was last compared with is in the "devtools checked" comment in
devtools/overview.md. Its content is compared with the commit that is checked out, so a rebuild of
DevTools' develop that changes no code isn't reported. Only the parts of DevTools that devtools/ describes
count. Uncommitted changes there are listed, but don't count.

It always checks rimworld-utils itself, also when called through a mod's scripts symlink.

Exit codes: 0 nothing changed, or DevTools isn't on this machine; 1 something changed, or the recorded
commit no longer exists; 2 usage error, no valid comment in overview.md, or git failed.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEVTOOLS = ROOT.parent / "Third-Party" / "DevTools"
OVERVIEW = ROOT / "devtools" / "overview.md"
# The parts of DevTools that devtools/ describes.
PATHS = ["DevTools", "DevTools.TestAdapter", "Directory.Build.props"]
CHECKED_RE = re.compile(r"<!-- devtools checked: ([0-9a-f]{40}) -->")


def run_git(*args):
    return subprocess.run(["git", "-C", DEVTOOLS, *args], capture_output=True, encoding="utf-8")


def git(*args):
    result = run_git(*args)
    if result.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.rstrip("\n")


def indent(text):
    return "\n".join(f"  {line}" for line in text.splitlines())


def main(args):
    if args in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    if args not in ([], ["--mark-checked"]):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    if not (DEVTOOLS / ".git").exists():
        print(f"Skipped: DevTools isn't in {DEVTOOLS}")
        return 0

    text = OVERVIEW.read_text(encoding="utf-8")
    comments = CHECKED_RE.findall(text)
    if len(comments) != 1:
        raise RuntimeError(f"{OVERVIEW} needs one '<!-- devtools checked: <full commit hash> -->' comment")
    checked = comments[0]
    head = git("rev-parse", "HEAD")

    if args:
        OVERVIEW.write_text(text.replace(checked, head), encoding="utf-8")
        print(f"Recorded that devtools/ matches DevTools {head}")
        return 0

    uncommitted = git("status", "--short", "--", *PATHS)
    if uncommitted:
        print(f"Uncommitted changes in DevTools, which aren't compared:\n{indent(uncommitted)}")

    then = "correct devtools/ where it differs, and run scripts/check_devtools_docs.py --mark-checked"
    if run_git("cat-file", "-e", f"{checked}^{{commit}}").returncode != 0:
        print(
            f"DevTools no longer has the commit that devtools/ was last compared with ({checked}).\n"
            f"Compare devtools/ with all of its source, {then}"
        )
        return 1

    changes = git("diff", "--stat", checked, head, "--", *PATHS)
    if not changes:
        print("DevTools has no committed changes since devtools/ was last compared with it")
        return 0
    print(
        f"DevTools has changed since devtools/ was last compared with it:\n{indent(changes)}\n"
        f"Read the changes, {then}:\n"
        f"  git -C {DEVTOOLS} diff {checked} {head} -- {' '.join(PATHS)}"
    )
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(2)
