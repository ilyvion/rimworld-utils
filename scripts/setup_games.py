#!/usr/bin/env python3
"""Installs the older RimWorld versions that the launch scripts and launch.json start from Games/.

Usage: scripts/setup_games.py [--login NAME] [--games-dir DIR] [version...]

Each version (default: 1.3 1.4 1.5 1.6) is downloaded from its Steam branch into
Games/<version>/RimWorld, with the DLCs released for it, and shares the Mods folder of the Steam
install of RimWorld. A version that is already there is left alone; to update one, move its folder
away first. The newest RimWorld version comes from the Steam install, not from Games/.
The links in Game Assemblies/ point to the assemblies of these versions.

SteamCMD does the downloading. It is installed into Games/steamcmd on the first run, with a home
folder of its own (Games/steamcmd/home), separate from the Steam client. The Steam account has to
own RimWorld and its DLCs. SteamCMD asks for the password and Steam Guard code in the terminal, and
saves the login in that home folder, so keep the folder private. Later runs use the saved login
unless --login names another account.

STEAM_COMMON in the environment is the Steam install's steamapps/common folder (default: the
Flatpak Steam location).

Exit codes: 0 every version is installed, 1 something failed, 2 usage error.
"""

import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

APP = "294100"
VERSIONS = ["1.3", "1.4", "1.5", "1.6"]
STEAMCMD_URL = "https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz"
LOADER = Path("/lib/ld-linux.so.2")
# The folders under steamapps/common that a launch needs, with the app that installs each.
REQUIRED_APPS = {
    "RimWorld": APP,
    "SteamLinuxRuntime": "1070560",
    "SteamLinuxRuntime_soldier": "1391110",
}


class SetupError(Exception):
    pass


def parse_vdf(text):
    """Parses the first "key" { ... } block of Valve's text format into nested dicts."""
    tokens = re.finditer(r'"((?:\\.|[^"\\])*)"|([{}])', text)
    root = {}
    stack = [root]
    key = None
    for token in tokens:
        if token[2] == "{":
            if key is None:
                raise SetupError("Unexpected { in SteamCMD's output")
            stack.append(stack[-1].setdefault(key, {}))
            key = None
        elif token[2] == "}":
            stack.pop()
            if len(stack) <= 1:
                return root
        elif key is None:
            key = token[1]
        else:
            stack[-1][key] = token[1]
            key = None
    raise SetupError("SteamCMD's output ended early")


def branch_for(version, branches):
    """The Steam branch with the last build of a version, e.g. version-1.5 or version-1.4.3901."""
    for name in (f"version-{version}", f"version-{version}-latest"):
        if name in branches:
            return name
    builds = [
        int(match[1])
        for name in branches
        if (match := re.fullmatch(rf"version-{re.escape(version)}\.(\d+)", name))
    ]
    if not builds:
        raise SetupError(f"Steam has no branch for RimWorld {version}")
    return f"version-{version}.{max(builds)}"


def depots_for(branch, depots):
    """The (depot, manifest) pairs of a branch's x86 Linux files: the game and its DLCs.

    A DLC without a manifest for the branch was released later. SteamCMD's app_update would install
    its current version instead.
    """
    found = []
    for depot, info in depots.items():
        if not depot.isdigit() or not isinstance(info, dict):
            continue
        config = info.get("config", {})
        if config.get("oslist") != "linux" or "oscpu" in config:
            continue
        if manifest := info.get("manifests", {}).get(branch):
            found.append((depot, manifest["gid"]))
    return found


