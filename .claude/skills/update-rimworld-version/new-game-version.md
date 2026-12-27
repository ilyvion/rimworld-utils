# Adding a RimWorld version to the shared tooling

Done once in `rimworld-utils`, before the first mod is ported to a version its tooling doesn't know. An edit here takes effect in every mod at once, so existing versions must keep building the same way. `<new>` is the version being added, and `<previous>` the newest one the tooling knows.

First find out what the new version is, from its files in the game root and its NuGet packages; don't assume it matches the previous one:

- The .NET runtime it runs on, which decides `TargetFramework`.
- The Harmony version that the Harmony mod ships for it, and the `Krafs.Rimworld.Ref` package for it, stable or prerelease.
- The names of its assemblies and executable, and the Steam Linux Runtime that Steam launches it in.

## Build

- `Common.props`:
    - the `TargetFramework` choice, whose fallback for an unlisted version is `net481`
    - a `When` with its `v<X>_<Y>` and `_OR_GREATER` constants, the ones for every earlier version included; `CopyLocalLockFileAssemblies` on .NET; and `RimWorldFallbackVersion`, which holds a single version
    - the `Lib.Harmony` and `Krafs.Rimworld.Ref` references, whose fallback also adds `PolySharp`
    - the `UseTestKit` condition, once DevTools supports the version
    - the default `RimWorldVersion`
- `Common.targets`: the conditions of `ExcludeLaboratoryPolyfills` and `IsExternalInit.cs`, which name 1.6 and 1.7.
- `scripts/build.sh`: `EXTRA_RW_<X>_<Y>_FILES` in its list of allowed variables.
- `.claude/skills/add-unit-tests/UnitTests.csproj.template`, and the `<Mod>.UnitTests` projects made from it: the package groups for 1.7 and for every other version.

## Running the game

- The Steam install holds only the newest version. Once it is `<new>`, `<previous>` has to come from `Games/<previous>/RimWorld`: add it to `VERSIONS` in `scripts/setup_games.py`, with a link in `Game Assemblies/`, and check that the script handles its executable's name. The user runs the script.
- `scripts/gabs-launch.sh`, `debug-launch.sh` and `hot-reload.sh` take every version that `1.[0-6]` doesn't match from the Steam install, so `<previous>` needs its path in `Games/` there.
- The default version in those three scripts and in `build.sh`, `run_tests.sh` and `wait_for_test_runner.sh`.
- `tasks.json` and `launch.json`: a build task, the launch configurations and the version inputs.

## Tests

- DevTools (`../Third-Party/DevTools`) has to support the version before in-game tests can run on it. It is a repository of its own: ask the user before changing it.
- `BUMP_CHECK_TEST_VERSIONS` in `scripts/bump_check_lib.sh`, once DevTools does.

## Documentation

- `CLAUDE.md`: "RimWorld game installation" (versions, paths, decompiler aliases) which version in-game tests run on, and "Live game checks" (versions).
- The decompiler MCP: register `Assembly-CSharp.dll` as `rw<X><Y>`, and point `<previous>`'s alias at its new path.
- The DevTools versions named in this skill and in the `add-devtools-tests` and `rimtest-to-devtools` skills, once DevTools supports the version.
- `versions/<new>.md` next to this file: what the version changed, in the form of the files there. Compare the game's assemblies with `compare_contexts`, and add to the file what the first ports turn up.

## Verify

`rg -n '1\.7|v1_7' . -g '!OPPORTUNITIES*'` (with the previous version's number) finds places this list lacks: check whether each means that one version or that version and later. Add missing places to the list.

Run the checks that the "Checking a change here" table in `CLAUDE.local.md` names for the changed files. Then build ilyvion.Laboratory for every version it supports and for `<new>`, since most mods depend on it: it is the first to port.
