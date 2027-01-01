#!/usr/bin/env python3
"""Lists what changed in DevTools since the files in devtools/ were last compared with its source, the names
in devtools/ that don't exist, and the DevTools projects with another Harmony version than Common.props.

Usage: scripts/check_devtools_docs.py [--mark-checked]

  --mark-checked  record that devtools/ matches the commit that is checked out in ../Third-Party/DevTools.
                  Only for after comparing them.

The commit that devtools/ was last compared with is in the "devtools checked" comment in
devtools/overview.md. Its content is compared with the commit that is checked out, so a rebuild of
DevTools' develop that changes no code isn't reported. Only the parts of DevTools that devtools/ describes
count. Uncommitted changes there are listed, but don't count.

A name is a capitalized word in code in devtools/*.md. It has to occur in that commit's source or file
names, with or without the "Attribute" suffix, in TestKit/ or scripts/, or in OTHER_NAMES below. The public
methods of DevTools' Expect that assertions.md doesn't name are listed too.

The Harmony package and version for RimWorld 1.7 has to be the same in Common.props and, in that commit, in
DevTools' project and that of its tests.

It always checks rimworld-utils itself, also when called through a mod's scripts symlink.

Exit codes: 0 nothing to report, or DevTools isn't on this machine; 1 something changed, the recorded commit
no longer exists, a name is unknown or missing, or a Harmony version differs; 2 usage error, no valid
comment in overview.md, no methods found in Expect.cs, no Harmony version found, or git failed.
"""

import io
import re
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ElementTree
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEVTOOLS = ROOT.parent / "Third-Party" / "DevTools"
OVERVIEW = ROOT / "devtools" / "overview.md"
# The parts of DevTools that devtools/ describes.
PATHS = ["DevTools", "DevTools.TestAdapter", "Directory.Build.props"]
EXPECT = "DevTools/Testing/Expect.cs"
# DevTools' projects that reference Harmony.
HARMONY_PROJECTS = ["DevTools/DevTools.csproj", "Test_DevTools/Test_DevTools.csproj"]
QUOTED_VERSION_RE = re.compile(r"'(\d+\.\d+)'")
WORD_RE = re.compile(r"[A-Za-z_]\w*")
NAME_RE = re.compile(r"\b[A-Z]\w+")
INLINE_CODE_RE = re.compile(r"(`+)(.+?)\1")
EXPECT_METHOD_RE = re.compile(r"^\s*public static [^(=\n]*?(\w+)(?:<[^>(\n]*>)?\(", re.MULTILINE)
# Names in devtools/ that are meant to be there, although neither DevTools nor this repository has them.
OTHER_NAMES = set(
    # The game, .NET, MSBuild and other tools
    """
    Alias AnyThing AssemblyBuilderAccess Biotech CountHeldOf DefOfHelper FilePathForSavedGame ForceTo GABP_
    GenFilePaths Getter HarmonyPatch IfModActive IsDisabledFor JobDefOf LogException OutputPath PauseOnLoad
    PersistedAssemblyBuilder ProduceReferenceAssembly RebindAllDefOfs SIGKILL SaveGame SetPriority ThingsOfDef
    ThinkTreeDef TradePriceImprovement TradeSession Tradeable TryExecute TryOpenComms TypeLoadException
    WorkTypeIsDisabled
    """.split()
    # Other mods
    + """
    Achtung BiotechForGravship BiotechForGravshipTests CancelTradeFromShuttle Capture EndToEndTests
    ExpectSaleCompleted ExtraMapPool FixtureAssemblyBuilder GameSaveLoadSceneTests Gravship ManagerJobProductionSceneTests MapTests
    NeuralSuperchargerOwnership PatchAttributeScannerTests RealisticOrbitalTrade Sale SellAndWaitForCompletion
    SettingsSnapshot SocialEXPFromTrade StripScene SuperchargerScene TacticsModeRedux TradeScene
    WaitForPartialLoad
    """.split()
    # RimTest Redux, and what the docs say that DevTools doesn't have
    + """
    AfterEach BeforeEach BetweenExclusive BetweenInclusive Contain EqualTo Explicit Ignore Is IsInstanceOf
    SameReferenceAs SameValueAs ShouldThrow TestSuite ThatCollection ThatFunc Throw Timeout
    """.split()
    # Placeholders and examples
    + """
    AndWaitForLanding BarTests Copies CopiesAllFields FixtureName Inspect MyMod NOT OtherMod PawnStartsWaiting
    ReturnsNullBoundsWhenTradeableHasNoThing SomeComp TestName Thing_Human WithCountTests XScene
    """.split()
)
CHECKED_RE = re.compile(r"<!-- devtools checked: ([0-9a-f]{40}) -->")


