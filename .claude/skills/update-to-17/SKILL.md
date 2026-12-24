---
name: update-to-17
disable-model-invocation: true
description: "Add RimWorld 1.7 support to a mod project that already builds for 1.6 with the shared rimworld-utils tooling: load folders, csproj conditions, test project, #if v1_7 code paths for CoreCLR/Waylith/HarmonyMod differences, and verification by building every supported version. Use when asked to add 1.7 support, port/convert/migrate a mod to RimWorld 1.7, or make a mod work on 1.7."
---

# Adding RimWorld 1.7 support to a mod

1.7 keeps 1.6 support: everything 1.7-specific goes behind a version condition, and both versions must still build and pass. Ask the user (AskUserQuestion) whenever something is unclear; don't guess. Do not commit unless told to.

**Reference port:** DebugAssistance (`../DebugAssistance`), commits `2a11fd4..ab5311f` (`git -C ../DebugAssistance log -p 66cd417..ab5311f`). Most of that diff is DebugAssistance's own error-capture code; the general lessons from it are distilled below. Look at it for the shape of `#if` branches, not for code to copy.

## What 1.7 is

- The game runs on **CoreCLR (.NET 10)**, not Mono. Mods compile as `net10.0`.
- The engine is **Waylith**, not Unity. `UnityEngine` types (`Rect`, `Vector3`, `GUI`, ...) still exist, as stand-ins in the `UnityStubs` assembly. The game's host executable is the `RimWorld` assembly, game code is still `Assembly-CSharp`, and engine code is in `Waylith*` assemblies.
- Harmony is Harmony 3 (mods compile against the newest `Lib.Harmony 3.0.x`, prereleases included), whose internals differ from 1.6's Harmony 2.

## What the shared tooling already does

`Common.props` handles 1.7 when `RimWorldVersion` is `1.7` (its default): `net10.0`, the `v1_7;v1_7_OR_GREATER;v1_6_OR_GREATER;...` defines, `CopyLocalLockFileAssemblies`, `ProduceReferenceAssembly` off (so test projects can publicize, and see types ILRepacked into, the projects they reference), `Krafs.Rimworld.Ref 1.7.*-*` and `Lib.Harmony 3.0.*-*` (no `PolySharp` on 1.7). `scripts/build.sh 1.7`, `gabs-launch.sh` (`rimworldVersion` launch input) and DevTools all support 1.7. A `Reference` HintPath through a `1.7` folder that doesn't exist (another mod with no 1.7 build) resolves from the `1.6` folder instead (`RimWorldFallbackVersion`, `Common.targets`), and the build logs `<Name>: no RimWorld 1.7 build, using 1.6 (...)`. Don't re-implement any of this in the mod; if something there is missing or wrong, tell the user, since it's shared across every mod.

## 1. Baseline

- `OBJ_DIR=obj/agent scripts/build_all.sh --rebuild` (every version in `About/About.xml` `<supportedVersions>`): each must be 0 warnings, 0 errors before you start.
- `OBJ_DIR=obj/agent scripts/build_all.sh 1.7` and keep the error list; it's your work list for steps 3-4.
- **Integration projects** (ones referencing another mod's assembly, usually from `.deps/refs`; see `integrations.md`'s "Other mods' reference assemblies"): `CS0246` for that mod's namespace plus `MSB3245` mean `.deps/refs` has no assembly for it in a `1.7` or `1.6` folder. If the installed mod ships a `1.7` folder, run `scripts/generate_refs.sh` and `git add -f` its new 1.7 DLL (don't commit). Otherwise the fallback uses its 1.6 assembly. A project with `SupportedRimWorldVersions` that lacks `1.7` doesn't build on 1.7 at all; add `1.7` to it.
- An integrated mod's 1.7 build can change the IL of a method the integration transpiles. Load its 1.6 and 1.7 DLLs (`load_assembly` with `contextAlias`, e.g. `dti16`/`dti17`) and diff each target with `compare_symbols` `compareMode: "body"`. Changed Unity-stub calls (e.g. `Rect` getters) decompile noisily; look for changes to the instructions the transpiler matches.

## 2. Project files

