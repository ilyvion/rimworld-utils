#!/usr/bin/env python3
"""Tests for run_on_game_runtime.sh. Run this file directly.

Most use a fake dotnet command and game. RealGameTests use the installed game and Harmony mod, and are
skipped where these are missing, as in CI.
"""

import fcntl
import json
import os
import re
import select
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "run_on_game_runtime.sh"
STEAM_COMMON = Path(
    os.environ.get("STEAM_COMMON")
    or Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
)
HARMONY_MOD = Path(os.environ.get("HARMONY_MOD_DIR") or STEAM_COMMON.parent / "workshop/content/294100/2009463077")

# Builds GameRuntime.dll into its project's folder, and a program that lists its folder, or whatever BUILT_FILES
# names instead.
FAKE_DOTNET = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >>"$CALLS"
if [[ "$2" == "${BROKEN:-none}" || "$(basename "$2")" == "${BROKEN:-none}" ]]; then
    echo "error CS1002: ; expected"
    exit 1
fi
folder="$(dirname "$2")"
while [[ $# -gt 0 && "$1" != --output ]]; do shift; done
if [[ $# -eq 0 ]]; then
    mkdir -p "$folder/bin/Release/net10.0"
    echo "harmony setup" >"$folder/bin/Release/net10.0/GameRuntime.dll"
    exit
fi
mkdir -p "$2"
cd "$2"
for file in ${BUILT_FILES-Program.runtimeconfig.json Program.deps.json Program.dll 0Harmony.dll}; do
    echo built >"$file"
done
cat >Program <<'EOF'
#!/usr/bin/env bash
folder="$(dirname "$0")"
echo "cwd=$PWD"
echo "hook=$(cat "$DOTNET_STARTUP_HOOKS")"
echo "hook folder=$(dirname "$DOTNET_STARTUP_HOOKS")"
flock --nonblock "$HOME/.cache/rimworld-utils/build-lock" echo "the build lock is free"
printf 'argument=%s\n' "$@"
for file in "$folder"/*; do echo "file=$(basename "$file")=$(head -c 20 "$file")"; done
cp "$folder/Program.runtimeconfig.json" "$CONFIG"
echo "$folder" >"$FOLDER"
exit "${PROGRAM_STATUS:-0}"
EOF
chmod +x Program
"""

CONFIG = {
    "runtimeOptions": {
        "tfm": "net10.0",
        "configProperties": {
            "WaylithClr.MonoStringHashCode": True,
            "System.Runtime.DbgEnableMiniDump": True,
            "System.Runtime.EnableCrashReport": True,
            "System.Runtime.Serialization.EnableUnsafeBinaryFormatterSerialization": True,
        },
    }
}


class FakeGameTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.game = self.base / "steamapps/common/RimWorld"
        self.harmony = self.base / "steamapps/workshop/content/294100/2009463077/1.7/Assemblies"
        for name in ("Assembly-CSharp.dll", "RimWorld.dll", "Waylith.dll", "libcoreclr.so", "libpng18.so.18"):
            self.write(self.game / name, "game")
        self.write(self.game / "RimWorld.runtimeconfig.json", json.dumps(CONFIG))
        for name in ("0Harmony.dll", "HarmonyMod.dll", "HarmonyMod.RuntimeIL.dll"):
            self.write(self.harmony / name, "harmony mod")
        self.write(self.base / "bin/dotnet", FAKE_DOTNET)
        (self.base / "bin/dotnet").chmod(0o755)
        self.write(self.base / "rimworld-utils/scripts/x", "")
        for script in (SCRIPT, SCRIPT.with_name("build_lock_lib.sh")):
            shutil.copy(script, self.base / "rimworld-utils/scripts")
        self.write(self.base / "claim.cs", "code")
        self.write(self.base / "claim.csproj", "project")

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def start(self, *args, script="rimworld-utils/scripts/run_on_game_runtime.sh", **env):
        (self.base / "calls").write_text("")
        return subprocess.Popen(
            [self.base / script, *args],
            cwd=self.base,
            env={
                **{key: value for key, value in os.environ.items() if key != "HARMONY_MOD_DIR"},
                "PATH": f"{self.base}/bin:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "CALLS": str(self.base / "calls"),
                "CONFIG": str(self.base / "config"),
                "FOLDER": str(self.base / "folder"),
                "STEAM_COMMON": str(self.base / "steamapps/common"),
                **env,
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
        )

    def run_script(self, *args, **options):
        process = self.start(*args, **options)
        stdout, stderr = process.communicate()
        self.calls = (self.base / "calls").read_text().splitlines()
        return subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)

    def test_the_program_runs_in_the_current_folder_with_its_arguments(self):
        result = self.run_script("claim.cs", "a b", "--help")
        self.assertEqual((0, ""), (result.returncode, result.stderr))
        self.assertIn(f"cwd={self.base}\n", result.stdout)
        self.assertIn("argument=a b\nargument=--help\n", result.stdout)

    def test_the_games_files_replace_those_of_the_build(self):
        output = self.run_script("claim.cs", BUILT_FILES="Program.runtimeconfig.json Waylith.dll 0Harmony.dll Own.dll")
        for line in ("Waylith.dll=game", "libpng18.so.18=game", "0Harmony.dll=harmony mod", "Own.dll=built"):
            self.assertIn(f"file={line}\n", output.stdout)

    def test_files_are_put_next_to_the_program_without_replacing_any(self):
        for name in ("Tests.dll", "Tests.deps.json", "Waylith.dll", "0Harmony.dll", "Program.dll", "de/Tests.dll"):
            self.write(self.base / "more files" / name, "added")
        output = self.run_script("--files", "more files", "claim.cs", "argument").stdout
        for line in ("Tests.dll=added", "Waylith.dll=game", "0Harmony.dll=harmony mod", "Program.dll=built", "de="):
            self.assertIn(f"file={line}\n", output)
        self.assertNotIn("deps.json", output)
        self.assertIn("argument=argument\n", output)

    def test_files_that_would_change_what_is_loaded_are_left_out(self):
        output = self.run_script("claim.cs").stdout
        self.assertNotIn("deps.json", output)
        self.assertNotIn("file=RimWorld.dll", output)

    def test_the_games_runtime_settings_are_used_without_its_crash_dumps(self):
        self.run_script("claim.cs")
        config = json.loads((self.base / "config").read_text())["runtimeOptions"]
        self.assertEqual("net10.0", config["tfm"])
        self.assertEqual(
            {
                "WaylithClr.MonoStringHashCode": True,
                "System.Runtime.Serialization.EnableUnsafeBinaryFormatterSerialization": True,
            },
            config["configProperties"],
        )

    def test_the_harmony_setup_is_built_and_runs_first(self):
        output = self.run_script("claim.cs").stdout
        utils = self.base / "rimworld-utils"
        self.assertTrue(self.calls[0].startswith(f"build {utils}/GameRuntime/GameRuntime.csproj "))
        self.assertIn("hook=harmony setup\n", output)

    def test_the_builds_wait_for_another_scripts_build(self):
        lock_file = self.base / "home/.cache/rimworld-utils/build-lock"
        self.write(lock_file, "/another/mod\n")
        with open(lock_file, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            process = self.start("claim.cs")
            self.addCleanup(process.communicate)
            self.addCleanup(process.kill)
            # Also ready when the script exits, and then without a line.
            ready, _, _ = select.select([process.stderr], [], [], 60)
            self.assertTrue(ready, "the script neither waited nor exited")
            self.assertEqual("Waiting for another build to finish: /another/mod\n", process.stderr.readline())
            time.sleep(0.5)  # Time for a build that doesn't wait after all.
            self.assertEqual("", (self.base / "calls").read_text())
        stdout, stderr = process.communicate()
        self.assertEqual((0, ""), (process.returncode, stderr))
        self.assertIn("hook=harmony setup\n", stdout)
        self.assertEqual(2, len((self.base / "calls").read_text().splitlines()))

    def test_another_build_can_run_next_to_the_program(self):
        output = self.run_script("claim.cs").stdout
        self.assertIn("the build lock is free\n", output)
        # The other build may replace the one in the project's folder.
        self.assertNotIn(f"hook folder={self.base}/rimworld-utils/", output)

    def test_a_project_is_built_with_the_folders_to_reference(self):
        self.assertEqual(0, self.run_script("claim.csproj").returncode)
        self.assertTrue(self.calls[1].startswith(f"build {self.base}/claim.csproj "))
        self.assertIn(f"-property:GameDir={self.game} -property:HarmonyDir={self.harmony}", self.calls[1])

    def test_the_exit_code_is_the_programs_and_the_temporary_folder_is_deleted(self):
        self.assertEqual(3, self.run_script("claim.cs", PROGRAM_STATUS="3").returncode)
        self.assertFalse(Path((self.base / "folder").read_text().strip()).exists())

    def test_a_build_error_is_printed(self):
        result = self.run_script("claim.csproj", BROKEN="claim.csproj")
        self.assertEqual(125, result.returncode)
        self.assertIn("error CS1002: ; expected\nclaim.csproj doesn't build.\n", result.stderr)
        self.assertEqual("", result.stdout)

    def test_a_project_without_a_program_is_rejected(self):
        result = self.run_script("claim.csproj", BUILT_FILES="Library.dll")
        self.assertEqual(125, result.returncode)
        self.assertIn("claim.csproj doesn't build one program.", result.stderr)

    def test_it_needs_the_game(self):
        (self.game / "libcoreclr.so").unlink()
        result = self.run_script("claim.cs")
        self.assertEqual(125, result.returncode)
        self.assertIn(f"RimWorld 1.7 for Linux isn't installed in {self.game}", result.stderr)
        self.assertEqual([], self.calls)

    def test_it_needs_the_harmony_mod(self):
        result = self.run_script("claim.cs", HARMONY_MOD_DIR=str(self.base / "none"))
        self.assertEqual(125, result.returncode)
        self.assertIn(f"The Harmony mod for 1.7 isn't installed in {self.base}/none/1.7/Assemblies", result.stderr)
        self.assertEqual([], self.calls)

    def test_check_only_tells_whether_a_program_could_run(self):
        result = self.run_script("--check")
        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))
        result = self.run_script("--check", HARMONY_MOD_DIR=str(self.base / "none"))
        self.assertEqual(125, result.returncode)
        self.assertIn("The Harmony mod for 1.7 isn't installed", result.stderr)
        self.assertEqual([], self.calls)

    def test_check_needs_jq(self):
        for name in ("bash", "dirname", "readlink"):
            (self.base / "bin" / name).symlink_to(shutil.which(name))
        result = self.run_script("--check", PATH=str(self.base / "bin"))
        self.assertEqual((125, "jq isn't installed.\n"), (result.returncode, result.stderr))

    def test_wrong_arguments_are_rejected(self):
        for args in ([], ["claim.txt"], ["--unknown"], ["missing.cs"], ["--files"], ["--files", "missing", "claim.cs"]):
            with self.subTest(args):
                self.assertEqual(125, self.run_script(*args).returncode)
                self.assertEqual([], self.calls)

    def test_a_mods_scripts_symlink_works(self):
        (self.base / "mod").mkdir()
        (self.base / "mod/scripts").symlink_to(self.base / "rimworld-utils/scripts")
        self.assertEqual(0, self.run_script("claim.cs", script="mod/scripts/run_on_game_runtime.sh").returncode)
        self.assertIn(f"build {self.base}/rimworld-utils/GameRuntime/", self.calls[0])

    def test_help_prints_the_whole_description(self):
        result = self.run_script("--help")
        self.assertEqual(0, result.returncode)
        self.assertTrue(result.stdout.startswith("Runs a small program"))
        self.assertIn("Exit codes:", result.stdout)
        self.assertNotIn("set -euo", result.stdout)


PROGRAM = """
using HarmonyLib;

Console.WriteLine($"hash {"abc".GetHashCode()}");
Console.WriteLine(Verse.GenText.StableStringHash("abc"));
new Harmony("test").Patch(
    typeof(Generic).GetMethod("Name")!.MakeGenericMethod(typeof(string)),
    postfix: new HarmonyMethod(typeof(Generic), nameof(Generic.Postfix))
);
Console.WriteLine($"{Generic.Name<string>()} {Generic.Name<Program>()}");
return 7;

static class Generic
{
    public static string Name<T>() => typeof(T).Name;

    public static void Postfix(ref string __result) => __result += "!";
}
"""


@unittest.skipUnless(
    (STEAM_COMMON / "RimWorld/libcoreclr.so").is_file()
    and (HARMONY_MOD / "1.7/Assemblies/HarmonyMod.RuntimeIL.dll").is_file(),
    "needs RimWorld 1.7 for Linux and the Harmony mod",
)
class RealGameTests(unittest.TestCase):
    def test_a_program_gets_the_games_runtime_and_harmony(self):
        """On standard .NET, the hash is random, and the patch also changes Name<Program>()."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "claim.cs"
            path.write_text(PROGRAM, encoding="utf-8")
            result = subprocess.run(
                [SCRIPT, path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", check=False
            )
        # Another session's build can be going on.
        stderr = re.sub(r"(?m)^Waiting for another build to finish: .*\n", "", result.stderr)
        self.assertEqual((7, ""), (result.returncode, stderr))
        self.assertEqual("hash 1099313834\n781547\nString! Program\n", result.stdout)


if __name__ == "__main__":
    unittest.main()
