#!/usr/bin/env python3
"""Keeps a history of the results of a mod's DevTools test runs, and lists the slowest tests.

Usage: test_history.py launch SAVE_DIR [PLAN]
       test_history.py record SAVE_DIR
       test_history.py slowest SAVE_DIR [COUNT]

  launch   gabs-launch.sh runs this before it builds the mod. Notes the time, the mod's commit, whether
           its working tree has changes, and the test plan in SAVE_DIR/test-launch.json.
  record   wait_for_test_runner.sh runs this once a run has ended. Adds the results in SAVE_DIR/Test.log
           to the history and deletes test-launch.json, so that a run is added only once. Without that
           file, it does nothing.
  slowest  run_tests.sh --slowest runs this. Lists the COUNT (default 20) slowest tests of the version by
           the median duration of their last 10 passed runs. Exits with 1 if there are none.

SAVE_DIR is the mod's .savedatafolder/<version>. The history is .savedatafolder/test-history.jsonl, with
one JSON object per test and run:

  started   when the run was launched (UTC); the same for all tests of a run
  version   RimWorld version
  commit    the mod's commit, or null outside a Git repository
  dirty     whether the working tree had changes, untracked files included and documentation excluded
  seed      run seed, or null if the log doesn't have it
  fixture, test, outcome (Passed, Failed, Skipped, Canceled, NotRun or Pending)
  ms        duration in whole milliseconds, without the setup of the fixture's scene
  plan, job only for a test plan: its name, and that of the job that ran the test, null if the job
            didn't finish

With verboseLogging off, Test.log only has the failed tests, so only these are recorded.
"""

import json
import re
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

RUNS = 10
# Mostly what bump_check_fingerprint in bump_check_lib.sh leaves out, and the copies report.py keeps.
NOT_CODE = (".savedatafolder", "*.md", "*.md.orig", "*SteamDescription.txt")
SEED = re.compile(r"Starting tests with seed: (\d+)")
RESULT = re.compile(
    r"(--\t)?\[(Passed|Failed|Skipped|Canceled|NotRun|Pending)\] +(.+?) \((\d+) ms\)(?:  .*)?"
)
# The only test of the fixture that DevTools logs for each job of a test plan, after the job's own tests.
JOB_TEST = "WaitForProcess"


def history_file(save_dir):
    return save_dir.parent / "test-history.jsonl"


def git(project, *args):
    result = subprocess.run(
        ["git", "-C", str(project), *args], capture_output=True, text=True, check=False
    )
    return result.stdout.strip() if result.returncode == 0 else None


def launch(save_dir, plan=""):
    project = save_dir.parent.parent
    status = git(project, "status", "--porcelain", "--", ".", *(f":(exclude){path}" for path in NOT_CODE))
    info = {
        "started": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "version": save_dir.name,
        "commit": git(project, "rev-parse", "--verify", "HEAD"),
        "dirty": bool(status),
    }
    if plan:
        info["plan"] = plan
    (save_dir / "test-launch.json").write_text(json.dumps(info), encoding="utf-8")


def parse(log, is_plan):
    """Returns a dictionary for each test in the text of a Test.log."""
    tests = []
    seed = fixture = None
    without_job = 0
    for line in log.splitlines():
        if match := SEED.fullmatch(line):
            seed = int(match[1])
        elif match := RESULT.fullmatch(line):
            is_test, outcome, name, ms = match.groups()
            if not is_test:
                fixture = name
            elif is_plan and name == JOB_TEST:
                for test in tests[without_job:]:
                    test["job"] = fixture
                without_job = len(tests)
            else:
                test = {"seed": seed, "fixture": fixture, "test": name, "outcome": outcome}
                test["ms"] = int(ms)
                if is_plan:
                    test["job"] = None
                tests.append(test)
    return tests


def record(save_dir):
    launch_file = save_dir / "test-launch.json"
    try:
        info = json.loads(launch_file.read_text(encoding="utf-8"))
        launch_file.unlink()
    except FileNotFoundError:
        return
    log = (save_dir / "Test.log").read_text(encoding="utf-8-sig", errors="replace")
    lines = [
        json.dumps({**info, **test}, ensure_ascii=False) + "\n" for test in parse(log, "plan" in info)
    ]
    with open(history_file(save_dir), "a", encoding="utf-8") as history:
        history.write("".join(lines))


def slowest(save_dir, count="20"):
    passed = {}
    file = history_file(save_dir)
    for line in file.read_text(encoding="utf-8").splitlines() if file.exists() else []:
        try:
            test = json.loads(line)
        except json.JSONDecodeError:
            continue  # Cut off when the script was killed.
        if test["version"] == save_dir.name and test["outcome"] == "Passed":
            key = (test.get("plan"), test.get("job"), test["fixture"], test["test"])
            passed.setdefault(key, []).append(test)
    if not passed:
        print(f"No passed tests on RimWorld {save_dir.name} in {file}")
        return 1
    rows = []
    for (plan, job, fixture, name), runs in passed.items():
        durations = [run["ms"] for run in runs[-RUNS:]]
        where = f"  (plan {plan}, job {job})" if plan else ""
        rows.append(
            (statistics.median(durations), durations, runs[-1]["started"][:10], f"{fixture}.{name}{where}")
        )
    rows.sort(key=lambda row: (-row[0], row[3]))
    print(f"Slowest tests on RimWorld {save_dir.name}, by the median of their last {RUNS} passed runs:")
    print(f"{'median ms':>9}  {'last ms':>7}  {'runs':>4}  {'last run':<10}  test")
    for median, durations, date, name in rows[: int(count)]:
        print(f"{median:>9.0f}  {durations[-1]:>7}  {len(durations):>4}  {date}  {name}")
    return 0


def main():
    commands = {"launch": launch, "record": record, "slowest": slowest}
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    limit = 2 if args[:1] == ["record"] else 3
    if not 2 <= len(args) <= limit or args[0] not in commands:
        print(__doc__.strip(), file=sys.stderr)
        return 4
    if args[0] == "slowest" and len(args) == 3 and not re.fullmatch(r"[1-9][0-9]*", args[2]):
        print("COUNT needs a positive whole number", file=sys.stderr)
        return 4
    return commands[args[0]](Path(args[1]).absolute(), *args[2:])


if __name__ == "__main__":
    sys.exit(main())