def run_git(*args):
    return subprocess.run(["git", "-C", DEVTOOLS, *args], capture_output=True, encoding="utf-8")


def git(*args):
    result = run_git(*args)
    if result.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.rstrip("\n")


def words(text):
    return set(WORD_RE.findall(text))


def known_names(commit):
    """The words in DevTools' source at a commit, in the names of all its files, and in TestKit/ and scripts/."""
    archive = subprocess.run(["git", "-C", DEVTOOLS, "archive", commit], capture_output=True)
    if archive.returncode != 0:
        raise RuntimeError(f"git archive failed: {archive.stderr.decode(errors='replace').strip()}")
    names = set()
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as files:
        for file in files:
            names |= words(file.name)
            if file.isfile() and any(file.name == path or file.name.startswith(f"{path}/") for path in PATHS):
                names |= words(files.extractfile(file).read().decode("utf-8", errors="ignore"))
    for folder in ("TestKit", "scripts"):
        for path in (ROOT / folder).rglob("*"):
            parts = path.relative_to(ROOT).parts
            if path == Path(__file__).resolve() or any(p.endswith("-tests") or p in ("bin", "obj") for p in parts):
                continue
            if path.is_file():
                names |= words(path.name) | words(path.read_text(encoding="utf-8", errors="ignore"))
    return names


def names_in_code(path):
    """The capitalized words in a Markdown file's code, each with the first line it is on."""
    names = {}
    in_block = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_block = not in_block
            continue
        for code in [line] if in_block else [match[2] for match in INLINE_CODE_RE.finditer(line)]:
            for name in NAME_RE.findall(code):
                names.setdefault(name, number)
    return names


def name_problems(commit):
    known = known_names(commit) | OTHER_NAMES
    documented = {path: names_in_code(path) for path in sorted(OVERVIEW.parent.glob("*.md"))}
    problems = []
    unknown = [
        f"{path.relative_to(ROOT)}:{line}: {name}"
        for path, names in documented.items()
        for name, line in names.items()
        if name not in known and f"{name}Attribute" not in known
    ]
    if unknown:
        problems.append(
            "devtools/ has names that DevTools doesn't have. Correct them, or add a name from the game, a mod or\n"
            "an example to OTHER_NAMES in scripts/check_devtools_docs.py:\n" + indent("\n".join(unknown))
        )

    methods = dict.fromkeys(EXPECT_METHOD_RE.findall(git("show", f"{commit}:{EXPECT}")))
    if not methods:
        raise RuntimeError(f"found no public methods in DevTools' {EXPECT}")
    missing = [name for name in methods if name not in documented.get(OVERVIEW.parent / "assertions.md", {})]
    if missing:
        problems.append("devtools/assertions.md lacks methods of Expect:\n" + indent("\n".join(missing)))
    return problems


def harmony_for_1_7(name, text):
    """The Harmony package and version that an MSBuild file references for RimWorld 1.7."""

    def search(element):
        versions = QUOTED_VERSION_RE.findall(element.get("Condition", ""))
        if versions and "1.7" not in versions:
            return
        package = element.get("Include", "")
        if element.tag == "PackageReference" and package in ("Lib.Harmony", "Lib.Harmony.Ref"):
            yield f"{package} {element.get('Version')}"
        for child in element:
            yield from search(child)

    try:
        found = list(search(ElementTree.fromstring(text.lstrip("\ufeff"))))
    except ElementTree.ParseError as error:
        raise RuntimeError(f"{name} isn't valid XML: {error}") from error
    if not found:
        raise RuntimeError(f"found no Harmony version for 1.7 in {name}")
    return ", ".join(found)


def harmony_problems(commit):
    expected = harmony_for_1_7("Common.props", (ROOT / "Common.props").read_text(encoding="utf-8"))
    different = [
        f"{project}: {harmony}"
        for project in HARMONY_PROJECTS
        if (harmony := harmony_for_1_7(project, git("show", f"{commit}:{project}"))) != expected
    ]
    if not different:
        return []
    return [
        f"DevTools has another Harmony for RimWorld 1.7 than Common.props, which has {expected}.\n"
        "Change it on DevTools' fork/rimworld-1.6 branch:\n" + indent("\n".join(different))
    ]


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

    problems = name_problems(head) + harmony_problems(head)
    if problems:
        print("\n".join(problems))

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
        return 1 if problems else 0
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
