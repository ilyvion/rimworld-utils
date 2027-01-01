# CLAUDE.md

> This file is `/home/alex/Documents/Projects/RimWorld/rimworld-utils/CLAUDE.shared.md`, which each mod's `CLAUDE.md` links to or imports. To edit it, write to that path (writes through the symlink are refused). The `CLAUDE.md` in `rimworld-utils` is only for work on `rimworld-utils` itself.
>
> Every `.md` linked from here (`docs/tests.md`, `devtools/…`, `lore/…`, etc.) exists only in `/home/alex/Documents/Projects/RimWorld/rimworld-utils/`, not in this repo. Read linked files from there.
>
> A repo's own instructions live in its `CLAUDE.local.md` (loaded after this file); edit that, not this, for repo-specific changes.

## Sibling repositories

Both live next to this repo under `RimWorld/` and are the user's own; read their source when a type, property or script isn't defined in this repo.

- **`../ilyvion.Laboratory`**: shared library mod (namespace `ilyvion.Laboratory`; caches, coroutines, `Boxed<T>`, other utilities), for projects that set `<UseLaboratory>true</UseLaboratory>`. Check here first for a type not found in `Source/`. The mod's `VersionCheckDef` (`Common/Defs/VersionCheck.xml`) names the Laboratory version it needs; `LAB…` build errors and warnings say when to add or raise it.
- **`../rimworld-utils`**: shared build tooling (not a mod): `Common.props`/`Common.targets` (imported by `Directory.Build.props`), scripts, shared conventions.

`scripts/` in a mod's root is a symlink to `rimworld-utils/scripts`. A script works on the mod whose link it is called through, whatever the current folder: `scripts/<name>.sh` from the mod's root, or `../OtherMod/scripts/<name>.sh`. Never call one through its resolved path in `rimworld-utils`.

When a script fails because a program, game copy or checkout is missing, `scripts/doctor.sh` lists everything that is missing on this computer, what needs it and how to get it. Tell the user what to install.

## Skills only the user can start

Agents can't start these skills and don't see them in their skill list. When a task calls for one, ask the user to type its name.

| Skill | What it does |
| --- | --- |
| `/new-rimworld-mod` | Creates a new, empty mod |
| `/add-devtools-tests` | Adds an in-game test project to a mod without one |
| `/rimtest-to-devtools` | Converts RimTest Redux tests to DevTools |
| `/add-unit-tests` | Adds a project for tests that run without the game, and moves suitable tests there |
| `/rimworld-testing-opportunities` | Reports what else in a mod could be tested |
| `/add-bridge-tools` | Adds GABS tools of a mod's own |
| `/bridge-tools-opportunities` | Reports which GABS tools of its own a mod would benefit from |
| `/convert-langdata` | Moves a mod onto `UseLanguageData` |
| `/laboratory-opportunities` | Reports newer Laboratory features a mod could use |
| `/move-to-mods` | Moves a report's entries about other mods to those mods' reports |
| `/add-multiplayer-support` | Makes a mod compatible with the Multiplayer mod |
| `/update-rimworld-version` | Adds support for another RimWorld version |
| `/fix-17-warnings` | Fixes the warnings of a mod's 1.7 build |
| `/release-mod` | Releases a mod: does every step in `docs/release.md`, the two release checks below included, and asks once before it publishes |
| `/bump-check-full-suite` | Release check that runs the full test suite |
| `/bump-check-rimbridge` | Release check of unreleased changes in a live game |
| `/setup-github-repo` | Creates a mod's GitHub repository and `origin` remote |
| `/git-blame-ignore-revs` | Updates `.git-blame-ignore-revs` |

## Read before working on

| Work | Read first |
| --- | --- |
| `Integrations/<OtherMod>/`, a `Source/<ModName>.<OtherMod>` project, `.deps/` | [integrations.md](docs/integrations.md) |
| Any game art (icons, buildings, pawns, plants, terrain, effects) | [rimworld-art-style-guide.md](docs/rimworld-art-style-guide.md), and for UI icons also [icons.md](docs/icons.md) |
| Keyed translations in a project with `<UseLanguageData>true</UseLanguageData>` | [LanguageDataGenerator/GUIDE.md](LanguageDataGenerator/GUIDE.md) |
| `[TaggedUnion]` classes (`<UseTaggedUnions>true</UseTaggedUnions>`) | [TaggedUnions/GUIDE.md](TaggedUnions/GUIDE.md) |
| Tests | [tests.md](docs/tests.md) |
| A mod's own GABS tools | [bridge-tools.md](docs/bridge-tools.md) |
| A release; make or push one only when asked to | [release.md](docs/release.md) |

## Code conventions

### Non-public members of referenced assemblies

Use a `Publicize` item in the `.csproj` (Krafs.Publicizer), never reflection, to reach a private/internal member of RimWorld or another mod. Syntax and examples: `lore/build.md`.

