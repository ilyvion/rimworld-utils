#!/usr/bin/env python3
"""Works out what withdrawing a release goes back to. withdraw_release.yml runs it; it changes nothing.

Usage: scripts/plan_withdrawal.py <tag>

Run it in the mod's repository, with all tags fetched. GITHUB_REPOSITORY in the environment is the repository on
GitHub (owner/name), whose releases it lists with gh. That needs a token with write access, since GitHub shows drafts
to nobody else.

It prints these lines, for $GITHUB_OUTPUT:
  previous=<tag>              the newest regular release before <tag> that isn't withdrawn (a draft)
  already_draft=<bool>        whether <tag> is withdrawn already
  start=<time>, end=<time>    Unix times of the commits of the two tags: what players had before <tag> is the newest
                              upload to the Workshop from start until before end
  description_changed=<bool>  whether SteamDescription.txt differs between the two tags
  preview_changed=<bool>      whether About/Preview.png does

Exit codes:
  0  the lines were printed
  1  the release can't be withdrawn, or gh or git failed; the reason is on stderr
  4  usage error

Tests: scripts/release-workflow-tests/test_plan_withdrawal.py
"""

import json
import os
import re
import subprocess
import sys

REGULAR_TAG = re.compile(r"v(\d+(?:\.\d+)+)")


class PlanError(Exception):
    pass


def run(*command):
    result = subprocess.run(command, capture_output=True, encoding="utf-8", check=False)
    if result.returncode != 0:
        raise PlanError(f"{' '.join(command[:3])} failed: {result.stderr.strip()}")
    return result.stdout


def version(tag):
    match = REGULAR_TAG.fullmatch(tag)
    return tuple(map(int, match[1].split("."))) if match else None


def commit_time(tag):
    return int(run("git", "log", "-1", "--format=%ct", f"refs/tags/{tag}"))


def differs(old, new, path):
    return bool(run("git", "diff", "--name-only", f"refs/tags/{old}", f"refs/tags/{new}", "--", path).strip())


def plan(tag):
    if version(tag) is None:
        raise PlanError(f"{tag} isn't the tag of a regular release, such as v1.2.0.")
    command = ("gh", "release", "list", "--repo", os.environ["GITHUB_REPOSITORY"], "--limit", "1000")
    releases = json.loads(run(*command, "--json", "tagName,isDraft,isPrerelease"))
    drafts = {r["tagName"]: r["isDraft"] for r in releases if not r["isPrerelease"] and version(r["tagName"])}
    if tag not in drafts:
        raise PlanError(f"There is no release {tag}.")

    published = sorted((t for t, draft in drafts.items() if not draft and t != tag), key=version)
    newer = [t for t in published if version(t) > version(tag)]
    if newer:
        raise PlanError(f"{newer[-1]} is newer than {tag}, so players have that one. Withdraw it first.")
    if not published:
        raise PlanError(f"There is no release before {tag} to go back to.")
    previous = published[-1]
    return {
        "previous": previous,
        "already_draft": drafts[tag],
        "start": commit_time(previous),
        "end": commit_time(tag),
        "description_changed": differs(previous, tag, "SteamDescription.txt"),
        "preview_changed": differs(previous, tag, "About/Preview.png"),
    }


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        print("Usage: scripts/plan_withdrawal.py <tag>", file=sys.stderr)
        return 4
    if not os.environ.get("GITHUB_REPOSITORY"):
        print("GITHUB_REPOSITORY must be set.", file=sys.stderr)
        return 4
    try:
        result = plan(sys.argv[1])
    except PlanError as e:
        print(e, file=sys.stderr)
        return 1
    for name, value in result.items():
        print(f"{name}={str(value).lower() if isinstance(value, bool) else value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
