#!/usr/bin/env python3
"""Tests which game the launch scripts and launch.json start, and how.

Runs them on a throwaway mod with a fake Steam install, Games folder, flatpak and dotnet.

Usage: scripts/launch-tests/test_launch_commands.py
"""

import os
import subprocess
import sys
import tempfile
import unittest
from functools import partial
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS / "vscode-tests"))
from test_vscode_configs import LAUNCH  # noqa: E402

FAKES = {
    # Records its arguments and the mod list, and ends like a game that quits right away.
    "flatpak": '#!/usr/bin/env bash\nprintf "%s\\n" "$@" >"$FLATPAK_ARGS"\n'
    '[[ -z "${MODS_CONFIG:-}" ]] || cp "$MODS_CONFIG" "$FLATPAK_ARGS.mods"\necho -e "\\e[31mgame output\\e[0m"\nexit 7\n',
    "flatpak-spawn": '#!/usr/bin/env bash\nshift\nexec "$@"\n',
    "dotnet": "#!/usr/bin/env bash\n",
    "pgrep": '#!/usr/bin/env bash\n[[ "$*" != *savedatafolder* || -z "${GAME_RUNS:-}" ]] || exit 0\n'
    '[[ "$*" != *gabs-launch* || -z "${LAUNCHER_PID:-}" ]] || { echo "$LAUNCHER_PID"; exit 0; }\n'
    '[[ "$*" == *"-x steam" ]] || exit 1\n[[ -z "${NO_STEAM:-}" ]] && echo 4321\n',
}
HOT_RELOAD_ENV = {
    "DOTNET_STARTUP_HOOKS": __file__,
    "DOTNET_WATCH_HOTRELOAD_NAMEDPIPE_NAME": "pipe",
}