class SteamCmd:
    def __init__(self, folder):
        self.folder = folder
        self.script = folder / "steamcmd.sh"
        self.home = folder / "home"
        self.content = folder / "linux32/steamapps/content" / f"app_{APP}"

    def install(self):
        if self.script.exists():
            return
        if not LOADER.exists():
            raise SetupError(
                f"SteamCMD is a 32-bit program and needs {LOADER}: install glibc.i686 (Fedora) or "
                "libc6:i386 (Debian, Ubuntu)"
            )
        print(f"Installing SteamCMD into {self.folder}")
        with urllib.request.urlopen(STEAMCMD_URL, timeout=60) as response:
            archive = io.BytesIO(response.read())
        self.folder.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=archive) as tar:
            tar.extractall(self.folder, filter="data")

    def run(self, *args, interactive=False):
        """Runs SteamCMD; returns its output, or None when interactive."""
        self.home.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            [self.script, *args, "+quit"],
            env={**os.environ, "HOME": str(self.home.resolve())},
            stdin=None if interactive else subprocess.DEVNULL,
            stdout=None if interactive else subprocess.PIPE,
            stderr=None if interactive else subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        if result.returncode != 0:
            if not interactive:
                print(result.stdout[-2000:], file=sys.stderr)
            raise SetupError(f"SteamCMD failed with exit code {result.returncode}")
        return result.stdout

    def saved_account(self):
        config = self.home / "Steam/config/config.vdf"
        if not config.exists():
            return None
        match = re.search(
            r'"Accounts"\s*\{\s*"([^"]+)"', config.read_text(encoding="utf-8")
        )
        return match[1] if match else None

    def app_info(self):
        output = self.run(
            "+login", "anonymous", "+app_info_update", "1", "+app_info_print", APP
        )
        start = re.search(rf'^"{APP}"\s*\{{', output, re.MULTILINE)
        if not start:
            raise SetupError("SteamCMD printed no information about RimWorld")
        return parse_vdf(output[start.start() :])[APP]

    def download(self, account, depots):
        """Downloads depots and returns their folders."""
        # Files left by another version's download would end up in this one.
        shutil.rmtree(self.content, ignore_errors=True)
        args = ["+login", account]
        for depot, manifest in depots:
            args += ["+download_depot", APP, depot, manifest]
        output = self.run(*args)
        missing = [
            depot
            for depot, _ in depots
            if not re.search(rf'Depot download complete.*depot_{depot}"', output)
        ]
        if missing:
            print(output[-2000:], file=sys.stderr)
            raise SetupError(f"SteamCMD didn't download depot {', '.join(missing)}")
        return [self.content / f"depot_{depot}" for depot, _ in depots]


def install_version(version, games, steamcmd, account, app, mods):
    branch = branch_for(version, app["depots"]["branches"])
    depots = depots_for(branch, app["depots"])
    if not depots:
        raise SetupError(f"Steam lists no Linux files for {branch}")
    print(f"{version}: downloading {branch}", flush=True)
    folders = steamcmd.download(account, depots)

    staging = games / f".{version}.partial"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        for folder in folders:
            shutil.copytree(folder, staging, dirs_exist_ok=True, symlinks=True)
        build = (staging / "Version.txt").read_text(encoding="utf-8-sig").strip()
        if not build.startswith(f"{version}."):
            raise SetupError(f"{branch} holds RimWorld {build}, not {version}")
        executable = staging / "RimWorldLinux"
        if not executable.exists():
            raise SetupError(f"{branch} has no RimWorldLinux")
        executable.chmod(0o755)
        shutil.rmtree(staging / "Mods", ignore_errors=True)
        (staging / "Mods").symlink_to(mods)
        (games / version).mkdir(exist_ok=True)
        staging.rename(games / version / "RimWorld")
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(steamcmd.content, ignore_errors=True)
    data = games / version / "RimWorld/Data"
    names = sorted(folder.name for folder in data.iterdir() if folder.is_dir())
    print(f"{version}: installed {build} ({', '.join(names)})")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("versions", nargs="*", metavar="version")
    parser.add_argument("--login", metavar="NAME", help="Steam account name")
    parser.add_argument(
        "--games-dir",
        type=Path,
        metavar="DIR",
        default=Path(__file__).resolve().parents[1] / "Games",
        help="where to install (default: rimworld-utils/Games)",
    )
    args = parser.parse_args()
    for version in args.versions:
        if not re.fullmatch(r"1\.\d+", version):
            parser.error(f"not a RimWorld version: {version}")

    games = args.games_dir.absolute()
    default_common = (
        Path.home()
        / ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"
    )
    common = Path(os.environ.get("STEAM_COMMON") or default_common)

    versions = []
    for version in args.versions or VERSIONS:
        if (games / version / "RimWorld").exists():
            print(f"{version}: already installed")
        else:
            versions.append(version)

    try:
        if versions:
            steamcmd = SteamCmd(games / "steamcmd")
            steamcmd.install()
            app = steamcmd.app_info()
            account = args.login or steamcmd.saved_account()
            if not account:
                if not sys.stdin.isatty():
                    raise SetupError("No saved Steam login: run this in a terminal")
                account = input("Steam account name: ").strip()
            steamcmd.run("+login", account, interactive=sys.stdin.isatty())
            for version in versions:
                install_version(
                    version, games, steamcmd, account, app, common / "RimWorld/Mods"
                )
    except (SetupError, OSError, EOFError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    for folder, app_id in REQUIRED_APPS.items():
        if not (common / folder).is_dir():
            print(
                f"Launching needs {folder}, which Steam hasn't installed: open steam://install/{app_id}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