- **`LoadFolders.xml`**: add a `<v1.7>` block mirroring `<v1.6>` with `1.6` replaced by `1.7` (e.g. `<li>Common</li><li>1.7</li>`). Keep any `IfModActive` integration entries, with their paths pointing at the `1.7` folders, including ones for mods without a 1.7 build (the fallback builds their integration against 1.6, which is what the game loads for them on 1.7). If a version-specific content folder (`1.6/Defs`, `1.6/Patches`, ...) holds tracked content, ask the user whether 1.7 should share it (list the `1.6` folder in the `v1.7` block) or get its own copy.
- **`About/About.xml`**: add `<li>1.7</li>` to `<supportedVersions>` next to `1.6`, following the list's existing order (first in a newest-first list).
- **GitHub workflows** (`.github/workflows/*.yml`): the shared `build_mod.yml` reads its versions from `<supportedVersions>`, so no change is needed. If they still pass a `rw_versions` list, delete it; the input is ignored.
- **Mod csproj**: NuGet packages that back-port BCL types to net48 (e.g. `System.Memory`) are part of .NET 10 and conflict with it; give them `Condition="'$(RimWorldVersion)' != '1.7'"`. Keep any comment on them accurate. Other packages (e.g. `Newtonsoft.Json`) stay.
- **Test projects** (every one that uses DevTools, including integration test projects; see `devtools/project-setup.md`). DevTools supports only 1.6 and 1.7, so the test project builds tests for exactly those two versions and stays an empty assembly for every other one:
    - The DevTools `ProjectReference`'s `ItemGroup` condition becomes `'$(RimWorldVersion)' == '1.6' Or '$(RimWorldVersion)' == '1.7'`, and the reference gets `AdditionalProperties="RimWorldVersion=$(RimWorldVersion);OutDir=$(MSBuildThisFileDirectory)..\..\$(RimWorldVersion)\Assemblies\"`.
    - Keep the `<Compile Remove="**/*.cs" />` group and the `CS0436` `NoWarn` group; pre-1.6 builds need them. Change their conditions from `'$(RimWorldVersion)' != '1.6'` to `'$(RimWorldVersion)' != '1.6' And '$(RimWorldVersion)' != '1.7'`.
    - Remove any `Lib.Harmony.Ref` `ExcludeAssets="all"` reference; DevTools keeps its Harmony reference private.
    - Update the csproj comments to match (no history narration).
- **`.vscode/build_config.sh`**: if it sets `RIMWORLD_VERSION`, delete that line, so `scripts/build.sh` and `gabs-launch.sh` default to 1.7.
- **1.7 game instance**: if `.savedatafolder/1.7/Config/ModsConfig.xml` doesn't exist, copy everything in `.savedatafolder/1.6` into `.savedatafolder/1.7` (creating it if needed), then set `.savedatafolder/1.7/Config/ModsConfig.xml`'s `<version>` to the installed game's version (the contents of `Version.txt` in the game root, e.g. `1.7.4981 rev136`); with a 1.6 `<version>` the game resets the mod list on launch.
- **Project docs**: update mentions of the supported versions, of tests existing only on 1.6, and of `1.6`-specific paths such as `.savedatafolder/1.6/Test.log` in the repo's own `CLAUDE.md`. `gabs-launch.sh` and `run_tests.sh` run `RIMWORLD_VERSION` from `.vscode/build_config.sh` (default 1.7) unless given another version.
- **Laboratory `VersionCheckDef`**: a mod with `<UseLaboratory>true</UseLaboratory>` needs ilyvion's Laboratory 0.25 or newer, the first release with 1.7 support. Set `majorVersion`/`minorVersion` in its `ilyvion.Laboratory.VersionCheckDef` (usually `Common/Defs/VersionCheck.xml`) to `0`/`25` if they're lower. If the mod has none, create one in a `Defs` folder that every version loads:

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
- **`CHANGELOG.md`**: under `## [Unreleased]`, add `- Support for RimWorld 1.7.` to its `### Added` section (create it if missing). If the mod uses Laboratory, put a `### Dependencies` section above it, naming v0.25.1 (0.25.0 shipped without its `1.7` folder), as in DebugAssistance's `0.4.0`:

    ```markdown
    ### Dependencies

    - ilyvion's Laboratory: v0.25.1

    > [!IMPORTANT]  
    > This release requires an update to ilyvion's Laboratory!
    ```

## 3. Code: version conditions

Use `#if v1_7_OR_GREATER` (with `#else` for the 1.6 path) for runtime/engine differences, which will hold for later versions. Use `#if v1_7` (exact) only for things tied to this specific HarmonyMod/game build that a later version may change again. Put a one-line comment on each 1.7 branch stating what is different on 1.7. Prefer a small helper with the `#if` inside (one place) over `#if` blocks scattered across call sites.