### No null-forgiving `!` in mod code

In mod code, use the null-forgiving operator (`!`) only where it's trivially provable that the value can't be null. Otherwise handle null: send it down the code's existing failure path, or throw with `?? throw`. Test code may use `!` freely.

For `AccessTools` lookups, whose results are nullable on 1.7:

- A method of the mod itself: get it from a delegate, which is never null: `((Func<Bill, bool>)OurMethod).Method`.
- A member of the game or another mod: declare the field as `MethodInfo?`/`FieldInfo?` and report a null like any other patch target that wasn't found. Check for null before `instruction.Calls(...)`/`LoadsField(...)`, which throw on it.

After adding or changing a Harmony patch or an `AccessTools` lookup, run `scripts/check_patches.sh` once every version is built: it reports targets, fields and properties that don't exist, patches of abstract methods, and patch parameters that don't fit. Above a lookup that is meant to find nothing on some versions, put `// PatchCheck: missing on 1.4, 1.5`.

### No destructive Harmony prefixes

Avoid a Harmony prefix that always returns `false`: it silently disables the original's side effects and every other mod's transpilers on that method. Returning `false` only in specific, narrow circumstances is fine. To change part of what a method does, change only the call sites that need it with a transpiler: `lore/harmony.md`, "Change specific call sites with a transpiler".

### Global usings

Files don't `using Verse;`/`RimWorld`/`UnityEngine`/`HarmonyLib` etc. because shared global usings provide them. **Do not investigate where a type comes from**; if a `using` is missing, the compiler will say so.

### Filename and copyright headers

In a mod whose `.cs` files start with their name and a copyright line, `scripts/build_all.sh --format` adds and corrects these lines from the git history (`scripts/update_headers.py`), and the mod's GitHub builds warn about wrong or missing ones. Don't write or edit them by hand, except for lines that name other authors, which the script never touches. A commit that only formats code or makes another mechanical change doesn't count for the years once it is in `.git-blame-ignore-revs`: after such a commit, run `scripts/blame_ignore.py add <commit> "<reason>"`, and commit the file with the next change. Mark a folder of other people's code as `linguist-vendored` in `.gitattributes` to have the script skip it.

### Translations

- Add every new text to all of the project's languages, not just English.
- With `UseLanguageData`, translate through the generated class (`LanguageData.Common.GoToJob(jobName)`), never with `"Key".Translate(...)` or a key built from an enum member. Only keys built at runtime from other values (strings, def names) stay strings. Name a new key's placeholders in a `<!-- params: {0}: name -->` comment in the English file.

## RimWorld game installation

- **1.7** (Steam/Flatpak): `/home/alex/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/RimWorld` has the assemblies (`Assembly-CSharp.dll`, `UnityStubs.dll`, `Waylith.dll`, …), and `Data` in it the defs, textures and other game data.
- **1.3–1.6**: in `/home/alex/Documents/Projects/RimWorld/rimworld-utils`, `Games/<version>/RimWorld` has the games, and `Game Assemblies/<version>/` links to their assemblies; `rg` and `find` need `-L` to look inside. A broken link means that the version isn't installed: ask the user to run `rimworld-utils/scripts/setup_games.py` in a terminal. Never read or print the contents of `Games/steamcmd/home`: it holds the Steam login.

The decompiler MCP has these assemblies registered by alias, and many other mods and libraries:

- `Assembly-CSharp.dll`: `rw13`, `rw14`, `rw15`, `rw16`, `rw17`
- 1.7: `unitystubs17` (`UnityStubs.dll`), `waylith17` (`Waylith.dll`), `rw17-corelib` (`System.Private.CoreLib.dll`), `harmony17` (`0Harmony.dll`)
- 1.6: `unitycore16` (`UnityEngine.CoreModule.dll`), `harmony16` (`0Harmony.dll`)

**Pass the alias as `contextAlias` on every call that takes it**; the assembly loads on demand. Without it, a call searches whatever assembly is current, so check the context before concluding that a type or member doesn't exist. Before calling `load_assembly`, look for an existing alias with `list_contexts`, `includeRegistered: true` and a `filter`; don't register a second one for the same file.

## RimWorld modding lore (`lore/`)

Short write-ups of modding pitfalls and vanilla behavior. Before working in an area below, or when an error or unexpected behavior shows up in one, run `rg '^## ' lore/<file>.md` and read the relevant entries, not the whole directory. For an error, search `lore/` for part of its text.

