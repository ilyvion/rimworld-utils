---
name: update-rimworld-version
disable-model-invocation: true
description: "Add support for another RimWorld version to a mod project that uses the shared rimworld-utils tooling, from any version it supports to any other (e.g. 1.5 to 1.7, or 1.7 to a newly released version): load folders, csproj conditions, test project, #if code paths for what differs between the versions, and verification by building every supported version and running the tests. Use when asked to add support for a RimWorld version, port/convert/migrate/update a mod to one, or make a mod work on one."
---

# Adding support for a RimWorld version to a mod

Arguments: the version to add, e.g. `1.7`. Without one, it's the newest version `Common.props` has a branch for.

Terms used below:

- **target**: the version being added.
- **source**: the closest version the mod already supports, normally its newest (`About/About.xml` `<supportedVersions>`).
- **DevTools versions**: 1.6 and 1.7, the only ones DevTools supports.

The versions the mod already supports stay supported: everything specific to the target goes behind a version condition, and every version must still build and pass its tests. Drop an old version only if the user asks for it. Ask the user (AskUserQuestion) whenever something is unclear; don't guess. Do not commit unless told to.

## 0. Preconditions

- **The shared tooling knows the target**: `Common.props` has a `When` for it. If not, tell the user, and offer to add it first by following [new-game-version.md](new-game-version.md). That is a change to `rimworld-utils`, shared by every mod, not part of the mod's port.
- **The mod uses the shared tooling** (its `Directory.Build.props` imports `Common.props`). If not, ask the user whether to convert it first with the `convert-rimworld-shared` skill.
- **Its tests don't use RimTest Redux** (`docs/tests.md`, "Which project and framework"). If they do, ask the user to type `/rimtest-to-devtools` first, so that this port only has to handle DevTools. If the mod supports no DevTools version yet, that conversion comes after the port instead.
- **Versions in between**: if the target is more than one version from the source (1.5 to 1.7), ask the user whether to add the versions in between too.

Read `versions/<version>.md`, next to this file, for each version after the source up to and including the target. They hold what that game version changed, and steps that apply only to it. A version without a file has no known specifics: rely on the compiler, the decompiler and `lore/` (`rg -n '<version>' lore/` in `rimworld-utils`). When the target is older than the source, read the files of the versions after the target instead: what they list as new is what the target lacks.

## 1. Baseline

- `OBJ_DIR=obj/agent scripts/build_all.sh` (every version in `About/About.xml` `<supportedVersions>`): each must have 0 errors, and 0 warnings before you start, except 1.7, whose known warnings `/fix-17-warnings` handles. Tell the user about any others before going on.
- `OBJ_DIR=obj/agent scripts/build_all.sh <target>` and keep the error list; it's your work list for steps 3-4.
- **Integration projects** (ones referencing another mod's assembly, usually from `.deps/refs`; see `docs/integrations.md`'s "Other mods' reference assemblies"): `CS0246` for that mod's namespace plus `MSB3245` mean `.deps/refs` has no assembly for it in a folder for the target. If the installed mod ships a folder for the target, run `scripts/generate_refs.sh` and `git add -f` its new DLL (don't commit). Otherwise the build uses the assembly from the target's `RimWorldFallbackVersion` folder, if `Common.props` sets one. A project with `SupportedRimWorldVersions` that lacks the target doesn't build on it at all; add the target to it if the other mod supports that version.
- An integrated mod's build for the target can change the IL of a method the integration transpiles. Load its source and target DLLs (`load_assembly` with a `contextAlias` for each) and diff each target method with `compare_symbols` `compareMode: "body"`. Look for changes to the instructions the transpiler matches.

## 2. Project files

