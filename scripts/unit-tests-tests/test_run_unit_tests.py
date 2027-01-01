#!/usr/bin/env python3
"""Tests for how run_unit_tests.sh runs the tests, and for UnitTestRunner. Run this file directly.

ScriptTests use a fake dotnet command, container engine and run_on_game_runtime.sh. RunnerTests build UnitTestRunner and a
small test project and run them on standard .NET. RealGameTests use the installed game and Harmony mod, and are skipped where
these are missing, as in CI.
"""

import functools
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

UTILS = Path(__file__).resolve().parent.parent.parent
ON_GAME_RUNTIME = UTILS / "scripts/run_on_game_runtime.sh"

FAKE_DOTNET = """#!/usr/bin/env bash
echo "dotnet $*" >>"$CALLS"
[[ "$1" != "${BROKEN:-none}" ]]
"""

FAKE_ON_GAME_RUNTIME = """#!/usr/bin/env bash
if [[ "$1" == --check ]]; then
    [[ -z "${NO_GAME:-}" ]] && exit
    echo "$NO_GAME" >&2
    exit 125
fi
echo "game $*" >>"$CALLS"
exit "${GAME_STATUS:-0}"
"""

# Writes a byte order mark to both streams, as Mono does for xunit's console runner.
FAKE_CONTAINER_ENGINE = r"""#!/usr/bin/env bash
printf '\xEF\xBB\xBF' >&2
printf '\xEF\xBB\xBF  Discovering: Mød\n'
echo "an error" >&2
exit "$MONO_STATUS"
"""


def run(command, **options):
    return subprocess.run(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", check=False, **options
    )


class ScriptTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.write("bin/dotnet", FAKE_DOTNET)
        self.write("rimworld-utils/scripts/run_on_game_runtime.sh", FAKE_ON_GAME_RUNTIME)
        for script in ("run_unit_tests.sh", "build_lock_lib.sh", "lib.sh"):
            shutil.copy(UTILS / "scripts" / script, self.base / "rimworld-utils/scripts")
        self.write("mod/Source/Mod.UnitTests/Mod.UnitTests.csproj", '<PackageReference Include="xunit" />')
        (self.base / "mod/scripts").symlink_to("../rimworld-utils/scripts")

    def write(self, name, text):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def run_script(self, *args, **env):
        calls = self.base / "calls"
        calls.write_text("")
        result = run(
            [self.base / "mod/scripts/run_unit_tests.sh", *args],
            env={
                **os.environ,
                "PATH": f"{self.base}/bin:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "CALLS": str(calls),
                **env,
            },
        )
        # Without the build, which comes first.
        self.calls = calls.read_text().splitlines()[1:]
        return result

    def test_both_runtimes_run_the_built_tests_where_the_game_is_installed(self):
        result = self.run_script("1.7")
        self.assertEqual(0, result.returncode, result.stdout)
        runner = self.base / "rimworld-utils/UnitTestRunner/UnitTestRunner.csproj"
        self.assertEqual(2, len(self.calls), self.calls)
        self.assertEqual(f"game --files Source/Mod.UnitTests/bin/1.7 {runner} Mod.UnitTests.dll", self.calls[0])
        self.assertTrue(self.calls[1].startswith("dotnet test --no-build "), self.calls)
        self.assertIn("Running on the game's own .NET runtime.\n", result.stdout)
        self.assertIn("Running on standard .NET.\n", result.stdout)

    def test_the_filter_is_passed_to_both_runtimes(self):
        self.run_script("--filter", "Some", "1.7")
        self.assertEqual(2, len(self.calls), self.calls)
        self.assertTrue(self.calls[0].endswith(" Mod.UnitTests.dll Some"), self.calls)
        self.assertIn(" --filter FullyQualifiedName~Some ", self.calls[1])

    def test_failing_tests_on_the_games_runtime_fail_the_run(self):
        for status in ("1", "125", "134"):
            with self.subTest(status):
                result = self.run_script("1.7", GAME_STATUS=status)
                self.assertEqual(1, result.returncode)
                self.assertIn("Failed for RimWorld: 1.7\n", result.stdout)
                self.assertIn("Failed on the game's own .NET runtime.\n", result.stdout)
                self.assertNotIn("Failed on standard .NET", result.stdout)
                self.assertEqual(2, len(self.calls), "standard .NET's result is shown too")

    def test_failing_tests_on_standard_dotnet_fail_the_run(self):
        result = self.run_script("1.7", BROKEN="test")
        self.assertEqual(1, result.returncode, result.stdout)
        self.assertIn("Failed on standard .NET, which CI uses.\nFailed for RimWorld: 1.7\n", result.stdout)
        self.assertNotIn("Failed on the game's own", result.stdout)

    def test_standard_dotnet_runs_them_without_the_game(self):
        result = self.run_script("--filter", "Some", "1.7", NO_GAME="It isn't installed.")
        self.assertEqual(0, result.returncode, result.stdout)
        self.assertEqual(1, len(self.calls))
        self.assertTrue(self.calls[0].startswith("dotnet test --no-build "), self.calls)
        self.assertIn(" --filter FullyQualifiedName~Some ", self.calls[0])
        self.assertIn(
            "Can't run on the game's own .NET runtime: It isn't installed.\nRunning on standard .NET.\n", result.stdout
        )

    def test_standard_dotnet_can_be_chosen(self):
        result = self.run_script("--standard-dotnet", "1.7")
        self.assertEqual(0, result.returncode, result.stdout)
        self.assertEqual(1, len(self.calls), self.calls)
        self.assertTrue(self.calls[0].startswith("dotnet test "), self.calls)
        self.assertNotIn("the game's own", result.stdout)

    def test_the_games_runtime_is_only_for_its_version(self):
        self.run_script("1.8")
        self.assertTrue(self.calls[0].startswith("dotnet test "), self.calls)

    def test_monos_output_has_no_byte_order_marks_and_keeps_its_exit_code(self):
        self.write("bin/engine", FAKE_CONTAINER_ENGINE)
        for status in (0, 1):
            with self.subTest(status):
                result = self.run_script("1.6", CONTAINER_ENGINE="engine", MONO_STATUS=str(status))
                self.assertEqual(status, result.returncode, result.stdout)
                self.assertIn("\n  Discovering: Mød\nan error\n", result.stdout)
                self.assertNotIn("\ufeff", result.stdout)

    def test_nothing_runs_after_a_failed_build(self):
        self.assertEqual(1, self.run_script("1.7", BROKEN="build").returncode)
        self.assertEqual([], self.calls)

    def test_usage_errors(self):
        for args in (("--unknown",), ("--filter",)):
            with self.subTest(args):
                result = self.run_script(*args)
                self.assertEqual(4, result.returncode, result.stdout)
                self.assertIn(args[0], result.stdout)
                self.assertEqual("", (self.base / "calls").read_text())


PROJECT = """
<Project Sdk="Microsoft.NET.Sdk">
    <PropertyGroup>
        <TargetFramework>net10.0</TargetFramework>
        <ImplicitUsings>enable</ImplicitUsings>
        <GenerateRuntimeConfigurationFiles>true</GenerateRuntimeConfigurationFiles>
        <CopyLocalLockFileAssemblies>true</CopyLocalLockFileAssemblies>
    </PropertyGroup>
    <ItemGroup>
        <PackageReference Include="xunit" Version="2.9.3" />
    </ItemGroup>
</Project>
"""

TESTS = """
using Xunit;
using Xunit.Abstractions;

namespace Sample;

public class Passing
{
    [Fact]
    public void Works() { }

    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    public void WorksForEach(int value) => Assert.True(value > 0);

    [Fact(Skip = "not now")]
    public void Skipped() { }
}

public class Failing(ITestOutputHelper output)
{
    [Fact]
    public void Breaks()
    {
        output.WriteLine("some output");
        Assert.Equal(1, 2);
    }
}

public sealed class BrokenFixture : IDisposable
{
    public void Dispose() => throw new InvalidOperationException("broken cleanup");
}

public class Cleanup(BrokenFixture fixture) : IClassFixture<BrokenFixture>
{
    [Fact]
    public void Runs() => Assert.NotNull(fixture);
}

public class Runtime
{
    // Standard .NET's string hashes are random.
    [Fact]
    public void HasTheGamesHashes() => Assert.Equal(1099313834, "abc".GetHashCode());
}
"""


