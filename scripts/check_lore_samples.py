#!/usr/bin/env python3
"""Compiles the C# samples in rimworld-utils' lore/ for RimWorld 1.6 and 1.7, and checks their Harmony patches.

Usage: scripts/check_lore_samples.py [--with-laboratory]

Always checks rimworld-utils' own lore/, also when called through a mod's scripts symlink. The files in
LoreSamples.Check/Samples/ put each sample in a class or method, and declare what it uses but doesn't show:

  // sample: ui.md: Size a label that can wrap with `Text.CalcHeight`

This line stands for the C# block of the entry in lore/ui.md whose heading contains the text. If the entry
has several blocks, ' #1', ' #2' and so on at the end of the line choose one. Every block has to be used.
'{ ... }' in a sample compiles as an empty body. The Publicize items that the entries of the samples
contain are used in the build.

A sample that needs ilyvion's Laboratory stands in '#if USE_LABORATORY' and is only compiled with
--with-laboratory, which needs the checkout in ../ilyvion.Laboratory. All output goes to
LoreSamples.Check/bin/, LoreSamples.Check/obj/samples/, PatchCheck/bin/lore-samples-check/ and the projects'
obj/lore-samples-check/, in folders of its own for each variant, so a run with the option and one without can
overlap. With the option, compiling waits until no other script is compiling a mod (build_lock_lib.sh). The
compiler's warnings are errors, and errors name the line in lore/. Analyzers don't run.

PatchCheck then looks for the methods, fields and properties that the compiled samples patch or look up with
AccessTools in the reference assemblies, and compares the patches' parameter names with theirs. It runs no
sample, and lists the targets that are only known at runtime as 'not checked'.

Exit codes: 0 every sample compiled and its patches fit; 1 a sample didn't compile, has a wrong patch or
isn't used exactly once, or PatchCheck failed; 2 usage error or a missing checkout.
"""

import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VERSIONS = ("1.6", "1.7")
FENCE_RE = re.compile(r"^(\s*)(`{3,})\s*(\S*)")
SAMPLE_RE = re.compile(r"^\s*// sample: (\S+\.md): (.+?)(?: #(\d+))?\s*$")
PUBLICIZE_RE = re.compile(r'<Publicize Include="[^"]+" />')
OMITTED_BODY_RE = re.compile(r"\{ \.\.\. \}")


class Entry:
    def __init__(self, file, heading):
        self.file = file
        self.heading = heading
        self.lines = []
        self.samples = []  # (number of the first line, lines)


def read_entries(path):
    entries = [Entry(path, "")]
    fence = None
    sample = None
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        marker = FENCE_RE.match(line)
        if fence:
            if marker and marker[2].startswith(fence[2]) and not marker[3]:
                fence = sample = None
            elif sample is not None:
                sample.append(line.removeprefix(fence[1]))
        elif marker:
            fence = marker
            if marker[3] in ("csharp", "cs", "c#"):
                sample = []
                entries[-1].samples.append((number + 1, sample))
        elif line.startswith("## "):
            entries.append(Entry(path, line.removeprefix("## ")))
        entries[-1].lines.append(line)
    return entries


class Generator:
    def __init__(self, root):
        self.root = root
        self.entries = {path.name: read_entries(path) for path in sorted((root / "lore").glob("*.md"))}
        self.used = {}
        self.publicize = set()
        self.problems = []

    def problem(self, path, number, message):
        self.problems.append(f"{path.relative_to(self.root)}:{number}: {message}")

    def find(self, wrapper, number, file, text, index):
        entries = [entry for entry in self.entries.get(file, []) if text in entry.heading and entry.samples]
        if len(entries) != 1:
            found = "no entry" if not entries else f"{len(entries)} entries"
            self.problem(wrapper, number, f"{found} with a C# sample in lore/{file} for '{text}'")
            return None
        entry = entries[0]
        if index is None and len(entry.samples) > 1:
            self.problem(wrapper, number, f"the entry has {len(entry.samples)} C# samples: add ' #1' or another number")
            return None
        index = int(index or 1)
        if not 1 <= index <= len(entry.samples):
            self.problem(wrapper, number, f"the entry has no C# sample #{index}")
            return None
        first, lines = entry.samples[index - 1]
        if (entry.file, first) in self.used:
            self.problem(wrapper, number, f"the sample is already used in {self.used[entry.file, first]}")
            return None
        self.used[entry.file, first] = f"{wrapper.name}:{number}"
        self.publicize.update(PUBLICIZE_RE.findall("\n".join(entry.lines)))
        return entry.file, first, lines

    def fill(self, wrapper):
        """Returns a wrapper file's text with the samples in it."""
        output = [f'#line 1 "{wrapper}"']
        for number, line in enumerate(wrapper.read_text(encoding="utf-8").splitlines(), start=1):
            reference = SAMPLE_RE.match(line)
            if not reference:
                output.append(line)
                continue
            sample = self.find(wrapper, number, *reference.groups())
            if sample:
                file, first, lines = sample
                output.append(f'#line {first} "{file}"')
                output += [OMITTED_BODY_RE.sub("{ }", code) for code in lines]
            output.append(f'#line {number + 1} "{wrapper}"')
        return "\n".join(output) + "\n"

    def generate(self, folder):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        for wrapper in sorted((self.root / "LoreSamples.Check" / "Samples").glob("*.cs")):
            (folder / wrapper.name).write_text(self.fill(wrapper), encoding="utf-8")
        items = "".join(f"        {item}\n" for item in sorted(self.publicize))
        (folder / "Publicize.props").write_text(
            f"<Project>\n    <ItemGroup>\n{items}    </ItemGroup>\n</Project>\n", encoding="utf-8"
        )
        for entries in self.entries.values():
            for entry in entries:
                for first, _ in entry.samples:
                    if (entry.file, first) not in self.used:
                        self.problem(entry.file, first, "no file in LoreSamples.Check/Samples/ uses this sample")


