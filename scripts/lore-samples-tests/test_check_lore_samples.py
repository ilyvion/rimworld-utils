#!/usr/bin/env python3
"""Tests for check_lore_samples.py, with a fake dotnet command. Run this file directly."""

import fcntl
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check_lore_samples.py"

FAKE_DOTNET = """#!/usr/bin/env bash
echo "$*" >>"$CALLS"
[[ "$*" != *"${FAIL:-none}"* ]]
"""

LORE = """## Use `Foo` for a bar

**Do:** add `<Publicize Include="Assembly-CSharp:Verse.Foo.bar" />`.

```csharp
void Run() { ... }
```

## Two of them

```csharp
first();
```

- in a list:

  ```csharp
  if (x)
      second();
  ```

```xml
<notCode />
```
"""

WRAPPER = """class A
{
    // sample: ui.md: Use `Foo`
    // sample: ui.md: Two of them #1
    // sample: ui.md: Two of them #2
}
"""


class CheckLoreSamplesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.repo = self.base / "rimworld-utils"
        self.write("rimworld-utils/lore/ui.md", LORE)
        self.write("rimworld-utils/LoreSamples.Check/Samples/Ui.cs", WRAPPER)
        self.write("bin/dotnet", FAKE_DOTNET)
        (self.base / "bin/dotnet").chmod(0o755)
        (self.repo / "scripts").mkdir()
        for script in (SCRIPT, *SCRIPT.parent.glob("*build_lock*.sh")):
            shutil.copy(script, self.repo / "scripts")

    def write(self, name, text):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def start_check(self, *args, script="rimworld-utils/scripts/check_lore_samples.py", **env):
        self.write("calls", "")
        return subprocess.Popen(
            [sys.executable, self.base / script, *args],
            env={
                **os.environ,
                "PATH": f"{self.base}/bin:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "CALLS": str(self.base / "calls"),
                **env,
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
        )

    def read_calls(self):
        return (self.base / "calls").read_text().splitlines()

    def read_builds(self):
        """The builds of the samples, without the calls for PatchCheck."""
        return [line for line in self.read_calls() if "LoreSamples.Check.csproj" in line]

    def run_check(self, *args, **options):
        process = self.start_check(*args, **options)
        stdout, stderr = process.communicate()
        self.builds = self.read_builds()
        return subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)

    def generated(self, name, variant="without-laboratory"):
        return (self.repo / "LoreSamples.Check/obj/samples" / variant / name).read_text(encoding="utf-8")

    def assert_problem(self, wrapper, message):
        self.write("rimworld-utils/LoreSamples.Check/Samples/Ui.cs", wrapper)
        result = self.run_check()
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn(message, result.stderr)

    def test_samples_replace_their_lines_and_keep_their_line_numbers(self):
        result = self.run_check()
        self.assertEqual((0, ""), (result.returncode, result.stderr))
        lore = self.repo / "lore/ui.md"
        wrapper = self.repo / "LoreSamples.Check/Samples/Ui.cs"
        self.assertEqual(
            f"""#line 1 "{wrapper}"
class A
{{
#line 6 "{lore}"
void Run() {{ }}
#line 4 "{wrapper}"
#line 12 "{lore}"
first();
#line 5 "{wrapper}"
#line 18 "{lore}"
if (x)
    second();
#line 6 "{wrapper}"
}}
""",
            self.generated("Ui.cs"),
        )

    def test_publicize_items_of_the_entries_are_used(self):
        self.run_check()
        self.assertIn('<Publicize Include="Assembly-CSharp:Verse.Foo.bar" />', self.generated("Publicize.props"))

    def test_an_unused_sample_is_reported_at_its_line(self):
        self.assert_problem(WRAPPER.replace("    // sample: ui.md: Two of them #2\n", ""), "lore/ui.md:18: no file")

    def test_a_sample_used_twice_is_reported(self):
        self.assert_problem(WRAPPER + "// sample: ui.md: Use `Foo`\n", "Ui.cs:7: the sample is already used in Ui.cs:3")

    def test_a_line_that_names_no_single_sample_is_reported(self):
        for line, message in (
            ("ui.md: Renamed", "no entry with a C# sample in lore/ui.md for 'Renamed'"),
            ("other.md: Use `Foo`", "no entry with a C# sample in lore/other.md"),
            ("ui.md: o", "2 entries with a C# sample"),
            ("ui.md: Two of them", "the entry has 2 C# samples"),
            ("ui.md: Two of them #3", "the entry has no C# sample #3"),
        ):
            with self.subTest(line):
                self.assert_problem(f"{WRAPPER}// sample: {line}\n", f"Ui.cs:7: {message}")

    def test_both_versions_are_built_with_output_folders_of_their_own(self):
        self.run_check()
        self.assertEqual(2, len(self.builds))
        for version in ("1.6", "1.7"):
            build = next(line for line in self.builds if f"RimWorldVersion={version} " in line)
            self.assertIn("LoreSamplesWithLaboratory=false", build)
            self.assertIn(f"BaseIntermediateOutputPath=obj/lore-samples-check/without-laboratory/{version}/", build)
            self.assertIn(f"OutDir={self.repo}/LoreSamples.Check/bin/without-laboratory/{version}/", build)

    def test_a_failed_build_fails_the_run_and_the_other_version_is_still_built(self):
        for version in ("1.6", "1.7"):
            with self.subTest(version):
                self.assertEqual(1, self.run_check(FAIL=f"RimWorldVersion={version}").returncode)
                self.assertEqual(2, len(self.builds))

    def patch_checks(self):
        return [line for line in self.read_calls() if "PatchCheck.dll" in line]

    def test_the_patches_of_both_versions_are_checked_against_their_own_references(self):
        self.assertEqual(0, self.run_check().returncode)
        tool = self.repo / "PatchCheck/bin/lore-samples-check/without-laboratory/PatchCheck.dll"
        samples = self.repo / "LoreSamples.Check/bin/without-laboratory"
        self.assertEqual(
            [
                f"{tool} {samples}/{version}/LoreSamples.Check.dll {samples}/{version}/references.txt"
                for version in ("1.6", "1.7")
            ],
            self.patch_checks(),
        )

    def test_a_wrong_patch_fails_the_run_and_the_other_version_is_still_checked(self):
        for version in ("1.6", "1.7"):
            with self.subTest(version):
                self.assertEqual(1, self.run_check(FAIL=f"{version}/references.txt").returncode)
                self.assertEqual(2, len(self.patch_checks()))

    def test_only_versions_that_compiled_have_their_patches_checked(self):
        self.run_check(FAIL="RimWorldVersion=1.6")
        (check,) = self.patch_checks()
        self.assertIn("/1.7/references.txt", check)

    def test_a_failed_build_of_patch_check_fails_the_run(self):
        result = self.run_check(FAIL="PatchCheck.csproj")
        self.assertEqual(1, result.returncode)
        self.assertIn("PatchCheck doesn't build", result.stderr)
        self.assertEqual([], self.patch_checks())

    def test_each_variant_builds_patch_check_in_folders_of_its_own(self):
        self.write("ilyvion.Laboratory/Source/ilyvion.Laboratory/ilyvion.Laboratory.csproj", "")
        for variant, args in (("without-laboratory", ()), ("with-laboratory", ("--with-laboratory",))):
            self.run_check(*args)
            (build,) = (line for line in self.read_calls() if "PatchCheck.csproj" in line)
            self.assertIn(f"BaseIntermediateOutputPath=obj/lore-samples-check/{variant}/", build)
            self.assertIn(f"OutDir={self.repo}/PatchCheck/bin/lore-samples-check/{variant}/", build)

    def test_with_laboratory_needs_its_checkout(self):
        result = self.run_check("--with-laboratory")
        self.assertEqual(2, result.returncode)
        self.assertIn("Missing checkout: ../ilyvion.Laboratory/", result.stderr)
        self.assertEqual([], self.builds)

        self.write("ilyvion.Laboratory/Source/ilyvion.Laboratory/ilyvion.Laboratory.csproj", "")
        self.assertEqual(0, self.run_check("--with-laboratory").returncode)
        self.assertEqual(2, sum("LoreSamplesWithLaboratory=true" in line for line in self.builds))

    def test_only_a_run_with_the_laboratory_waits_for_another_scripts_build(self):
        self.write("ilyvion.Laboratory/Source/ilyvion.Laboratory/ilyvion.Laboratory.csproj", "")
        self.write("home/.cache/rimworld-utils/build-lock", "/another/mod\n")
        with open(self.base / "home/.cache/rimworld-utils/build-lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(0, self.run_check().returncode)
            self.assertEqual(2, len(self.builds))

            process = self.start_check("--with-laboratory")
            self.addCleanup(process.communicate)
            self.addCleanup(process.kill)
            # Also ready when the script exits, and then without a line.
            ready, _, _ = select.select([process.stderr], [], [], 60)
            self.assertTrue(ready, "the script neither waited nor exited")
            self.assertEqual("Waiting for another build to finish: /another/mod\n", process.stderr.readline())
            time.sleep(0.5)  # Time for a build that doesn't wait after all.
            self.assertEqual([], self.read_builds())
        process.communicate()
        self.assertEqual(0, process.returncode)
        self.assertEqual(2, len(self.read_builds()))

    def test_each_variant_has_a_folder_of_its_own_for_the_samples(self):
        self.write("ilyvion.Laboratory/Source/ilyvion.Laboratory/ilyvion.Laboratory.csproj", "")
        for variant, args in (("without-laboratory", ()), ("with-laboratory", ("--with-laboratory",))):
            self.run_check(*args)
            self.assertEqual(2, sum(f"LoreSamplesFolder=obj/samples/{variant}/ " in line for line in self.builds))
        for variant in ("without-laboratory", "with-laboratory"):
            self.assertIn("first();", self.generated("Ui.cs", variant))

    def test_a_mods_scripts_symlink_checks_rimworld_utils(self):
        (self.base / "mod").mkdir()
        (self.base / "mod/scripts").symlink_to(self.repo / "scripts")
        self.assertEqual(0, self.run_check(script="mod/scripts/check_lore_samples.py").returncode)
        self.assertIn("first();", self.generated("Ui.cs"))

    def test_an_unknown_argument_is_rejected(self):
        self.assertEqual(2, self.run_check("unknown").returncode)
        self.assertEqual([], self.builds)


if __name__ == "__main__":
    unittest.main()
