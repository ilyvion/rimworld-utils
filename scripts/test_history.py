#!/usr/bin/env python3
"""Keeps a history of the results of a mod's DevTools test runs, and lists slow and flaky tests.

Usage: test_history.py launch SAVE_DIR GAME_DIR STEAM_COMMON [PLAN]...
       test_history.py record SAVE_DIR
       test_history.py failures SAVE_DIR
       test_history.py slowest SAVE_DIR [COUNT]
       test_history.py flaky SAVE_DIR

  launch    gabs-launch.sh runs this before it builds the mod. Notes the time, the mod's commit, whether
            its working tree has changes, and for each test run of the launch a fingerprint of the code, the
            game and the active mods, and the test plan in SAVE_DIR/test-launch.json. GAME_DIR is the folder
            of the game that is launched, STEAM_COMMON the steamapps/common folder next to the Workshop's.
            There is one PLAN for each run, in order: the name of its test plan, or an empty text for a run
            without one. Without any, there is one run without a plan.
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

  started   when the game was launched (UTC); the same for all tests of a launch
  version   RimWorld version
  commit    the mod's commit, or null outside a Git repository
  dirty     whether the working tree had changes, untracked files included and documentation excluded
  fingerprint
            the same for runs of the same code with the same game and mods. Covers the code, committed or
            not, of the mod and of the user's other mods that the launch installs with it (own_mods.py),
            documentation excluded; the game's build; the active mods, their order and their versions;
            and the settings in Config/Prefs.xml and the mods' Config/Mod_*.xml, without the values in
            NOT_SETTINGS, which change without anyone changing a setting. Null if one of the user's
            mods has no commit, or the game's build isn't known. Runs recorded before this field existed
            don't have it.
  seed      run seed, or null if the log doesn't have it
  fixture, test, outcome (Passed, Failed, Skipped, Canceled, NotRun or Pending)
            test is null for a fixture that failed although none of its tests did, such as in its scene
            change, [OneTimeSetUp] or [OneTimeTearDown]
  ms        duration in whole milliseconds, without the setup of the fixture's scene
  plan, job only for a test plan: its name, and that of the job that ran the test, null if the job
            didn't finish

With verboseLogging off, Test.log only has the failed tests, so only these are recorded.

record also shortens the history: a fixture's results in a run stay only while the run is one of the
newest 20 of at least one of its tests, for each version and job of a test plan. A test that hasn't run in
the 30 days before the version's newest run counts as renamed or deleted: no run stays for its sake, and
slowest and flaky leave it out.
"""

import hashlib
import json
import re
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from own_mods import names_in, plan_file
from smoke_mods import installed_mods, package_id, read_about

SCRIPTS = Path(__file__).resolve().parent
RUNS = 10
FAILURE_RUNS = 20
KEPT_RUNS = 20  # At least RUNS and FAILURE_RUNS.
MAX_AGE = timedelta(days=30)
MAX_FAILURES = 20
MAX_SEEDS = 5
# Mostly what bump_check_fingerprint in bump_check_lib.sh leaves out, and the copies report.py keeps.
NOT_CODE = (".savedatafolder", "*.md", "*.md.orig", "*SteamDescription.txt")
# Values that change without anyone changing a setting, by file in Config.
NOT_SETTINGS = {
    # A launch without GABS switches on runInBackground. The others are only positions of windows.
    "Prefs.xml": {"runInBackground", "windowPositionX", "windowPositionY", "devPalettePosition"},
    # Load times, saved after starts that drew its window. Another mod that saves such values by itself
    # would keep its runs from having the same fingerprint.
    "Mod_*_LoadingProgressMod.xml": {
        "lastLoadingModHash",
        "lastLoadingTime",
        "loadingTimes",
        "loadingTimesMeasuredToMenu",
    },
}
# DevTools writes this line before each run, if the launch has more than one.
RUN_START = re.compile(r"^Test run \d+ of \d+: .*\n", re.MULTILINE)
RUN_PLAN = re.compile(r"Test run \d+ of \d+: test plan ")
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


def run_fingerprint(project, save_dir, game, steam_common, plan):
    """Identifies the code of the mod and of the user's other mods installed with it, the game's build and
    the active mods with their settings, or returns None."""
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
        fingerprint = code_fingerprint(folder)
        if fingerprint is None:
            return None
        fingerprints.append(fingerprint)
    abouts = [read_about(Path(folder)) for folder in [project, *others]]
    own_ids = {package_id(about) for about in abouts if about is not None}
    try:
        fingerprints += environment(project, save_dir, game, steam_common, plan, own_ids)
    except OSError as error:
        print(f"The game or its mods can't be identified: {error}", file=sys.stderr)
        return None
    return hashlib.sha1("\n".join(fingerprints).encode()).hexdigest()[:16]