def build(root, variant):
    project = root / "LoreSamples.Check"
    with_laboratory = variant == "with-laboratory"

    lock = [root / "scripts" / "with_build_lock.sh"] if with_laboratory else []

    def build_version(version):
        # These properties also apply to the Laboratory. stderr isn't captured, so that a message about
        # waiting for the lock is shown at once.
        return subprocess.run(
            [
                *lock,
                "dotnet",
                "build",
                project / "LoreSamples.Check.csproj",
                "--nologo",
                "--property",
                f"RimWorldVersion={version}",
                "--property",
                f"LoreSamplesWithLaboratory={str(with_laboratory).lower()}",
                "--property",
                f"LoreSamplesFolder=obj/samples/{variant}/",
                "--property",
                f"BaseIntermediateOutputPath=obj/lore-samples-check/{variant}/{version}/",
                "--property",
                f"OutDir={project}/bin/{variant}/{version}/",
            ],
            cwd=root,
            stdout=subprocess.PIPE,
            encoding="utf-8",
            check=False,
        )

    # Both builds of ilyvion.Laboratory unpack its last release into the same folder.
    with ThreadPoolExecutor(max_workers=1 if with_laboratory else len(VERSIONS)) as pool:
        results = list(pool.map(build_version, VERSIONS))
    compiled = []
    for version, result in zip(VERSIONS, results, strict=True):
        print(f"== Samples in lore/ for RimWorld {version}, {variant}")
        print(result.stdout, end="", flush=True)
        if result.returncode == 0:
            compiled.append(version)
    return compiled


def check_patches(root, variant, versions):
    """Returns whether the Harmony patches in the samples compiled for these versions fit the game."""
    output = root / "PatchCheck" / "bin" / "lore-samples-check" / variant
    result = subprocess.run(
        [
            "dotnet",
            "build",
            root / "PatchCheck" / "PatchCheck.csproj",
            "--nologo",
            "--property",
            f"BaseIntermediateOutputPath=obj/lore-samples-check/{variant}/",
            "--property",
            f"OutDir={output}/",
        ],
        cwd=root,
        stdout=subprocess.PIPE,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        print(result.stdout, end="")
        print("PatchCheck doesn't build, so the samples' patches weren't checked.", file=sys.stderr)
        return False
    fits = True
    for version in versions:
        samples = root / "LoreSamples.Check" / "bin" / variant / version
        print(f"== Patches in the samples for RimWorld {version}, {variant}", flush=True)
        command = ["dotnet", output / "PatchCheck.dll", samples / "LoreSamples.Check.dll", samples / "references.txt"]
        fits &= subprocess.run(command, cwd=root, check=False).returncode == 0
    return fits


def main(args):
    if args and args != ["--with-laboratory"]:
        print(__doc__.strip(), file=sys.stderr)
        return 0 if args[0] in ("-h", "--help") else 2
    with_laboratory = bool(args)

    root = Path(__file__).resolve().parent.parent
    laboratory = "ilyvion.Laboratory/Source/ilyvion.Laboratory/ilyvion.Laboratory.csproj"
    if with_laboratory and not (root.parent / laboratory).is_file():
        print(f"Missing checkout: ../{laboratory}", file=sys.stderr)
        return 2

    generator = Generator(root)
    variant = "with-laboratory" if with_laboratory else "without-laboratory"
    generator.generate(root / "LoreSamples.Check" / "obj" / "samples" / variant)
    for problem in generator.problems:
        print(problem, file=sys.stderr)
    compiled = build(root, variant)
    fits = not compiled or check_patches(root, variant, compiled)
    return 0 if len(compiled) == len(VERSIONS) and fits and not generator.problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
