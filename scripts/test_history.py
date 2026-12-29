#!/usr/bin/env python3
"""Keeps a history of the results of a mod's DevTools test runs, and lists slow and flaky tests.

Usage: test_history.py launch SAVE_DIR [PLAN]
       test_history.py record SAVE_DIR
       test_history.py failures SAVE_DIR
       test_history.py slowest SAVE_DIR [COUNT]
       test_history.py flaky SAVE_DIR

  launch    gabs-launch.sh runs this before it builds the mod. Notes the time, the mod's commit, whether
            its working tree has changes, a fingerprint of the code, and the test plan in
            SAVE_DIR/test-launch.json.
  record    wait_for_test_runner.sh runs this once a run has ended. Adds the results in SAVE_DIR/Test.log
            to the history and deletes test-launch.json, so that a run is added only once. Without that
            file, it does nothing.
  failures  wait_for_test_runner.sh runs this after a failed run. For each failed test that also ran
            before, prints how many of its last 20 runs failed and with which seeds, and whether it is
            flaky. Prints nothing if the results in SAVE_DIR/Test.log aren't in the history.
  slowest   run_tests.sh --slowest runs this. Lists the COUNT (default 20) slowest tests of the version by
            the median duration of their last 10 passed runs. Exits with 1 if there are none.
  flaky     run_tests.sh --flaky runs this. Lists the version's tests that both passed and failed with the
            same fingerprint, those that failed most often first, counting only the runs of such code.
            Exits with 1 if there are none.

SAVE_DIR is the mod's .savedatafolder/<version>. The history is .savedatafolder/test-history.jsonl, with
one JSON object per test and run:

  started   when the run was launched (UTC); the same for all tests of a run
  version   RimWorld version
  commit    the mod's commit, or null outside a Git repository
  dirty     whether the working tree had changes, untracked files included and documentation excluded
  fingerprint
            the same for runs of the same code, committed or not: that of the mod and of the user's other
            mods that the launch installs with it (own_mods.py), documentation excluded. Null if one of
            them has no commit. Doesn't tell versions of the game or of Workshop mods apart. Runs
            recorded before this field existed don't have it.
  seed      run seed, or null if the log doesn't have it
  fixture, test, outcome (Passed, Failed, Skipped, Canceled, NotRun or Pending)
            test is null for a fixture that failed although none of its tests did, such as in its scene
            change, [OneTimeSetUp] or [OneTimeTearDown]
  ms        duration in whole milliseconds, without the setup of the fixture's scene
  plan, job only for a test plan: its name, and that of the job that ran the test, null if the job
            didn't finish

With verboseLogging off, Test.log only has the failed tests, so only these are recorded.
"""

import hashlib
import json
import re
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

SCRIPTS = Path(__file__).resolve().parent
RUNS = 10
FAILURE_RUNS = 20
MAX_FAILURES = 20
MAX_SEEDS = 5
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


