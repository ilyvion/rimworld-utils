# CLAUDE.md

> This file is usually a symlink into sibling mod repos; its canonical home is `/home/alex/Documents/Projects/RimWorld/rimworld-utils/CLAUDE.md`. To edit it, write to that path (writes through the symlink are refused).
>
> Every `.md` linked from here (`tests.md`, `devtools/…`, `lore/…`, etc.) exists only in `/home/alex/Documents/Projects/RimWorld/rimworld-utils/`, not in this repo. Read linked files from there.
>
> A repo's own instructions live in its `CLAUDE.local.md` (loaded after this file); edit that, not this, for repo-specific changes.

## Sibling repositories

Both live next to this repo under `RimWorld/` and are the user's own; read their source when a type, property or script isn't defined in this repo.

- **`../ilyvion.Laboratory`**: shared library mod (namespace `ilyvion.Laboratory`; caches, coroutines, `Boxed<T>`, other utilities). Available only when the project sets `<UseLaboratory>true</UseLaboratory>`. Check here first for a type not found in `Source/`. Build error `LAB0001` (in C#) or `LAB0004` (in Defs and Patches) means the mod uses Laboratory API newer than the version the mod's `VersionCheckDef` (`Common/Defs/VersionCheck.xml`) asks for: raise the version there. Warning `LAB0002` means the mod has no such def: add one.
- **`../rimworld-utils`**: shared build tooling (not a mod): `Common.props`/`Common.targets` (imported by `Directory.Build.props`), build/version/refs scripts, shared conventions.

## Shared scripts

`scripts/` in a mod's root is a symlink to `rimworld-utils/scripts`, which holds the shared build, test, release and refs scripts. Run them from the mod's root as `scripts/<name>.sh`; they find the mod from the path they're called by, so never call them through their resolved `rimworld-utils/scripts/` path.

## Skills only the user can start

Agents can't start these skills and don't see them in their skill list. When a task calls for one, ask the user to type its name. Sections below name others where they apply.

| Skill | What it does |
| --- | --- |
| `/add-multiplayer-support` | Makes a mod compatible with the Multiplayer mod |
| `/update-rimworld-version` | Adds support for another RimWorld version |
| `/fix-17-warnings` | Fixes the warnings of a mod's 1.7 build |
| `/rimworld-testing-opportunities` | Reports what else in a mod could be tested |
| `/bridge-tools-opportunities` | Reports which GABS tools of its own a mod would benefit from |
| `/laboratory-opportunities` | Reports newer Laboratory features a mod could use |
| `/bump-check-rimbridge` | Release check of unreleased changes in a live game, which `bump_version.sh` requires |
| `/setup-github-repo` | Creates a mod's GitHub repository and `origin` remote |
| `/git-blame-ignore-revs` | Updates `.git-blame-ignore-revs` |

## Non-public members of referenced assemblies

Use a `Publicize` item in the `.csproj` (Krafs.Publicizer), never reflection, to reach a private/internal member of RimWorld or another mod. Syntax and examples: `lore/build.md`.

## No null-forgiving `!` in mod code

In mod code, use the null-forgiving operator (`!`) only where it's trivially provable that the value can't be null. Otherwise handle null: send it down the code's existing failure path, or throw with `?? throw`. Test code may use `!` freely.

For `AccessTools` lookups, whose results are nullable on 1.7:

- A method of the mod itself: get it from a delegate, which is never null: `((Func<Bill, bool>)OurMethod).Method`.
- A member of the game or another mod: declare the field as `MethodInfo?`/`FieldInfo?` and report a null like any other patch target that wasn't found. Check for null before `instruction.Calls(...)`/`LoadsField(...)`, which throw on it.

## No destructive Harmony prefixes

Avoid a Harmony prefix that always returns `false`, replacing a vanilla (or other mod's) method body with its own: it silently disables the original's side effects and every other mod's transpilers on that method. Returning `false` only in specific, narrow circumstances is fine. To change part of what a method does, change only the call sites that need it with a `Transpiler`, leaving the rest of the original intact. Recipe: `lore/harmony.md`, "Change specific call sites with a transpiler".

## Integrations with other mods

Before working on an `Integrations/<OtherMod>/` folder, a `Source/<ModName>.<OtherMod>` project, or `.deps/`, read [integrations.md](integrations.md).

## Global usings

Files don't `using Verse;`/`RimWorld`/`UnityEngine`/`HarmonyLib` etc. because shared global usings provide them. **Do not investigate where a type comes from**; if a `using` is missing, the compiler will say so.

## RimWorld game installation

RimWorld 1.7 (Steam/Flatpak):

- Assemblies (`Assembly-CSharp.dll`, `UnityStubs.dll`, `Waylith.dll`, …): game root, `/home/alex/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/RimWorld`
- Game data (defs, textures, …): `…/common/RimWorld/Data`

Assemblies for 1.3–1.6 are in `/home/alex/Documents/Projects/RimWorld/rimworld-utils/Game Assemblies/<version>/`. Use these for anything specific to a version older than 1.7.

The 1.3–1.6 games themselves are in `rimworld-utils/Games/<version>/RimWorld`, outside git. The folders in `Game Assemblies/` are symlinks into them, broken until the game is installed; `rg` and `find` need `-L` to look inside. `rimworld-utils/scripts/setup_games.py` downloads the versions that are missing; the user has to run it in a terminal the first time, to log in to Steam. Never read or print the contents of `Games/steamcmd/home`: it holds that login.

The decompiler MCP has `Assembly-CSharp.dll` for each version registered as `rw13`, `rw14`, `rw15`, `rw16` and `rw17`. Pass the alias as `contextAlias` (or call `select_context`) instead of calling `load_assembly`; it loads on demand. Also registered:

- 1.7: `unitystubs17` (`UnityStubs.dll`), `waylith17` (`Waylith.dll`), `rw17-corelib` (`System.Private.CoreLib.dll`), `harmony17` (the Harmony mod's `0Harmony.dll`)
- 1.6: `unitycore16` (`UnityEngine.CoreModule.dll`), `harmony16` (the Harmony mod's `0Harmony.dll`)

Many other mods and libraries have aliases too.

- **Pass `contextAlias` on every call that takes it.** Without it, a call uses the current context, which can be any assembly. Before concluding that a type or member doesn't exist, check that the search ran in the right context.
- **Before calling `load_assembly`, look for an existing alias** with `list_contexts`, `includeRegistered: true` and a `filter`. Don't register a second alias for the same file.

## RimWorld modding lore (`lore/`)

Short write-ups of modding pitfalls and vanilla behavior. Don't read the whole directory. Before working in an area below, or when an error or unexpected behavior shows up in one, read the matching file, or `rg '^## ' lore/<file>.md` and read only the relevant sections. For an error, search `lore/` for part of its text: an entry's `**Symptom:**` has the message, and its `**Do:**` what to do.

| File | Area |
| --- | --- |
| `lore/build.md` | Compile errors, missing `using`, vanilla type names, `Publicize`, background-thread restrictions, `About.xml` load failures |
| `lore/harmony.md` | Any Harmony patch: overloads, `out`/`ref`, generics, optional mods, `__result`, `TargetMethod`, patches that some callers ignore |
| `lore/runtime-17.md` | How 1.7's runtime (.NET 10, Waylith) differs from 1.6's (Mono, Unity): assembly names, `GetTypes()`, string hashes, DLLs that several mods ship |
| `lore/injected-fields.md` | Extra data on another class: `[InjectedField]`, `ConditionalWeakTable`/`WeakTable` |
| `lore/defs.md` | Authoring/patching Defs, comps, `colorGenerator`, def names/labels, `WorldComponent.FinalizeInit` |
| `lore/patches.md` | XML patch operations, XPath, patches conditional on a mod |
| `lore/things.md` | Things, buildings, blueprints, zones, hediffs, filth, coolers, caravans/world movers, `ThingComp` ticking |
| `lore/pawns.md` | Pawn names/traits, spawning, `WorldPawns`, finding pawns, mutant/downed, breaks during long jobs |
| `lore/factions.md` | Faction generation, `FactionDef` |
| `lore/ideology.md` | Precepts, rituals |
| `lore/ui.md` | IMGUI, windows, gizmos, float menus, letters, scroll views, text metrics, coordinates, hotkeys |
| `lore/sounds.md` | `SoundDef`, one-shots, sustainers |
| `lore/textures.md`, `lore/assets.md` | Textures, graphics classes, asset paths, AssetBundles, "Could not load", asset packs (`Assets.zip`; textures or sounds that differ between a release and a local build) |
| `lore/animation.md` | Custom pawn/plant rendering, per-frame animation |
| `lore/weather.md` | Weather, silencing music from a `GameCondition` |
| `lore/world-incidents.md` | Starting `GameCondition`s, faction leader death |
| `lore/scribe-saving.md` | Saving custom `WorldObject`s, rocks and chunks, exceptions in `ExposeData`, static caches across load |
| `lore/performance.md` | Ticking cost, per-tick patches, `MapComponent` pausing, pawn-path pool errors |
| `lore/localization.md` | User-facing strings, Keyed/DefInjected |
| `lore/compat.md` | Conflicts with other mods' Harmony patches |
| `lore/test-loop.md` | `Player.log` errors, time-advance debug actions in tests |
| `lore/misc.md` | 1.5 → 1.6 porting, `LookTargets`/`CellRect` defaults, second camera, stray right-click |

A hook (`~/.claude/hooks/suggest-lore.py`) points out entries that match an edit or a decompiler search; it matches by pattern, so no hint doesn't mean there is no entry.

`<!-- checked: 1.6, 1.7 -->` below a heading names the versions on which the entry was checked. Before relying on an entry without it, or on what its `**Unverified:**` lists, check the claim with the decompiler MCP or vanilla defs, on 1.6 and 1.7, and record the result in the entry.

Before adding, changing or deleting an entry, read [lore-format.md](lore-format.md): when something deserves an entry, the format, the rules for samples, and when to retire one.

## Generating game art

- [RimWorld Art Style Guide](rimworld-art-style-guide.md): mandatory before drawing any game art (icons, buildings, pawns, plants, terrain, effects); covers vanilla style and the colouring system.
- [Generating UI icons](icons.md): UI icon workflow; defers to the style guide for style.

## Translations

When a project has multiple languages, add every new text to all of them, not just English.

### Keyed translations in code (`UseLanguageData`)

A project with `<UseLanguageData>true</UseLanguageData>` gets a generated internal `LanguageData` class for its Keyed translations; read [LanguageDataGenerator/GUIDE.md](LanguageDataGenerator/GUIDE.md) before working with it. In such a project:

- Translate a key through it (`LanguageData.Common.GoToJob(jobName)`, `LanguageData.Common.Manage.Self`), never with `"Key".Translate(...)` (warning `LD0014` reports a literal that equals a key). Pass a raw key where an API takes one as `LanguageData.Keys.…`. Keys that differ only in an enum member's name get a key group (`<!-- group: Prefix.{mode: ModeEnum} -->`, GUIDE.md's "Key groups") and are translated through its method, not built with `$"Prefix.{mode}"`. Only keys built at runtime from other values (strings, def names) stay strings.
- A new key with placeholders gets a `<!-- params: {0}: name -->` comment in the English file naming each parameter.
- Moving a project without it onto it: ask the user to type `/convert-langdata` (agents can't start that skill).

## Tagged unions (`UseTaggedUnions`)

A project with `<UseTaggedUnions>true</UseTaggedUnions>` gets a source generator that adds conversions and exhaustive `Match`/`Switch` methods to abstract partial classes marked `[TaggedUnion]`. Read [TaggedUnions/GUIDE.md](TaggedUnions/GUIDE.md) before writing or changing one.

## Which test framework a project uses

Check the `<ModName>.Tests` project's references: `RimTestRedux.csproj` (`[TestSuite]`) means **RimTest Redux**; `DevTools.csproj` (`using DevTools.Testing;`, `[TestFixture]`) means **DevTools**. Test instructions have a branch for each.

A `<ModName>.UnitTests` project is separate from that choice: it uses xunit and runs without the game ("Unit tests without the game" below). A mod can have both projects.

- A mod with no `<ModName>.Tests` project (`scripts/run_tests.sh` exits with code 4 and `No test project …`): ask the user to type `/add-devtools-tests` (agents can't start that skill).
- To convert RimTest Redux to DevTools, ask the user to type `/rimtest-to-devtools` (agents can't start that skill).

### DevTools reference (`devtools/`)

Before writing or changing DevTools tests or test projects, read the files below that match the work, not the whole directory. Paths in parentheses inside them are relative to the DevTools repo, `/home/alex/Documents/Projects/RimWorld/Third-Party/DevTools`.

| File | Read when |
| --- | --- |
| `devtools/writing-tests.md` | Writing any test: fixtures, attributes, test lifecycle, coroutine tests, creating maps/pawns/things, whitelisting expected log output |
| `devtools/assertions.md` | `Expect` methods and their gaps, `Test.Fail`/`Skip`, helper types (`WaitTicks`, `ScopedMethodHook`, `MockGameTicks`, …) |
| `devtools/scene-harness.md` | `TestType.Playing` tests with a live colony: TestKit's `TestScene`/`SceneFixture`, cleanup, ticking, settings |
| `devtools/test-plans.md` | Tests that need another mod loaded: `TestPlans/*.xml`, `run_tests.sh --plan` |
| `devtools/gotchas.md` | A test fails, hangs or isn't discovered for no obvious reason |
| `devtools/results.md` | Reading `Test.log` beyond what `run_tests.sh` prints: format, exit codes, reports, TCP stream |
| `devtools/launching.md` | DevTools command-line arguments, the in-game Test Explorer, filter expression grammar |
| `devtools/project-setup.md` | Creating or changing a `.Tests` csproj, DevTools `ProjectReference`, `UseTestKit`, integration test projects |
| `devtools/overview.md` | DevTools' subsystems and build, how it discovers fixtures, fetching it, source map of the DevTools repo |
| `devtools/rimtest-translation.md` | Converting RimTest Redux tests (the `rimtest-to-devtools` skill) |

## Running the test suite

Run the tests with one foreground Bash call (`timeout: 600000`), which builds the version, launches the game, waits for the run and prints the result:

```
scripts/run_tests.sh [--filter '<expr>'] [--plan <name>] [--seed <n>] [--timeout SECONDS] [--wait SECONDS] [<version>]
```

- `--filter` is a DevTools filter expression: `class == FooTests || method == Bar`. Join conditions with `|`/`||` or `&`/`&&`, never `or`/`and`; full grammar in `devtools/launching.md`, "Filter expressions". `--plan` runs `TestPlans/<name>.xml`; it can't be combined with `--filter` (exit code 4), since a plan job's tests are chosen by the `--where` in its `commandLineArgs`. `--seed` repeats a failure that depends on random rolls, with the run seed printed below the failures (for scenes that call `UseOwnRand()`). `<version>` defaults to `RIMWORLD_VERSION` from `.vscode/build_config.sh`, else 1.7.
- It prints the passed and failed counts (and skipped, canceled or not run ones, if any), each failure's message (stack frames are in `.savedatafolder/<version>/Test.log`) and the final result line; for RimTest Redux, the `TESTING START`…`TESTING END` block. Exit codes:

  | Code | Meaning |
  |---|---|
  | 0 | The tests ran and passed |
  | 1 | At least one test failed |
  | 2 | The game exited without finishing the run (crash, a filter that doesn't parse; it prints the end of `Player.log`), or the filter matched no test (check its spelling, and whether the fixture is gated on a mod or DLC that isn't in `ModsConfig.xml`) |
  | 3 | The build failed, or the game never started (e.g. Steam isn't running); it prints the errors |
  | 4 | Usage error |
  | 5 | DevTools failed to start; it prints the load errors (often a Workshop mod not installed for this version) and stops the game |
  | 6 | A game for this project is already running; stop it with `scripts/run_tests.sh --stop <version>`, or `games_stop` for a live session the `run` skill started |
  | 7 | Another mod's game was still running after `--wait`; it is named, and nothing was started |
  | 124 | Timed out (default 590 s); the run may still be going: wait again with `scripts/wait_for_test_runner.sh [--plan] <version>` or stop it with `--stop` |

- A RimTest Redux project needs RimTest Redux enabled in `.savedatafolder/<version>/Config/ModsConfig.xml`, next to the mod under test: without it nothing runs the tests, and that launch has been seen to reset the mod list. Check the file (or ask the user) before the run. `--filter` and `--plan` are DevTools only. Its game is stopped after the run unless `--keep-running` is passed (pass it when the reply asks the user to check something in that game).
- For a live game session (screenshots, UI, debug actions), see "Live game checks" below.
- Run in-game tests on 1.7 only (1.6 if the mod doesn't support 1.7); other versions only need to build, plus a smoke run for code specific to versions before 1.6 ("Smoke runs on 1.3 to 1.5" below). The `update-rimworld-version` and `fix-17-warnings` skills say otherwise for themselves.
- **A task runs only the tests for what it changed, filtered (`--filter`), never the full unfiltered suite.** The full suite (every tested version, every test plan, the unit tests, and a smoke run on each supported version before 1.6) runs once per release, through the `bump-check-full-suite` skill, which `bump_version.sh` requires and only the user can start, by typing `/bump-check-full-suite`. This CLAUDE.md overrides any skill's default requirement of a final full-suite regression run, including `address-task`'s: a project's CLAUDE.md can override a skill's default requirements, and this one does. A skill that needs a full run for its own result (`rimtest-to-devtools` comparing passed counts, `update-rimworld-version` on the version it adds) still does one.
- **Run only one RimWorld instance at a time**, subagents included, whichever mod or version it is for: a test run, a smoke run and a live session each count as one. The scripts enforce it for the whole computer, across sessions; games the user started don't count.
    - `run_tests.sh` and `smoke.sh` wait up to `--wait` seconds (default 240) for another mod's game to exit, then give up with exit code 7. Do other work first and run them again later, or, with nothing else to do, run them with a longer `--wait` and `run_in_background: true`: a release check in a live game can take an hour. Never stop another mod's game.
    - A live session doesn't wait: its launch fails, and `launch-build.log` names the mod whose game is running. `scripts/wait_for_game.sh [--wait SECONDS]` returns once that game has exited.
    - Stop a live session as soon as it is no longer needed, since every other mod's runs wait for it.
- Builds of different mods can run at the same time: a build waits to install its mod while another mod's game is starting or running a test plan, and its output (`launch-build.log` for a launch) names that mod.
- **Your mod's dependencies and listed mods are installed for you.** A build also installs the sibling mods that the mod depends on, and a launch those in its `ModsConfig.xml` or test plan, for the same version. It builds only those whose source changed since they were installed. `Warning: Could not install <folder>` in the output means that a listed mod doesn't build, and that the run used an old copy of it or none.
- Building one version keeps the mod's other installed versions if they match the current source, and deletes them otherwise.
- **Never delete, truncate or move `Player.log` or `Test.log`.** The launch replaces both, and `run_tests.sh` ignores the previous run's logs.
- Each project's launched game uses its own save data folder, `.savedatafolder/<version>/` in the project root: its config (`Config/ModsConfig.xml` for the enabled mods), saves and logs (`Player.log`, and DevTools' `Test.log`) are there. Read them there directly, without searching for them; the global Steam/Flatpak RimWorld config and logs are not the ones these launches use.
- `.savedatafolder` is a throwaway test directory: only `<version>/Config/ModsConfig.xml` and `<version>/Config/Prefs.xml` are kept, so don't store anything else there that is needed later. `scripts/setup_savedata.sh [<version>...]` creates a default `Prefs.xml` for each supported version without one; without that file, 1.3 and 1.4 start in full screen.

### Smoke runs on 1.3 to 1.5

In-game tests don't run on versions before 1.6. `scripts/smoke.sh [--timeout SECONDS] [--wait SECONDS] [<version>...]` checks there that the mod loads: it builds and installs the mod, starts the game hidden with only the mod, its dependencies and the official content, goes to the main menu, opens the mod's settings windows, makes a small map, runs 2000 ticks, opens the mod's main tabs, and fails if the game logged an error. Without a version, it runs every supported version before 1.6; it also accepts 1.6.

- Run it for each affected version after a change with code or files specific to versions before 1.6 (`#if`, a version load folder). A version takes about 1.5 minutes: use `timeout: 600000`.
- Exit codes: 0 passed, 1 the game logged errors, 2 the game exited early, 3 the build failed or the game or a dependency isn't installed, 4 usage error, 6 a game for this project is already running, 7 another mod's game was still running after `--wait`, 124 timed out.
- Logs are in `.savedatafolder/smoke/<version>/`; `SmokeTest.log` has every error with its stack trace.
- On 1.3 the game logs errors about newer `About.xml` fields of every installed mod. Only errors about the mod's own `About.xml` count; `IgnoreIfNoMatchingField="True"` on the field prevents them.
- A def in the mod's files whose class doesn't exist in the version fails the run, although the game leaves it out without logging anything. The check doesn't see what XML patches add, remove or change.

### Unit tests without the game

A mod with a `Source/<ModName>.UnitTests` project (xunit) keeps the tests of code that needs neither RimWorld nor Unity there. CI runs them for every supported version. Put a new test there if it can run without the game, and in `<ModName>.Tests` otherwise. Run them with:

```
OBJ_DIR=obj/agent scripts/run_unit_tests.sh [--filter <part of a test's full name>] [<version>...]
```

- It runs every supported version by default: 1.7 on .NET, earlier ones on Mono in a container, which needs podman or docker.
- After changing code these tests cover, run them on every version, unfiltered: they take seconds, and versions before 1.7 have code paths of their own that in-game runs on 1.7 don't cover. The rule to run only filtered tests is about in-game tests.
- A failure to load `Assembly-CSharp`, `UnityEngine` or `UnityStubs` means the code under test uses a game type (`Mathf` included).
- To give a mod such a project, and move its tests that don't need the game there, ask the user to type `/add-unit-tests` (agents can't start that skill). Its `SKILL.md` also lists what behaves differently in xunit and on Mono.

## Live game checks

Launch and drive a live game with the `run` skill, only when asked to ("Writing tests" below).

- **Versions:** check on 1.7 (1.6 if the mod doesn't support 1.7), and also on 1.6 when the change has code or files specific to it (`#if v1_6`, a version load folder). RimBridgeServer supports only 1.6 and 1.7, so older versions can't be checked this way.
- [bridge-tools.md](bridge-tools.md): a mod's own GABS tools (RimBridgeServer companion DLLs), for checking a feature in a live game with one call instead of many manual ones. To add them, ask the user to type `/add-bridge-tools` (agents can't start that skill).
- **Notes for the release check:** `/bump-check-rimbridge` finds what to check in the changelog, commits and diff. If it should look at something that these don't show or that the tests can't tell, leave a note with `scripts/bump_check_note.sh add`; `--help` lists the other commands.
- **`debug-assistance` MCP server:** served by the user's DebugAssistance mod (`../DebugAssistance`) from inside a running game: captured errors, method call probes, hot patches, decompiling. It is up only while a game runs with that mod enabled and its 'Enable MCP server for AI agents' setting on (off by default), so a failed connection is normal: don't report or troubleshoot it. If a task needs its tools, ask the user to start such a game.

## Hot reload

`scripts/hot-reload.sh` is the user's interactive `dotnet watch` tool (1.7+, builds into `obj/watch/<version>`). It doesn't replace build verification or test runs.

When code changes while a GABS-launched game is running, stop the game with `games_stop` and launch it again; don't rely on the `ilyvion.hotswap` dev mod to pick up the rebuilt assembly.

## Writing tests

Every code change needs tests where testable. See [tests.md](tests.md). If the mod has a `<ModName>.UnitTests` project and the test can run without the game, it goes there: it runs in seconds, on every supported version, and in CI.

- **Bug fix:** write the test reproducing the bug first and run it, filtered, before touching the code under test: it must fail on its assertion, not on a compile error. Then fix the bug and rerun it to see it pass. Don't revert a fix to check that a test catches it.
- **Changing working behavior that has no coverage:** first write a passing test capturing current behavior, then change it and update the test.
- **Checking a change in a live game:** don't launch a live game session unless asked to; running the test suite is fine. When asked, write and run the change's tests first (extracting the logic to test as tests.md describes). The in-game check confirms what the tests already cover; it doesn't replace them.

Tests must never depend on the current value of any mod setting (this mod's or another's), because the test instance's persisted config can hold anything. A test whose code path reads a setting sets it to the value it needs and restores the original: through its scene's `Set` in a DevTools scene test, otherwise with TestKit's `StateRestorer` or a `finally`. Shared DevTools scene and cleanup code lives in `TestKit/` (see [devtools/scene-harness.md](devtools/scene-harness.md)); extend it rather than writing another copy in a mod.

## Verifying a build succeeds

- Every code change must be verified by an actual build; "should compile" is not acceptable.
- A change that only rewords existing translation text (Keyed or DefInjected values) or edits documentation needs no build or test run. Defs, XML patches, `About.xml`, and adding, removing or renaming a translation key or changing its placeholders (`LanguageData` is generated from them) do.
- Success means 0 warnings and 0 errors. Fix warnings your change introduced and rebuild until clean.
- While iterating, build only the version you test on, with `OBJ_DIR=obj/agent scripts/build.sh <version>` (direct `dotnet build`: `--property BaseIntermediateOutputPath=obj/agent/<version>/`). The user's IDE uses `obj/<version>`; sharing it causes `CS0009: ... Image is too small` and missing-type errors. Never delete or clean `obj/<version>`.
- Don't build before a test run or GABS launch: `gabs-launch.sh` builds the launched version itself (with `OBJ_DIR` set), and a failed build makes `scripts/run_tests.sh` exit with code 3 and print the build's errors.
- Run `OBJ_DIR=obj/agent scripts/build_all.sh --format` once, when the change is otherwise done: it runs `csharpier format .`, builds every version in `About/About.xml` `<supportedVersions>`, lists each version's distinct warnings and errors, prints `git status -s`, and ends with a per-version summary. Its output is already short; don't pipe it through `tail`. Run it again only if fixing what it reports changes code. Pass versions as arguments to build only those.
- Builds are incremental, and every build reports all of the mod's current warnings: a project that isn't recompiled repeats the ones from its last compile. If the build output looks stale, `--rebuild` (`REBUILD=true` for `build.sh`) recompiles everything; don't delete `obj/agent` unless that doesn't help.
- A warning in the final build that your change didn't introduce still goes in your summary to the user.

## Formatting code

Code is formatted with `csharpier format .`, which `scripts/build_all.sh --format` (see "Verifying a build succeeds") runs before the final build.

## CHANGELOG.md

Add entries with `scripts/changelog_add.sh <Dependencies|Added|Changed|Fixed> "<entry>" ["<entry>"...]` instead of reading and editing the file. It applies the rules below and prints the resulting Unreleased section; read or edit `CHANGELOG.md` directly only to change existing entries other than dependency versions.

When the required version of a dependency changes, such as Laboratory's in `VersionCheckDef`, run `scripts/changelog_add.sh Dependencies "ilyvion's Laboratory: v<version>"`. It adds the dependency, or updates its version if it is already listed, and adds the note that the release requires the update. `scripts/changelog_add.sh --remove-dependency "ilyvion's Laboratory"` removes both.

- No quotation marks ("..."); use apostrophes ('...').
- Section order per release: Dependencies, Added, Changed, Fixed.
- New entries go at the bottom of their section.

After adding or changing entries, run `scripts/steam_changelog_check.sh`. It prints the Unreleased section's size once converted to Steam markup, and warns and exits with 1 if that is over Steam's 7999-byte change note limit (tell the user when it is), if a line contains `.-`, which means two entries are joined on one line (split them), or if there is a double quote, which fails the Steam upload.

After editing `CHANGELOG.md` or a translated changelog (`Languages/<language>/ChangeLogs/*.md`) directly, run `scripts/changelog_lint.py`. It reports version headers, dates and empty sections that Laboratory's update popup can't show.

## Mod documentation

`scripts/doc_check.sh [KEYWORD...]` checks `<modVersion>` in `About/About.xml`, and that `SteamDescription.txt` is within Steam's size limit and names no RimWorld version. It lists where `README.md`, `SteamDescription.txt`, `About/About.xml` and the wiki (`../<mod>.wiki`) mention the keywords. Run it after editing any of them, and with a changed feature's names to find text that the change makes wrong. The `sync-documentation` skill brings the documents up to date with the mod.

## Releases

Make or push a release only when asked to. Read [release.md](release.md) first: it has the steps in order and who does each, the release checks' marker files, the options of `scripts/bump_version.sh`, the rehearsal (`scripts/release_preflight.sh`), and what pushing the tag starts.