| File | Area |
| --- | --- |
| `lore/build.md` | Compile errors, missing `using`, vanilla type names, `Publicize`, background-thread restrictions, `About.xml` load failures |
| `lore/harmony.md` | Any Harmony patch: overloads, `out`/`ref`, generics, optional mods, `__result`, `TargetMethod`, patches that some callers ignore |
| `lore/runtime-17.md` | How 1.7's runtime (.NET 10, Waylith) differs from 1.6's (Mono, Unity): assembly names, `GetTypes()`, string hashes, DLLs that several mods ship, noticing that the game closes |
| `lore/injected-fields.md` | Extra data on another class: `[InjectedField]`, `ConditionalWeakTable`/`WeakTable` |
| `lore/defs.md` | Authoring/patching Defs, comps, `colorGenerator`, def names/labels, `WorldComponent.FinalizeInit` |
| `lore/patches.md` | XML patch operations, XPath, patches conditional on a mod |
| `lore/things.md` | Things, buildings, blueprints, zones, hediffs, filth, coolers, caravans/world movers, `ThingComp` ticking |
| `lore/pawns.md` | Pawn names/traits, spawning, `WorldPawns`, finding pawns, mutant/downed, breaks during long jobs |
| `lore/factions.md` | Faction generation, `FactionDef` |
| `lore/ideology.md` | Precepts, rituals |
| `lore/ui.md` | IMGUI, windows, gizmos, float menus, letters, scroll views, text metrics, coordinates, hotkeys, keyboard focus |
| `lore/sounds.md` | `SoundDef`, one-shots, sustainers |
| `lore/textures.md`, `lore/assets.md` | Textures, graphics classes, asset paths, AssetBundles, "Could not load", asset packs (`Assets.zip`; textures or sounds that differ between a release and a local build) |
| `lore/animation.md` | Custom pawn/plant rendering, per-frame animation |
| `lore/weather.md` | Weather, silencing music from a `GameCondition` |
| `lore/world-incidents.md` | Starting `GameCondition`s, faction leader death |
| `lore/scribe-saving.md` | Saving custom `WorldObject`s, rocks and chunks, exceptions in `ExposeData`, static caches across load |
| `lore/performance.md` | Measuring with a profiler, ticking cost, per-tick patches, calls that are slow on Mono, `MapComponent` pausing, pawn-path pool errors |
| `lore/localization.md` | User-facing strings, Keyed/DefInjected |
| `lore/compat.md` | Conflicts with other mods' Harmony patches |
| `lore/test-loop.md` | `Player.log` errors, time-advance debug actions in tests |
| `lore/misc.md` | 1.5 → 1.6 porting, `LookTargets`/`CellRect` defaults, second camera, stray right-click |

- A hook points out entries that match an edit or a decompiler search, by pattern: no hint doesn't mean there is no entry.
- Before relying on an entry without a `<!-- checked: <versions> -->` comment, or on what its `**Unverified:**` lists, check the claim with the decompiler MCP or vanilla defs, on 1.6 and 1.7, and record the result in the entry.
- Before adding, changing or deleting an entry, read [lore-format.md](docs/lore-format.md), which also says when something deserves one.

## Writing tests

Every code change needs tests where testable. Read [tests.md](docs/tests.md) before writing any: it says which project and framework a test belongs in, and which `devtools/` file to read.

- **Bug fix:** write the test reproducing the bug first and run it, filtered, before touching the code under test: it must fail on its assertion, not on a compile error. Then fix the bug and rerun it to see it pass. Don't revert a fix to check that a test catches it.
- **Changing working behavior that has no coverage:** first write a passing test capturing current behavior, then change it and update the test.

## Running the test suite

Run in-game tests with one foreground Bash call (`timeout: 600000`), which builds the version, launches the game, waits for the run and prints the result:

```
scripts/run_tests.sh --filter 'class == FooTests || method == Bar' [<version>]
scripts/run_tests.sh --changed [--dry-run] [--filter '<more tests>'] [<version>]
```

`--changed` chooses the tests that cover the uncommitted changes, and prints why and which changes it isn't sure about or found no test for. Use it for the last run of a task, after a look at the choice with `--dry-run`, and add the tests it can't know of with `--filter`. While working on one test, use `--filter` alone.

Join filter conditions with `||` or `&&`, never `or`/`and`. [running-tests.md](docs/running-tests.md) has the other options (test plans, run seeds, timeouts), the exit codes, and what a RimTest Redux project needs, which has no filter. Read it when a run ends with an exit code other than 0 or 1, and before the first RimTest Redux, test plan or smoke run.