def code_fingerprint(project, save_dir, plan):
    """Identifies the code of the mod and of the user's other mods installed with it, or returns None."""
    command = [sys.executable, str(SCRIPTS / "own_mods.py"), str(project), save_dir.name]
    command += ["--mod-list", str(save_dir / "Config/ModsConfig.xml")]
    if plan:
        command += ["--plan", plan]
    own_mods = subprocess.run(command, capture_output=True, text=True, check=False)
    if own_mods.returncode != 0:
        return None
    others = sorted(line.split("\t", 1)[1] for line in own_mods.stdout.splitlines())
    fingerprints = []
    for folder in [str(project), *others]:
        result = subprocess.run(
            ["bash", "-c", 'source "$1" && bump_check_fingerprint', "bash", str(SCRIPTS / "bump_check_lib.sh")],
            cwd=folder,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return None
        fingerprints.append(result.stdout.strip())
    return hashlib.sha1("\n".join(fingerprints).encode()).hexdigest()[:16]


def launch(save_dir, plan=""):
    project = save_dir.parent.parent
    status = git(project, "status", "--porcelain", "--", ".", *(f":(exclude){path}" for path in NOT_CODE))
    info = {
        "started": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "version": save_dir.name,
        "commit": git(project, "rev-parse", "--verify", "HEAD"),
        "dirty": bool(status),
        "fingerprint": code_fingerprint(project, save_dir, plan),
    }
    if plan:
        info["plan"] = plan
    (save_dir / "test-launch.json").write_text(json.dumps(info), encoding="utf-8")


def parse(log, is_plan):
    """Returns a dictionary for each test, and each fixture that failed by itself, in the text of a Test.log."""
    tests = []
    seed = fixture = None
    without_job = 0
    failed_fixture = None  # The index of the current fixture's own failure, while none of its tests failed.
    for line in log.splitlines():
        if match := SEED.fullmatch(line):
            seed = int(match[1])
        elif match := RESULT.fullmatch(line):
            is_test, outcome, name, ms = match.groups()
            if not is_test:
                fixture = name
                failed_fixture = len(tests) if outcome == "Failed" else None
                if outcome != "Failed":
                    continue
                name = None
            elif failed_fixture is not None and (outcome == "Failed" or (is_plan and name == JOB_TEST)):
                del tests[failed_fixture]
                failed_fixture = None
            if is_plan and name == JOB_TEST:
                for test in tests[without_job:]:
                    test["job"] = fixture
                without_job = len(tests)
                continue
            test = {"seed": seed, "fixture": fixture, "test": name, "outcome": outcome, "ms": int(ms)}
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


def read_history(save_dir):
    """The recorded tests of the version, oldest first."""
    file = history_file(save_dir)
    tests = []
    for line in file.read_text(encoding="utf-8").splitlines() if file.exists() else []:
        try:
            test = json.loads(line)
        except json.JSONDecodeError:
            continue  # Cut off when the script was killed.
        if test["version"] == save_dir.name:
            tests.append(test)
    return tests


def test_key(test):
    return test.get("plan"), test.get("job"), test["fixture"], test["test"]


def label(key):
    plan, job, fixture, name = key
    where = f"  (plan {plan}, job {job})" if plan else ""
    return f"{fixture}.{name}{where}" if name else f"{fixture} (outside its tests){where}"


class Run(NamedTuple):
    failed: bool
    seed: int | None
    fingerprint: str | None
    date: str


def runs_by_test(tests):
    """The runs in which each test passed or failed, oldest first, by test_key.

    A fixture by itself (test null) passed in a run in which some of its tests passed and none failed.
    """
    fixtures = {}
    for test in tests:
        if test["outcome"] in ("Passed", "Failed"):
            run = fixtures.setdefault((*test_key(test)[:3], test["started"]), [])
            run.append(test)
    runs = {}
    for (plan, job, fixture, started), results in fixtures.items():
        failed = {}
        # Fixtures in different namespaces can have the same name.
        for test in results:
            failed[test["test"]] = failed.get(test["test"], False) or test["outcome"] == "Failed"
        if not any(failed.values()):
            failed[None] = False
        for name, has_failed in failed.items():
            run = Run(has_failed, results[0]["seed"], results[0].get("fingerprint"), started[:10])
            runs.setdefault((plan, job, fixture, name), []).append(run)
    return runs


def flaky_runs(runs):
    """Those of a test's runs whose code it both passed and failed with."""
    passed, failed = (
        {run.fingerprint for run in runs if run.fingerprint and run.failed == outcome}
        for outcome in (False, True)
    )
    return [run for run in runs if run.fingerprint in passed & failed]


def failed_seeds(runs):
    """The newest seeds that a test failed with, as text."""
    seeds = list(dict.fromkeys(run.seed for run in reversed(runs) if run.failed and run.seed is not None))
    if not seeds:
        return ""
    more = ", …" if len(seeds) > MAX_SEEDS else ""
    return f"seed{'s' if len(seeds) > 1 else ''} {', '.join(map(str, seeds[:MAX_SEEDS]))}{more}"


def failures(save_dir):
    tests = read_history(save_dir)
    if not tests:
        return 0
    latest = [test for test in tests if test["started"] == tests[-1]["started"]]
    log = (save_dir / "Test.log").read_text(encoding="utf-8-sig", errors="replace")
    logged = parse(log, "plan" in latest[0])
    info = ("started", "version", "commit", "dirty", "fingerprint", "plan")
    if logged != [{key: value for key, value in test.items() if key not in info} for test in latest]:
        return 0
    runs = runs_by_test(tests)
    rows = []
    for key in dict.fromkeys(test_key(test) for test in latest if test["outcome"] == "Failed"):
        recent = runs[key][-FAILURE_RUNS:]
        if len(recent) < 2:
            continue
        is_flaky = bool(flaky_runs(recent))
        text = f"  {label(key)}: failed {sum(run.failed for run in recent)} of the last {len(recent)} runs"
        if seeds := failed_seeds(recent):
            text += f", with {seeds}"
        if is_flaky:
            text += "; flaky: it both passed and failed with the same code"
        rows.append((not is_flaky, text))
    if rows:
        print(f"Recorded runs of the failed tests on RimWorld {save_dir.name}, this one included:")
        rows.sort(key=lambda row: row[0])
        for _, text in rows[:MAX_FAILURES]:
            print(text)
        if len(rows) > MAX_FAILURES:
            print(f"  and {len(rows) - MAX_FAILURES} more tests")
    return 0


def flaky(save_dir):
    rows = []
    compared = 0
    for key, runs in runs_by_test(read_history(save_dir)).items():
        fingerprints = [run.fingerprint for run in runs if run.fingerprint]
        compared += key[3] is not None and len(set(fingerprints)) < len(fingerprints)
        if mixed := flaky_runs(runs):
            failed = [run for run in mixed if run.failed]
            count = f"{len(failed)} of {len(mixed)}"
            rows.append((-len(failed) / len(mixed), label(key), count, failed[-1].date, failed_seeds(mixed)))
    if not rows:
        print(
            f"No flaky tests on RimWorld {save_dir.name}. Recorded tests that ran more than once with the "
            f"same code: {compared}"
        )
        return 1
    print(f"Tests that both passed and failed with the same code on RimWorld {save_dir.name}:")
    print(f"{'failed':>10}  {'last failed':<11}  test")
    for _, name, count, date, seeds in sorted(rows):
        print(f"{count:>10}  {date:<11}  {name}{f'  (failed with {seeds})' if seeds else ''}")
    return 0


def slowest(save_dir, count="20"):
    passed = {}
    for test in read_history(save_dir):
        if test["outcome"] == "Passed":
            passed.setdefault(test_key(test), []).append(test)
    if not passed:
        print(f"No passed tests on RimWorld {save_dir.name} in {history_file(save_dir)}")
        return 1
    rows = []
    for key, runs in passed.items():
        durations = [run["ms"] for run in runs[-RUNS:]]
        rows.append((statistics.median(durations), durations, runs[-1]["started"][:10], label(key)))
    rows.sort(key=lambda row: (-row[0], row[3]))
    print(f"Slowest tests on RimWorld {save_dir.name}, by the median of their last {RUNS} passed runs:")
    print(f"{'median ms':>9}  {'last ms':>7}  {'runs':>4}  {'last run':<10}  test")
    for median, durations, date, name in rows[: int(count)]:
        print(f"{median:>9.0f}  {durations[-1]:>7}  {len(durations):>4}  {date}  {name}")
    return 0


def main():
    commands = {
        "launch": launch,
        "record": record,
        "failures": failures,
        "slowest": slowest,
        "flaky": flaky,
    }
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    limit = 3 if args[:1] in (["launch"], ["slowest"]) else 2
    if not 2 <= len(args) <= limit or args[0] not in commands:
        print(__doc__.strip(), file=sys.stderr)
        return 4
    if args[0] == "slowest" and len(args) == 3 and not re.fullmatch(r"[1-9][0-9]*", args[2]):
        print("COUNT needs a positive whole number", file=sys.stderr)
        return 4
    return commands[args[0]](Path(args[1]).absolute(), *args[2:])


if __name__ == "__main__":
    sys.exit(main())