@functools.cache
def build_sample():
    """The folder with the built sample tests in tests/, and the runner next to them in app/."""
    folder = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(folder.cleanup)
    base = Path(folder.name).resolve()
    (base / "Sample.csproj").write_text(PROJECT, encoding="utf-8")
    (base / "Tests.cs").write_text(TESTS, encoding="utf-8")
    sample = ["dotnet", "build", base / "Sample.csproj", "--nologo", "--output", base / "tests"]
    # Other scripts build the runner in the same folder.
    runner = [
        UTILS / "scripts/with_build_lock.sh",
        *("dotnet", "build", UTILS / "UnitTestRunner/UnitTestRunner.csproj", "--nologo", "--output", base / "runner"),
    ]
    with ThreadPoolExecutor() as pool:
        for result in pool.map(run, (sample, runner)):
            if result.returncode != 0:
                raise AssertionError(result.stdout)
    # As run_on_game_runtime.sh does: everything in one folder, without a list of what may be loaded.
    shutil.copytree(base / "tests", base / "app")
    shutil.copytree(base / "runner", base / "app", dirs_exist_ok=True)
    for file in (base / "app").glob("*.deps.json"):
        file.unlink()
    return base


class RunnerTests(unittest.TestCase):
    def run_tests(self, *args):
        return run(["dotnet", build_sample() / "app/UnitTestRunner.dll", *args])

    def test_passing_tests_pass(self):
        result = self.run_tests("Sample.dll", "Sample.Passing.")
        self.assertEqual(0, result.returncode, result.stdout)
        self.assertIn("Skipped Sample.Passing.Skipped: not now\n", result.stdout)
        self.assertIn("Passed! Failed: 0, Passed: 3, Skipped: 1, Total: 4, on ", result.stdout)

    def test_a_failure_is_printed_with_its_message_place_and_output(self):
        result = self.run_tests("Sample.dll", "Failing")
        self.assertEqual(1, result.returncode)
        self.assertIn("Failed Sample.Failing.Breaks\n", result.stdout)
        for text in ("Assert.Equal() Failure", "Tests.cs:line ", "  some output\n", "Failed! Failed: 1, Passed: 0, "):
            self.assertIn(text, result.stdout)

    def test_an_error_outside_a_test_fails_the_run(self):
        result = self.run_tests("Sample.dll", "Cleanup")
        self.assertEqual(1, result.returncode, result.stdout)
        self.assertIn("broken cleanup", result.stdout)
        self.assertIn("Failed! Failed: 1, Passed: 1, ", result.stdout)

    def test_the_filter_ignores_case_and_all_tests_run_without_one(self):
        self.assertIn("Total: 3, ", self.run_tests("Sample.dll", "passing.WORKS").stdout)
        self.assertIn("Total: 7, ", self.run_tests("Sample.dll").stdout)

    def test_a_filter_without_matches_passes_and_says_so(self):
        result = self.run_tests("Sample.dll", "Missing")
        self.assertEqual((0, "No test matches 'Missing'.\n"), (result.returncode, result.stdout))

    def test_wrong_arguments_are_rejected(self):
        for args in ([], ["Missing.dll"], ["Sample.dll", "a", "b"]):
            with self.subTest(args):
                self.assertEqual(2, self.run_tests(*args).returncode)


@unittest.skipUnless(run([ON_GAME_RUNTIME, "--check"]).returncode == 0, "needs RimWorld 1.7 for Linux, its Harmony mod and jq")
class RealGameTests(RunnerTests):
    """The same tests on the game's runtime, and one that only passes there."""

    def run_tests(self, *args):
        project = UTILS / "UnitTestRunner/UnitTestRunner.csproj"
        result = run([ON_GAME_RUNTIME, "--files", build_sample() / "tests", project, *args])
        # Another session's build can be going on.
        result.stdout = re.sub(r"(?m)^Waiting for another build to finish: .*\n", "", result.stdout)
        return result

    def test_the_tests_run_on_the_games_runtime(self):
        result = self.run_tests("Sample.dll", "Runtime")
        self.assertEqual(0, result.returncode, result.stdout)
        self.assertIn("RimWorld/System.Private.CoreLib.dll\n", result.stdout)


if __name__ == "__main__":
    unittest.main()