class LaunchCommands(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.common = (
            self.base
            / "home/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
        )
        self.games = self.base / "Games"
        self.mod = self.base / "Mod"
        self.args_file = self.base / "flatpak-args"
        for name, text in FAKES.items():
            self.write(self.base / "bin" / name, text)
        self.write(self.mod / "About/About.xml", "<packageId>test.mod</packageId>\n")
        (self.mod / "scripts").symlink_to(SCRIPTS)
        self.configure()
        for version in ("1.6", "1.7", "1.8"):
            (self.mod / version / "Assemblies").mkdir(parents=True)
        self.install(self.games / "1.6/RimWorld", "1.6.4871 rev598", "RimWorldLinux")
        self.install(self.common / "RimWorld", "1.7.5041 rev1065", "RimWorld")

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def configure(self, *lines):
        config = ["MOD_NAME=Mod", f"GAMES_DIR='{self.games}'", *lines]
        self.write(self.mod / ".vscode/build_config.sh", "\n".join(config) + "\n")

    def install(self, folder, version, executable):
        self.write(folder / "Version.txt", f"\ufeff{version}\r\n")
        self.write(folder / executable, "")

    def run_command(self, *command, cwd=None, **env):
        """Runs a command, by default in the mod's folder. Returns its result and what it passed to flatpak."""
        self.args_file.unlink(missing_ok=True)
        unset = ("OBJ_DIR", "GABP_SERVER_PORT", "TEST_RAND_SEED", "STEAM_COMMON", "GAMES_DIR")
        result = subprocess.run(
            command,
            cwd=cwd or self.mod,
            env={
                **{key: value for key, value in os.environ.items() if key not in unset},
                "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
                "HOME": str(self.base / "home"),
                "FLATPAK_ARGS": str(self.args_file),
                **env,
            },
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
        )
        args = self.args_file.read_text().splitlines() if self.args_file.exists() else []
        return result, args

    def gabs(self, version, **env):
        return self.run_command(
            "scripts/gabs-launch.sh", "--rimworld-version", version, "-extra", **env
        )

    def debug(self, version, **env):
        return self.run_command("scripts/debug-launch.sh", version, "-extra", **env)

    def hot_reload(self, version, **env):
        return self.run_command(
            "scripts/hot-reload.sh", "--launch", version, "-extra", **HOT_RELOAD_ENV, **env
        )

    def vscode(self, name, version="", **env):
        [config] = [c for c in LAUNCH["configurations"] if c["name"] == name]
        command = [
            arg.replace("${workspaceFolder}", str(self.mod)).replace(
                "${input:rimWorldVersion}", version
            )
            for arg in (config["program"], *config["args"])
        ]
        return self.run_command(*command, **env)

    def vscode_17(self, version="1.7", **env):
        return self.vscode("Rimworld Mod Project 1.7", version, **env)

    def assert_starts(self, args, executable, runtime):
        command = args[args.index("--") + 1 :]
        if command[0].endswith("scout-on-soldier-entry-point-v2"):
            self.assertEqual(command[1], "--")
            command = command[2:]
        self.assertEqual(command[0], str(executable))
        self.assertIn(f"--command={self.common}/{runtime}/_v2-entry-point", args)
        self.assertIn(f"--filesystem={executable.parent}", args)

    def test_the_steam_install_is_started_for_the_version_it_holds(self):
        for launch in (self.gabs, self.debug, self.hot_reload, self.vscode_17):
            with self.subTest(launch=launch.__name__):
                _, args = launch("1.7")
                self.assert_starts(
                    args, self.common / "RimWorld/RimWorld", "SteamLinuxRuntime_4"
                )

    def test_a_version_steam_has_moved_past_is_started_from_games(self):
        self.install(self.common / "RimWorld", "1.8.1 rev1", "RimWorld")
        self.install(self.games / "1.7/RimWorld", "1.7.5041 rev1065", "RimWorld")
        for launch in (self.gabs, self.debug, self.hot_reload, self.vscode_17):
            with self.subTest(launch=launch.__name__):
                _, args = launch("1.7")
                self.assert_starts(
                    args, self.games / "1.7/RimWorld/RimWorld", "SteamLinuxRuntime_4"
                )
        for launch in (self.gabs, self.debug, self.hot_reload):
            with self.subTest(launch=launch.__name__, version="1.8"):
                _, args = launch("1.8")
                self.assert_starts(
                    args, self.common / "RimWorld/RimWorld", "SteamLinuxRuntime_4"
                )

    def test_a_version_that_is_not_installed_starts_nothing(self):
        self.install(self.common / "RimWorld", "1.8.1 rev1", "RimWorld")
        for launch in (self.gabs, self.debug, self.hot_reload, self.vscode_17):
            with self.subTest(launch=launch.__name__):
                result, args = launch("1.7")
                self.assertEqual(args, [])
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("RimWorld 1.7 is not installed", result.stderr)
                self.assertIn("1.8.1 rev1", result.stderr)

    def test_run_tests_can_report_a_version_that_is_not_installed(self):
        self.install(self.common / "RimWorld", "1.8.1 rev1", "RimWorld")
        self.gabs("1.7")
        save_dir = self.mod / ".savedatafolder/1.7"
        self.assertEqual((save_dir / "launch-failed").read_text(), "1\n")
        self.assertFalse((save_dir / "launch-pending").exists())
        self.assertIn("not installed", (save_dir / "launch-build.log").read_text())

    def test_mono_versions_are_started_from_games_and_write_their_own_log(self):
        save_dir = self.mod / ".savedatafolder/1.6"
        for name, launch in {
            "gabs": self.gabs,
            "Pre-1.7": partial(self.vscode, "Rimworld Mod Project Pre-1.7"),
            "Rimworld": partial(self.vscode, "Rimworld"),
        }.items():
            with self.subTest(launch=name):
                _, args = launch("1.6")
                self.assert_starts(
                    args,
                    self.games / "1.6/RimWorld/RimWorldLinux",
                    "SteamLinuxRuntime_soldier",
                )
                self.assertIn(
                    f"{self.common}/SteamLinuxRuntime/scout-on-soldier-entry-point-v2", args
                )
                log_file = args[args.index("-logfile") + 1]
                self.assertEqual(log_file, f"{save_dir}/Player.log")
                self.assertNotIn("-NoFileLog", args)

    def test_mono_versions_cannot_be_debugged_or_hot_reloaded(self):
        for launch in (self.debug, self.hot_reload):
            with self.subTest(launch=launch.__name__):
                result, args = launch("1.6")
                self.assertEqual(args, [])
                self.assertEqual(result.returncode, 1)
                self.assertIn("Mono", result.stderr)

    def test_every_launch_gets_the_mods_folders_and_the_game_output_in_player_log(self):
        save_dir = self.mod / ".savedatafolder/1.7"
        for launch in (self.gabs, self.debug, self.hot_reload, self.vscode_17):
            with self.subTest(launch=launch.__name__):
                (save_dir / "Player.log").unlink(missing_ok=True)
                _, args = launch("1.7")
                for expected in (
                    "--parent-pid=4321",
                    "--parent-share-pids",
                    f"--filesystem={self.mod}",
                    f"--env=HARMONY_LOG_FILE={save_dir}/Harmony.log",
                    f"--env=PRESSURE_VESSEL_FILESYSTEMS_RW={self.mod}:{self.common}/RimWorld",
                    "--env=SteamAppId=294100",
                    "--env=SteamGameId=294100",
                    "-NoFileLog",
                    f"-savedatafolder={save_dir}",
                ):
                    self.assertIn(expected, args)
                self.assertNotIn("-logfile", args)
                self.assertEqual((save_dir / "Player.log").read_text(), "game output\n")

    def test_what_a_launcher_adds_reaches_the_game(self):
        save_dir = self.mod / ".savedatafolder/1.7"
        for launch in (self.gabs, self.debug, self.hot_reload):
            with self.subTest(launch=launch.__name__):
                self.assertEqual(launch("1.7")[1][-1], "-extra")
        _, args = self.debug("1.7")
        hook = save_dir / "WaitForDebugger/WaitForDebugger.dll"
        self.assertIn(f"--env=DOTNET_STARTUP_HOOKS={hook}", args)
        _, args = self.hot_reload("1.7")
        hook = save_dir / "HotReload" / Path(__file__).name
        self.assertIn(f"--env=DOTNET_STARTUP_HOOKS={hook}", args)
        _, args = self.gabs("1.7", GABP_SERVER_PORT="1234", GABP_TOKEN="token")
        self.assertIn("--env=GABP_SERVER_PORT=1234", args)

    def test_only_games_that_agents_drive_use_x11(self):
        x11 = "--env=WAYLITH_BACKEND=x11"
        for extra in ({}, {"GABP_SERVER_PORT": "1234", "GABP_TOKEN": "token"}):
            with self.subTest(extra=extra):
                self.assertIn(x11, self.gabs("1.7", **extra)[1])
        self.assertNotIn(x11, self.gabs("1.6")[1])
        for launch in (self.debug, self.hot_reload, self.vscode_17):
            with self.subTest(launch=launch.__name__):
                self.assertNotIn(x11, launch("1.7")[1])

    def test_a_window_is_hidden_only_when_asked(self):
        # Records its arguments, and runs the command after them.
        self.write(
            self.base / "bin/gamescope",
            '#!/usr/bin/env bash\necho "$*" >"$GAMESCOPE_ARGS"\nwhile [[ "$1" != -- ]]; do shift; done\nshift\n"$@"\n',
        )
        display = self.base / "gamescope-args"
        for version, hidden in (("1.7", False), ("1.7", True), ("1.6", False), ("1.6", True)):
            with self.subTest(version=version, hidden=hidden):
                display.unlink(missing_ok=True)
                _, args = self.run_command(
                    "scripts/gabs-launch.sh",
                    *("--rimworld-version", version),
                    *(["--hidden-window"] if hidden else []),
                    GAMESCOPE_ARGS=str(display),
                    GABP_SERVER_PORT="1234",
                    GABP_TOKEN="token",
                )
                self.assertTrue(args)
                self.assertEqual("-NoWindow" in args, hidden and version == "1.7")
                self.assertEqual(display.exists(), hidden and version == "1.6")
                self.assertNotIn("--hidden-window", args)

    def test_every_launch_with_a_hidden_window_and_no_other_has_no_sound(self):
        self.write(self.base / "bin/gamescope", '#!/usr/bin/env bash\nwhile [[ "$1" != -- ]]; do shift; done\nshift\n"$@"\n')
        smoke = {"SMOKE_SAVE_DIR": str(self.mod / ".savedatafolder/smoke/1.6")}
        for version, arguments, env, silent in (
            *((version, ("--hidden-window",), {}, True) for version in ("1.7", "1.6")),
            *((version, ("--test",), {}, True) for version in ("1.7", "1.6")),
            *((version, ("--test-plan", "Some"), {}, True) for version in ("1.7", "1.6")),
            *((version, ("--smoke-test",), {}, True) for version in ("1.7", "1.6")),
            ("1.6", (), smoke, True),
            *((version, (), {}, False) for version in ("1.7", "1.6")),
        ):
            self.write(self.mod / f".savedatafolder/{version}/Config/ModsConfig.xml", "<li>test.mod</li>")
            with self.subTest(version=version, arguments=arguments, env=env):
                _, args = self.run_command(
                    "scripts/gabs-launch.sh", "--rimworld-version", version, *arguments, **env
                )
                # What comes after it is for the game, not for Flatpak.
                options = args[: args.index("com.valvesoftware.Steam")]
                self.assertEqual("--nosocket=pulseaudio" in options, silent)
                self.assertEqual("--env=ALSA_CONFIG_PATH=/dev/null" in options, silent)

    def test_a_test_run_has_no_sound_unless_its_game_is_kept_for_the_user(self):
        self.write(self.mod / ".savedatafolder/1.7/Config/ModsConfig.xml", "<li>test.mod</li>")
        for framework, arguments, silent in (
            ("DevTools", (), True),
            ("RimTestRedux", (), True),
            ("RimTestRedux", ("--keep-running",), False),
        ):
            with self.subTest(framework=framework, arguments=arguments):
                self.write(self.mod / "Source/Mod.Tests/Mod.Tests.csproj", f"{framework}.csproj")
                result, args = self.run_command("scripts/run_tests.sh", *arguments, "1.7")
                self.assertTrue(args, result.stdout + result.stderr)
                options = args[: args.index("com.valvesoftware.Steam")]
                self.assertEqual("--nosocket=pulseaudio" in options, silent)
                self.assertNotIn("--no-sound", args)

    def test_only_the_rimworld_config_uses_the_games_own_saves(self):
        _, args = self.vscode("Rimworld", "1.6")
        self.assertFalse([arg for arg in args if arg.startswith("-savedatafolder")])
        _, args = self.vscode("Rimworld Mod Project Pre-1.7", "1.6")
        self.assertIn(f"-savedatafolder={self.mod}/.savedatafolder/1.6", args)
        self.assertIn("-popupwindow", args)

    def leave_the_config_of_a_killed_launch(self, version):
        """Returns the folder with the config."""
        config = self.mod / f".savedatafolder/{version}/Config"
        self.write(config / "ModsConfig.xml", "the plan's mods")
        self.write(config / "ModsConfig.xml.bak-1", "own mods")
        self.write(config / "Prefs.xml", "<runInBackground>True</runInBackground>")
        self.write(config.parent / "restore-config", "ModsConfig.xml=ModsConfig.xml.bak-1\nrunInBackground\n")
        return config

    def restore_config(self, *args, **env):
        result, started = self.run_command("scripts/restore_config.sh", *args, **env)
        self.assertEqual(started, [])
        return result

    def test_a_mod_list_edited_after_restoring_the_config_reaches_the_next_game(self):
        for args, version in ((("1.6",), "1.6"), (("1.7",), "1.7"), ((), "1.7")):
            with self.subTest(args=args):
                config = self.leave_the_config_of_a_killed_launch(version)
                result = self.restore_config(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"{config}/ModsConfig.xml.replaced", result.stderr)
                self.assertEqual((config / "ModsConfig.xml").read_text(), "own mods")
                self.assertEqual((config / "ModsConfig.xml.replaced").read_text(), "the plan's mods")
                self.assertIn("False", (config / "Prefs.xml").read_text())
                self.write(config / "ModsConfig.xml", "edited mods")
                self.gabs(version, MODS_CONFIG=str(config / "ModsConfig.xml"))
                self.assertEqual(Path(f"{self.args_file}.mods").read_text(), "edited mods")

    def test_restoring_the_config_leaves_the_instances_own_alone(self):
        config = self.mod / ".savedatafolder/1.7/Config"
        self.write(config / "ModsConfig.xml", "edited mods")
        self.write(config / "ModsConfig.xml.bak-1", "own mods")
        self.assertEqual(self.restore_config("1.7").returncode, 0)
        self.assertEqual((config / "ModsConfig.xml").read_text(), "edited mods")
        self.assertFalse((config / "ModsConfig.xml.replaced").exists())

    def test_the_config_is_not_restored_while_a_launch_is_going(self):
        launcher = subprocess.Popen(["sleep", "60"], cwd=self.mod)
        self.addCleanup(launcher.wait)
        self.addCleanup(launcher.kill)
        config = self.leave_the_config_of_a_killed_launch("1.7")
        for env in ({"GAME_RUNS": "1"}, {"LAUNCHER_PID": str(launcher.pid)}):
            with self.subTest(env=env):
                result = self.restore_config("1.7", **env)
                self.assertEqual(result.returncode, 1)
                self.assertIn("still running", result.stderr)
                self.assertEqual((config / "ModsConfig.xml").read_text(), "the plan's mods")
                self.assertTrue((config.parent / "restore-config").exists())

    def test_the_config_to_restore_has_to_exist(self):
        self.leave_the_config_of_a_killed_launch("1.7")
        for args in (("1.5",), ("--all",), ("1.7", "1.6")):
            with self.subTest(args=args):
                self.assertEqual(self.restore_config(*args).returncode, 4)
                self.assertTrue((self.mod / ".savedatafolder/1.7/restore-config").exists())
        self.assertFalse((self.mod / ".savedatafolder/1.5").exists())

    def launch_after_a_killed_one(self, launch, version, **env):
        """Launches with the config that a killed launch left. Returns the result and the mod list the game had."""
        config = self.leave_the_config_of_a_killed_launch(version)
        result, args = launch(version, MODS_CONFIG=str(config / "ModsConfig.xml"), **env)
        self.assertTrue(args, result.stderr)
        return result, Path(f"{self.args_file}.mods").read_text()

    def test_the_users_own_launches_restore_the_config_that_a_killed_launch_left(self):
        pre_17 = partial(self.vscode, "Rimworld Mod Project Pre-1.7")
        for name, launch, version in (
            ("debug", self.debug, "1.7"),
            ("hot reload", self.hot_reload, "1.7"),
            ("VS Code", self.vscode_17, "1.7"),
            ("VS Code", pre_17, "1.6"),
        ):
            with self.subTest(launch=name, version=version):
                result, mods = self.launch_after_a_killed_one(launch, version)
                self.assertEqual(mods, "own mods")
                save_dir = self.mod / f".savedatafolder/{version}"
                self.assertIn(f"{save_dir}/Config/ModsConfig.xml.replaced", result.stderr)
                replaced = save_dir / "Config/ModsConfig.xml.replaced"
                self.assertEqual(replaced.read_text(), "the plan's mods")
                prefs = save_dir / "Config/Prefs.xml"
                self.assertEqual(prefs.read_text(), "<runInBackground>False</runInBackground>")
                self.assertFalse((save_dir / "restore-config").exists())

    def test_the_config_of_a_launch_that_is_still_going_is_left_alone(self):
        launcher = subprocess.Popen(["sleep", "60"], cwd=self.mod)
        self.addCleanup(launcher.wait)
        self.addCleanup(launcher.kill)
        for env in ({"GAME_RUNS": "1"}, {"LAUNCHER_PID": str(launcher.pid)}):
            for launch in (self.debug, self.hot_reload, self.vscode_17):
                with self.subTest(launch=launch.__name__, env=env):
                    _, mods = self.launch_after_a_killed_one(launch, "1.7", **env)
                    self.assertEqual(mods, "the plan's mods")
                    self.assertTrue((self.mod / ".savedatafolder/1.7/restore-config").exists())

    def test_a_game_with_its_own_saves_leaves_the_mods_config_alone(self):
        self.launch_after_a_killed_one(partial(self.vscode, "Rimworld"), "1.6")
        self.assertTrue((self.mod / ".savedatafolder/1.6/restore-config").exists())

    def test_a_configured_executable_is_used_as_it_is(self):
        executable = self.base / "Elsewhere/RimWorld"
        self.write(executable, "")
        self.configure(f"RIMWORLD_EXECUTABLE='{executable}'")
        for launch in (self.gabs, self.debug, self.hot_reload, self.vscode_17):
            with self.subTest(launch=launch.__name__):
                _, args = launch("1.7")
                self.assert_starts(args, executable, "SteamLinuxRuntime_4")

    def test_vs_code_gets_the_games_exit_code_and_output(self):
        result, _ = self.vscode_17()
        self.assertEqual(result.returncode, 7)
        self.assertIn("game output", result.stdout)

    def other_mod(self):
        """Creates a second mod and returns its folder."""
        other = self.base / "Other"
        self.write(other / "About/About.xml", "<packageId>test.other</packageId>\n")
        self.write(other / ".vscode/build_config.sh", "MOD_NAME=Other\n")
        (other / "scripts").symlink_to(SCRIPTS)
        return other

    def test_the_mod_is_the_one_whose_link_is_used_and_not_the_current_folder(self):
        other = self.other_mod()
        before = sorted(other.rglob("*"))
        commands = {
            "gabs-launch.sh": ("--rimworld-version", "1.7"),
            "debug-launch.sh": ("1.7",),
            "hot-reload.sh": ("--launch", "1.7"),
            "launch-game.sh": ("1.7",),
        }
        for cwd in (other, self.base):
            for script, arguments in commands.items():
                with self.subTest(script=script, cwd=cwd.name):
                    # Relative, since a script that changes folder could lose track of itself.
                    path = os.path.relpath(self.mod, cwd) + f"/scripts/{script}"
                    _, args = self.run_command(path, *arguments, cwd=cwd, **HOT_RELOAD_ENV)
                    self.assertIn(f"-savedatafolder={self.mod}/.savedatafolder/1.7", args)
        self.assertEqual(sorted(other.rglob("*")), before)
        self.assertTrue((self.common / "RimWorld/Mods/Mod/1.7").is_dir())
        self.assertFalse((self.common / "RimWorld/Mods/Other").exists())

    def test_dotnet_watch_runs_the_script_through_the_mods_link(self):
        self.write(self.base / "bin/dotnet", '#!/usr/bin/env bash\nprintf "%s\\n" "$@"\n')
        runtime = self.base / "runtime"
        (runtime / ".flatpak/com.valvesoftware.Steam/tmp").mkdir(parents=True)
        result, _ = self.run_command(
            "../Mod/scripts/hot-reload.sh", cwd=self.other_mod(), XDG_RUNTIME_DIR=str(runtime)
        )
        lines = result.stdout.splitlines()
        self.assertIn(f"RunCommand={self.mod}/scripts/hot-reload.sh", lines, result.stderr)
        self.assertIn(f"RunWorkingDirectory={self.mod}", lines)

    def test_a_script_called_by_its_own_path_starts_nothing(self):
        for script in ("gabs-launch.sh", "debug-launch.sh", "hot-reload.sh", "launch-game.sh", "restore_config.sh"):
            with self.subTest(script=script):
                result, args = self.run_command(str(SCRIPTS / script), "1.7", **HOT_RELOAD_ENV)
                self.assertEqual(args, [])
                self.assertEqual(result.returncode, 4)
                self.assertIn(f"<mod>/scripts/{script}", result.stderr)

    def test_launch_game_needs_a_version(self):
        for args in ((), ("--shared-saves",), ("",)):
            with self.subTest(args=args):
                result, started = self.run_command("scripts/launch-game.sh", *args)
                self.assertEqual(started, [])
                self.assertEqual(result.returncode, 4)
                self.assertIn("Usage: launch-game.sh", result.stderr)

    def launch_tests(self, *args):
        return self.run_command("scripts/gabs-launch.sh", "--rimworld-version", "1.7", *args)

    def test_a_test_launch_needs_the_mod_in_the_mod_list(self):
        save_dir = self.mod / ".savedatafolder/1.7"
        mods_config = save_dir / "Config/ModsConfig.xml"
        for mods in (None, "<li>test.mod.other</li>"):
            for args in (("--test",), ("--test-plan", "Some"), ("--smoke-test",)):
                with self.subTest(mods=mods, args=args):
                    if mods:
                        self.write(mods_config, mods)
                    result, started = self.launch_tests(*args)
                    self.assertEqual(started, [])
                    self.assertEqual(result.returncode, 1)
                    for output in (result.stderr, (save_dir / "launch-build.log").read_text()):
                        self.assertIn(str(mods_config), output)
                        self.assertIn("test.mod", output)
                    self.assertTrue((save_dir / "launch-failed").exists())
        self.assertTrue(self.launch_tests()[1], "a launch without tests needs no mod list")
        self.write(mods_config, "<li>test.mod</li>")
        self.assertTrue(self.launch_tests("--test")[1])

    def test_a_test_launch_for_another_mod_needs_that_one_in_the_mod_list(self):
        self.write(self.mod / ".savedatafolder/1.7/Config/ModsConfig.xml", "<li>test.other</li>")
        self.assertTrue(self.launch_tests("--pid", "test.other", "--test")[1])
        self.assertEqual(self.launch_tests("--pid", "test.mod", "--test")[1], [])

    def test_without_steam_nothing_starts(self):
        for launch in (self.gabs, self.debug, self.hot_reload, self.vscode_17):
            with self.subTest(launch=launch.__name__):
                result, args = launch("1.7", NO_STEAM="1")
                self.assertEqual(args, [])
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Steam is not running", result.stderr)


if __name__ == "__main__":
    unittest.main()