- **A task runs only the tests for what it changed, filtered, never the full unfiltered suite.** The full suite runs once per release, through `/bump-check-full-suite`. This overrides any skill's default requirement of a final full-suite regression run, including `address-task`'s. A skill that needs a full run for its own result (`rimtest-to-devtools` comparing passed counts, `update-rimworld-version` on the version it adds) still does one.
- **Versions:** run in-game tests on 1.7 only (1.6 if the mod doesn't support 1.7), unless a skill says otherwise for itself. Other versions only need to build. After a change with code or files specific to a version before 1.6 (`#if`, a version load folder), also run `scripts/smoke.sh <version>`, which checks that the mod loads there.
- **Unit tests without the game:** if the mod has a `<ModName>.UnitTests` project, run `OBJ_DIR=obj/agent scripts/run_unit_tests.sh` after changing code it covers, unfiltered and on every version: it takes seconds.
- **Only one RimWorld instance runs at a time** on the whole computer, subagents and other sessions included; the scripts enforce it. Exit code 7 means that another mod's game is running: never stop it, but do other work and try again later.
- **Logs and config** of a launched game are in `.savedatafolder/<version>/` in the project root: `Player.log`, DevTools' `Test.log`, and the enabled mods in `Config/ModsConfig.xml`. The global Steam/Flatpak ones belong to the user's own game. Never delete, truncate or move `Player.log` or `Test.log`; the next launch replaces them.

## Live game checks

Launch and drive a live game with the `run` skill, only when asked to; running the test suite is always fine. Write and run the change's tests first: the in-game check confirms what they cover, and doesn't replace them.

- **Versions:** check on 1.7 (1.6 if the mod doesn't support 1.7), and also on 1.6 when the change has code or files specific to it (`#if v1_6`, a version load folder). RimBridgeServer supports no older versions.
- **After a code change,** stop the game with `games_stop` and launch it again; don't rely on the `ilyvion.hotswap` dev mod to pick up the rebuilt assembly. Stop the game as soon as it is no longer needed, since every other mod's runs wait for it.
- **Notes for the release check:** `/bump-check-rimbridge` finds what to check in the changelog, commits and diff. If it should look at something that these don't show or that the tests can't tell, leave a note with `scripts/bump_check_note.sh add` (`--help` lists the other commands).
- **`debug-assistance` MCP server:** the user's DebugAssistance mod (`../DebugAssistance`) serves it from inside a running game, for captured errors, method call probes, hot patches and decompiling. It is off by default, so a failed connection is normal: don't report or troubleshoot it. If a task needs its tools, ask the user to start a game with that mod and its 'Enable MCP server for AI agents' setting on.

## Verifying a build succeeds

- Every code change must be verified by an actual build with 0 warnings and 0 errors. Fix the warnings your change introduced, and report the others in your summary to the user.
- Defs, XML patches, `About.xml`, and adding, removing or renaming a translation key or changing its placeholders need a build too. Rewording existing translation text or editing documentation needs no build or test run.
- While iterating, build only the version you test on, with `OBJ_DIR=obj/agent scripts/build.sh <version>`. With `--release` before the version, it only compiles the Release build, without installing it. Never run `dotnet build` on a mod directly: it doesn't wait for other sessions' builds, and overlapping builds can damage each other's files. The user's IDE uses `obj/<version>`: sharing it causes `CS0009: ... Image is too small` and missing-type errors, so never build into, delete or clean it.
- Don't build before a test run or GABS launch, which build the launched version themselves.
- When the change is otherwise done, run `OBJ_DIR=obj/agent scripts/build_all.sh --format` once: it corrects the source files' headers if the mod uses them, formats the code with `csharpier format .`, builds every supported version, and prints each one's warnings and errors and a summary. Don't pipe its short output through `tail`. Run it again only if fixing what it reports changes code.
- Builds are incremental, and still report all of the mod's current warnings. If the output looks stale, `--rebuild` (`REBUILD=true` for `build.sh`) recompiles everything; don't delete `obj/agent` unless that doesn't help.
- `scripts/hot-reload.sh` is the user's interactive tool, and doesn't replace a build or test run.

## CHANGELOG.md

- Add entries with `scripts/changelog_add.sh <Dependencies|Added|Changed|Fixed> "<entry>" ["<entry>"...]`, which puts them in the right place and prints the resulting Unreleased section. Read or edit the file directly only to change existing entries. Use apostrophes ('...') in entries, never double quotes.
- When the required version of a dependency changes, such as Laboratory's in `VersionCheckDef`, run `scripts/changelog_add.sh Dependencies "ilyvion's Laboratory: v<version>"`, which adds or updates it. `--remove-dependency "ilyvion's Laboratory"` removes it.
- After adding or changing entries, run `scripts/steam_changelog_check.sh`, and fix the problems it prints. If the section is over Steam's size limit, tell the user.
- After editing `CHANGELOG.md` or a translated changelog (`Languages/<language>/ChangeLogs/*.md`) directly, also run `scripts/changelog_lint.py`.

## Mod documentation

`scripts/doc_check.sh [KEYWORD...]` checks the version in `About/About.xml` and `SteamDescription.txt`'s size and text, and lists where these, `README.md` and the wiki (`../<mod>.wiki`) mention the keywords. Run it after editing any of them, and with a changed feature's names to find text that the change makes wrong. The `sync-documentation` skill brings the documents up to date with the mod.