- **`LoadFolders.xml`**: add a `<v<target>>` block mirroring the source's, with the source's version folders replaced by the target's (e.g. `<li>Common</li><li>1.7</li>`). Keep any `IfModActive` integration entries, with their paths pointing at the target's folders, including ones for mods whose integration builds against the fallback version. If a version-specific content folder (`1.6/Defs`, `1.6/Patches`, ...) holds tracked content, ask the user whether the target should share it (list the source's folder in the target's block too) or get its own copy.
- **`About/About.xml`**: add `<li><target></li>` to `<supportedVersions>`, following the list's existing order. `scripts/doc_check.sh` checks what an older target needs from `<modVersion>`.
- **GitHub workflows** (`.github/workflows/*.yml`): the shared `build_mod.yml` reads its versions from `<supportedVersions>`, so no change is needed. If they still pass a `rw_versions` list, delete it; the input is ignored.
- **Csproj conditions**: check every condition on `RimWorldVersion` (`rg -n RimWorldVersion Source -g '*.csproj'` and `Directory.Build.*`) for whether the target belongs in it.
- **DevTools test projects** (including integration test projects; see `devtools/project-setup.md`). They build tests for the DevTools versions the mod supports, and stay an empty assembly for every other version. If the target is a DevTools version:
    - Add it to the condition of the `ItemGroup` with the DevTools `ProjectReference`, e.g. `'$(RimWorldVersion)' == '1.6' Or '$(RimWorldVersion)' == '1.7'`. The reference needs `AdditionalProperties="RimWorldVersion=$(RimWorldVersion);OutDir=$([MSBuild]::NormalizeDirectory('$(MSBuildThisFileDirectory)..\..\$(RimWorldVersion)\Assemblies'))"`.
    - Exclude it from the condition of the `<Compile Remove="**/*.cs" />` group, e.g. `'$(RimWorldVersion)' != '1.6' And '$(RimWorldVersion)' != '1.7'`.
    - Update the csproj comments to match (no history narration).
- **`<Mod>.UnitTests`** (xunit): compare it with `.claude/skills/add-unit-tests/UnitTests.csproj.template`, whose package groups depend on the version.
- **`.vscode/build_config.sh`**: if it sets `RIMWORLD_VERSION` and the target is the scripts' default version (1.7), delete that line. Files listed in an `EXTRA_RW_<source>_FILES` array may need one for the target.
- **Game instance** (only for a target the tests run on): if `.savedatafolder/<target>/Config/ModsConfig.xml` doesn't exist, run `scripts/restore_config.sh <source>`, so that the source has its own config and not that of a killed test launch, copy `ModsConfig.xml` and `Prefs.xml` from `.savedatafolder/<source>/Config` (creating the folder), then set `ModsConfig.xml`'s `<version>` to the target game's version, the contents of `Version.txt` in its game folder (CLAUDE.md, "RimWorld game installation"); with another version's `<version>` the game resets the mod list on launch. `scripts/setup_savedata.sh <target>` creates a missing `Prefs.xml`.
- **Project docs**: update mentions of the supported versions, of which versions have tests, and of version-specific paths such as `.savedatafolder/1.6/Test.log` in the repo's own `CLAUDE.local.md` or `CLAUDE.md`.
- **Laboratory `VersionCheckDef`**: a mod with `<UseLaboratory>true</UseLaboratory>` needs a Laboratory release that supports the target; `versions/<target>.md` names it, or else `../ilyvion.Laboratory/CHANGELOG.md` does. Raise `majorVersion`/`minorVersion` in the mod's `ilyvion.Laboratory.VersionCheckDef` (usually `Common/Defs/VersionCheck.xml`) to it if they're lower. If the mod has none, create one in a `Defs` folder that every version loads:

    ```xml
    <?xml version="1.0" encoding="utf-8"?>
    <Defs>
        <ilyvion.Laboratory.VersionCheckDef>
            <defName>ModName_VersionCheck</defName>
            <modName>Mod Name</modName>
            <majorVersion>0</majorVersion>
            <minorVersion>25</minorVersion>
        </ilyvion.Laboratory.VersionCheckDef>
    </Defs>
    ```
- **`CHANGELOG.md`**: `scripts/changelog_add.sh Added 'Support for RimWorld <target>.'`. If the required Laboratory version was raised, also `scripts/changelog_add.sh Dependencies "ilyvion's Laboratory: v<version>"`, which also adds the note that the release requires the update. Then run `scripts/steam_changelog_check.sh`.

## 3. Code: version conditions