# The runs of a launch mostly have the same mods.
@lru_cache(maxsize=None)
def code_fingerprint(folder):
    """Identifies the code of the mod in a folder, or returns None. Test projects can compile companion
    tools, so these and their tests count."""
    command = 'source "$1" && bump_check_fingerprint --with-tools'
    result = subprocess.run(
        ["bash", "-c", command, "bash", str(SCRIPTS / "bump_check_lib.sh")],
        cwd=folder,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


@lru_cache(maxsize=None)
def files_hash(folder):
    """Identifies the names and contents of a folder's files, leaving out .git."""
    digest = hashlib.sha1()
    for file in sorted(folder.rglob("*")):
        name = file.relative_to(folder)
        if ".git" not in name.parts and file.is_file():
            digest.update(f"{name}\0{hashlib.sha1(file.read_bytes()).hexdigest()}\n".encode())
    return digest.hexdigest()


def workshop_manifests(steam_common):
    """The ID of the installed version of each of the game's Workshop items, by item ID."""
    try:
        text = (steam_common.parent / "workshop/appworkshop_294100.acf").read_text(encoding="utf-8")
    except OSError:
        return {}
    # The details after it name the newest version, which may not be installed yet.
    installed = text.partition('"WorkshopItemsInstalled"')[2].partition('"WorkshopItemDetails"')[0]
    return dict(re.findall(r'"(\d+)"\s*\{[^{}]*?"manifest"\s*"(\d+)"', installed))


def settings(config):
    """Lines that identify the settings of the game and the mods in a Config folder."""
    lines = []
    for file in sorted([*config.glob("Prefs.xml"), *config.glob("Mod_*.xml")]):
        text = file.read_bytes()
        ignored = next((names for pattern, names in NOT_SETTINGS.items() if file.match(pattern)), set())
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            pass
        else:
            for parent in list(root.iter()):
                for child in [child for child in parent if child.tag in ignored]:
                    parent.remove(child)
            text = ET.canonicalize(ET.tostring(root, encoding="unicode"), strip_text=True).encode()
        lines.append(f"settings {file.name} {hashlib.sha1(text).hexdigest()}")
    return lines


def environment(project, save_dir, game, steam_common, plan, own_ids):
    """Lines that name the game's build, the settings, the active mods in load order, and the versions of
    those that aren't in own_ids."""
    lines = ["game " + (game / "Version.txt").read_text(encoding="utf-8-sig").strip()]
    try:
        items = ET.parse(save_dir / "Config/ModsConfig.xml").iterfind("activeMods/li")
        names = [(li.text or "").strip().lower() for li in items]
    except (OSError, ET.ParseError):
        names = []
    if plan and (file := plan_file(project, plan)):
        names += names_in(file)
    lines += [f"active {name}" for name in names]
    lines += settings(save_dir / "Config")

    manifests = workshop_manifests(steam_common)
    local = installed_mods([game / "Mods"])
    workshop = installed_mods([steam_common.parent / "workshop/content/294100"])
    for name in dict.fromkeys(names):
        # The game adds _steam to the ID of a Workshop mod that is also in the Mods folder.
        mod_id = name.removesuffix("_steam")
        if name in own_ids:
            continue
        if name == mod_id and name in local:
            lines.append(f"local {name} {files_hash(local[name][0])}")
        if mod_id in workshop:
            # Not the files' times: some mods write to their own folder whenever the game starts.
            folder = workshop[mod_id][0]
            lines.append(f"workshop {name} {manifests.get(folder.name) or files_hash(folder)}")
    return lines


def launch(save_dir, game, steam_common, *plans):
    project = save_dir.parent.parent
    status = git(project, "status", "--porcelain", "--", ".", *(f":(exclude){path}" for path in NOT_CODE))
    info = {
        "started": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "version": save_dir.name,
        "commit": git(project, "rev-parse", "--verify", "HEAD"),
        "dirty": bool(status),
        "runs": [
            {
                "fingerprint": run_fingerprint(project, save_dir, Path(game), Path(steam_common), plan),
                **({"plan": plan} if plan else {}),
            }
            for plan in plans or [""]
        ],
    }
    (save_dir / "test-launch.json").write_text(json.dumps(info), encoding="utf-8")


def split_runs(log):
    """The part of a Test.log's text that belongs to each run, in order."""
    return RUN_START.split(log)[1:] or [log]


def parse(log, is_plan):
    """Returns a dictionary for each test, and each fixture that failed by itself, in the text of a run."""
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
    runs = info.pop("runs")
    # After a crash, the log lacks the runs that hadn't started.
    lines = [
        json.dumps({**info, **run, **test}, ensure_ascii=False) + "\n"
        for run, part in zip(runs, split_runs(log))
        for test in parse(part, "plan" in run)
    ]
    file = history_file(save_dir)
    with open(file, "a", encoding="utf-8") as history:
        history.write("".join(lines))
    shorten(file)


def shorten(file):
    """Removes each fixture's results of a run in which none of its tests has one of its newest KEPT_RUNS
    runs, of those that passed or failed, or of the others. Tests that no longer run don't count. The
    results of a fixture in a run stay together, since runs_by_test takes the fixture's own outcome from
    all of them."""
    entries = list(read_entries(file))
    newest = {}  # The starts of the newest runs, for each test.
    kept = set()
    current = current_tests([test for _, test in entries])
    for _, test in reversed(entries):
        key = (test["version"], *test_key(test))
        if key not in current:
            continue
        starts = newest.setdefault((key, test["outcome"] in ("Passed", "Failed")), set())
        if test["started"] in starts or len(starts) < KEPT_RUNS:
            starts.add(test["started"])
            kept.add((*key[:-1], test["started"]))
    lines = [
        line for line, test in entries if (test["version"], *test_key(test)[:-1], test["started"]) in kept
    ]
    if len(lines) < len(entries):
        shortened = file.with_name(file.name + ".new")
        shortened.write_text("".join(lines), encoding="utf-8")
        shortened.replace(file)


def read_entries(file):
    """Yields each line of the history, oldest first, with the test in it."""
    if not file.exists():
        return
    with open(file, encoding="utf-8") as history:
        for line in history:
            try:
                yield line, json.loads(line)
            except json.JSONDecodeError:
                continue  # Cut off when the script was killed.


def read_history(save_dir):
    """The recorded tests of the version, oldest first."""
    return [test for _, test in read_entries(history_file(save_dir)) if test["version"] == save_dir.name]


def test_key(test):
    return test.get("plan"), test.get("job"), test["fixture"], test["test"]


def current_tests(tests):
    """The version and test_key of each test that has run in the MAX_AGE before the version's newest run.

    A fixture by itself (test null) has run whenever one of its tests has.
    """
    newest = {}  # The start of the newest run, for each version and each test.
    for test in tests:
        version, key = test["version"], test_key(test)
        for ran in (version, (version, *key), (version, *key[:3], None)):
            newest[ran] = max(newest.get(ran, ""), test["started"])
    starts = {ran: datetime.fromisoformat(started) for ran, started in newest.items()}
    return {
        ran for ran, start in starts.items() if isinstance(ran, tuple) and starts[ran[0]] - start <= MAX_AGE
    }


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
    parts = split_runs(log)
    # A log with one run doesn't say whether it is of a plan.
    plans = [RUN_PLAN.match(start) for start in RUN_START.findall(log)] or ["plan" in latest[0]]
    logged = [test for part, plan in zip(parts, plans) for test in parse(part, bool(plan))]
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
    tests = read_history(save_dir)
    current = current_tests(tests)
    for key, runs in runs_by_test(tests).items():
        if (save_dir.name, *key) not in current:
            continue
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
    tests = read_history(save_dir)
    current = current_tests(tests)
    for test in tests:
        if test["outcome"] == "Passed" and (save_dir.name, *test_key(test)) in current:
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
    least, most = {"launch": (4, len(args)), "slowest": (2, 3)}.get(args[0] if args else "", (2, 2))
    if not least <= len(args) <= most or args[0] not in commands:
        print(__doc__.strip(), file=sys.stderr)
        return 4
    if args[0] == "slowest" and len(args) == 3 and not re.fullmatch(r"[1-9][0-9]*", args[2]):
        print("COUNT needs a positive whole number", file=sys.stderr)
        return 4
    return commands[args[0]](Path(args[1]).absolute(), *args[2:])


if __name__ == "__main__":
    sys.exit(main())