Fix compile errors first (they're listed by the step-1 1.7 build), then go through the runtime differences below: most of them compile fine and fail only in the game.

### Compile-time differences

- **Reflection.Emit save**: `AppDomain.DefineDynamicAssembly(..., AssemblyBuilderAccess.Save/RunAndSave, dir)` and `DefineDynamicModule(name, fileName)` don't exist. On 1.7 use `new PersistedAssemblyBuilder(assemblyName, typeof(object).Assembly)`, `DefineDynamicModule(name)`, and `Save(fullPath)` (a full path, not a file name).
- **Removed or changed game/engine APIs**: look the member up in the `rw17` context (game) or `unitystubs17`/`waylith17` (engine) and compare with `rw16` (see "Investigating with the decompiler").
- **Warnings that appear only because of the switch to 1.7** (new analyzer warnings on net10.0, obsoletions, ...): leave them alone for now and only report how many there are; they'll be addressed once 1.7 is officially released. Warnings on any other version, and warnings in code you added for 1.7, are still yours to fix.

### Runtime differences (compile fine, break in game)

- **Patch parameter names**: Harmony binds patch method parameters to the target's parameters by name, so a target whose parameters were renamed on 1.7 breaks the patch at patch time even when the types match. Rename the patch's parameters to match under `#if`.
- **Inlining**: the CoreCLR JIT inlines small non-virtual methods (public or private) into their callers, so a patch on such a method can silently never run. Patch a virtual or larger entry point instead where one exists. `Assembly-CSharp` is plain IL, not ReadyToRun, and Harmony 3 marks each method it patches as not inlinable, so only callers JIT-compiled before the patch keep an inlined copy; for a patch applied from the `Mod` constructor that's mostly game startup code. List every patch on a small method for the user to confirm in game, and add a 1.7 test (step 4) that calls a vanilla *caller* of the patched method, not the method itself.
- **A patch whose target is no longer called on 1.7**: add `private static bool Prepare() => false;` under `#if v1_7_OR_GREATER` (Harmony then skips it) and capture the behaviour elsewhere; don't leave a dead patch applied.
- **Assembly names**: code that looks up assemblies by name needs the 1.7 names: `UnityEngine*` types are in `UnityStubs`, not `UnityEngine.CoreModule`; the engine is `Waylith*`. `mscorlib` is `System.Private.CoreLib`.
- **Stricter type loading**: CoreCLR rejects invalid types at `Assembly.GetTypes()` time that Mono loaded, so code scanning a broken assembly sees fewer types.
- **Optional, not required**: net10.0 offers `System.Threading.Lock` for `lock` objects (`#if v1_7_OR_GREATER private readonly Lock _lock = new(); #else private readonly object _lock = new(); #endif`). Only use it where you're touching that code anyway.

Things that are **not** 1.7-specific don't belong in this port: if the reference port or your work exposes an unrelated bug, report it to the user rather than fixing it as part of this.

### Investigating with the decompiler

Use the `decompiler-mcp` skill. Registered aliases (check with `list_contexts`; if one is missing, load the 1.6 assemblies from `Game Assemblies/1.6/` in `rimworld-utils` and the 1.7 ones from the game root (see CLAUDE.md's "RimWorld game installation"), and ask the user about anything else rather than searching for the DLLs): `rw16`/`rw17` (Assembly-CSharp), `unitystubs17`, `waylith17`, `corelib17` (System.Private.CoreLib), `harmony3rc2` (Lib.Harmony 3.0.0-rc.2 from the NuGet cache). `compare_contexts` with `namespaceFilter` (e.g. `rw16` vs `rw17`, `namespaceFilter: "Verse"`) lists changed types; `compare_symbols` diffs one member. For every game/BCL method the mod patches, confirm it still exists on 1.7 with the same signature and parameter names, and check its callers (`find_callers`) to confirm it's still on the path the mod expects.

- List the targets with `grep` for `[HarmonyPatch`, `TargetMethod`, `TargetMethods` and `AccessTools.Method` in the mod's sources, then `compare_symbols` each declaring type (`rw16` vs `rw17`). A type result of `leftExists: false, rightExists: false` means the namespace is wrong (e.g. `FloatMenuUtility` is in `RimWorld`, not `Verse`); find it with `search_members`.
- A type-level `compare_symbols` only diffs member signatures. For every transpiler target, also run `compareMode: "body"` on the method.
- `compare_contexts` can fail with `An item with the same key has already been added` (e.g. `namespaceFilter: "Verse"`, or `deep: true`); fall back to per-type `compare_symbols`.

## 4. Tests

- A `<Mod>.UnitTests` project (xunit) runs its tests on every supported version. For 1.7 it needs the packages in the `'$(RimWorldVersion)' == '1.7'` group of `.claude/skills/add-unit-tests/UnitTests.csproj.template`; check that it has them, then run `OBJ_DIR=obj/agent scripts/run_unit_tests.sh`.
- Tests whose expectations legitimately differ on 1.7 get `#if v1_7_OR_GREATER ... #else ... #endif` around the whole test or the differing expectation, with a one-line comment saying why (e.g. a type count that drops because CoreCLR rejects a broken fixture type).
- Add a regression test, under `#if v1_7_OR_GREATER`, for each runtime difference you fixed in step 3 (e.g. a re-targeted patch that now runs) and for each patch on a small method (through a vanilla caller). These need the real game, so they're DevTools tests (`MainMenu`, or `Playing` when they need a map; put them in the fixture that already covers that patch) that call the real code path, with `[ErrorsAllowed(...)]` for expected log output.
- Shared test helpers with per-version bodies go in the test project root.

## 5. Verify

- `csharpier format` the changed sources.
- `OBJ_DIR=obj/agent scripts/build_all.sh` (every version in `About.xml` `<supportedVersions>`, now including 1.7). `touch` changed `.cs` files before rebuilding so warnings reappear. Every version: 0 errors. Every version except 1.7: 0 warnings. 1.7: only the warnings step 3 says to leave alone.
- Summarize for the user: project-file changes, each 1.7 code branch and why, tests added, the number of 1.7-only warnings left alone (just the count), patches to confirm in game, and anything left for them (e.g. shared-tooling issues, integrations built against another mod's 1.6 assembly). Also list the `.deps/refs` DLLs you force-added. Leave running the game and the tests, and the commit, to the user.