Use `#if v1_7_OR_GREATER` (with the target's number, and `#else` for the older path) for differences that will hold for later versions. Use the exact `#if v1_7` only for things tied to that one game or Harmony build that a later version may change again. Put a one-line comment on each version-specific branch stating what is different on that version. Prefer a small helper with the `#if` inside (one place) over `#if` blocks scattered across call sites.

Fix compile errors first (they're listed by the step-1 build of the target), then go through the runtime differences: those listed in the version files, and those below. Most of them compile fine and fail only in the game.

- **Removed or changed game APIs**: look the member up in the target's and the source's decompiler contexts (see "Investigating with the decompiler").
- **Patch parameter names**: Harmony binds patch method parameters to the target's parameters by name, so a target whose parameters were renamed breaks the patch at patch time even when the types match. Rename the patch's parameters to match under `#if`.
- **A patch whose target is no longer called on the new version**: add `private static bool Prepare() => false;` under the version condition (Harmony then skips it) and capture the behaviour elsewhere; don't leave a dead patch applied.
- **Defs and XML patches**: check that each def, field and XPath that the mod's XML refers to exists in the target's `Data` folder. The build doesn't check XML.
- **Warnings**: fix every warning, on every version, except the 1.7-only ones that `versions/1.7.md` says to leave alone.

An unrelated bug that the work exposes doesn't belong in this port: report it to the user rather than fixing it as part of this.

### Investigating with the decompiler

Use the `decompiler-mcp` skill. `Assembly-CSharp` is registered for each version as `rw<version without the dot>` (`rw15`, `rw17`). Check for other aliases with `list_contexts` (`includeRegistered: true` and a `filter`); if one is missing, load the assembly from the game's folder (CLAUDE.md, "RimWorld game installation"), and ask the user about anything else rather than searching for the DLLs.

- List the patch targets with `rg -n '\[HarmonyPatch|TargetMethods?\b|AccessTools\.Method' Source`, then `compare_symbols` each declaring type, source against target. A type result of `leftExists: false, rightExists: false` means the namespace is wrong (e.g. `FloatMenuUtility` is in `RimWorld`, not `Verse`); find it with `search_members`.
- For every game or BCL method the mod patches, confirm that it still exists with the same signature and parameter names, and check its callers (`find_callers`) to confirm it's still on the path the mod expects.
- A type-level `compare_symbols` only diffs member signatures. For every transpiler target, also run `compareMode: "body"` on the method.
- `compare_contexts` with `namespaceFilter` (e.g. `"Verse"`) lists changed types. It can fail with `An item with the same key has already been added`; fall back to per-type `compare_symbols`.

## 4. Tests

- Tests whose expectations legitimately differ on the target get `#if ... #else ... #endif` around the whole test or the differing expectation, with a one-line comment saying why.
- Add a regression test, under the same version condition as the code, for each runtime difference you fixed in step 3 (e.g. a re-targeted patch that now runs), and for whatever the version files ask for. If it can run without the game and the mod has a `<Mod>.UnitTests` project, it goes there. Otherwise it's a DevTools test (`MainMenu`, or `Playing` when it needs a map; put it in the fixture that already covers that patch) that calls the real code path, with `[ErrorsAllowed(...)]` for expected log output.
- If the target isn't a DevTools version, in-game behaviour on it can't be tested automatically beyond a smoke run (step 5). List what the user should check in the game instead.
- Shared test helpers with per-version bodies go in the test project root.

## 5. Verify

1. `OBJ_DIR=obj/agent scripts/build_all.sh --format` (every version in `<supportedVersions>`, now including the target). Every version: 0 errors and 0 warnings, apart from the 1.7 warnings step 3 leaves alone.
2. If the mod has a `<Mod>.UnitTests` project: `OBJ_DIR=obj/agent scripts/run_unit_tests.sh`, which covers every supported version.
3. If the mod has DevTools tests, run them in the game. For this skill, these runs replace CLAUDE.md's rule to run in-game tests on 1.7 only:
    - **On the target**, if it's a DevTools version: the whole suite once, unfiltered (`scripts/run_tests.sh <target>`). The port changes what every test runs on, so all of them cover it. Use `--filter` for the runs while fixing failures.
    - **On each other DevTools version the mod supports**: only the fixtures that cover shared code you changed, or that you added or changed tests in (`scripts/run_tests.sh --filter 'class == FooTests || class == BarTests' <version>`). A test inside an `#if` for the target doesn't exist there, and a filter that matches no test exits with code 2. Skip the run if nothing that compiles for that version changed.
    - Every test must pass. Fix a failure the port causes; report one that the source version has too.
4. If the mod supports versions before 1.6: `scripts/smoke.sh` for the target if it is one of them, and for each other one whose code or files changed (`docs/running-tests.md`, "Smoke runs on 1.3 to 1.5"). It checks that the mod loads and a map runs without errors.
5. Summarize for the user:
    - project-file changes, and each version-specific code branch and why
    - tests added, and the result of each test and smoke run, per version
    - what to confirm in the game
    - anything left for them, such as shared-tooling issues, integrations built against another mod's assembly for an older version, and `.deps/refs` DLLs you force-added
    - for 1.7, the number of warnings left alone, and that `/fix-17-warnings` fixes them (agents can't start that skill)
    - differences between the versions that would affect other mods too and that `versions/<target>.md` lacks; offer to add them there

    Leave the commit to the user.
