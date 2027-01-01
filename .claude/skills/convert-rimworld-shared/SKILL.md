---
name: convert-rimworld-shared
description: Convert a RimWorld mod project (in any current state) to use the shared rimworld-utils build tooling
---

# Convert RimWorld mod project to shared tooling

Migrate the RimWorld mod project in the current working directory so it is fully integrated
with the user's shared `rimworld-utils` build tooling, but adapted to
whatever state _this_ project is currently in. Inspect first, then adapt.

When finished: `scripts/build.sh` must produce a working mod build, and the "Rimworld Mod
Project" launch configuration in VS Code must be able to launch the game against it.

## 0. Orient yourself

- Confirm this is a git repo with a RimWorld mod layout (`About/About.xml`, `Source/*.csproj`,
  `Directory.Build.props`, per-version folders like `1.4/`, `1.5/`, `1.6/`, `1.7/`, etc).
- Confirm the sibling repos exist at `../rimworld-utils` and `../ilyvion.Laboratory` (relative
  to this repo's root — these are known fixed sibling locations per this project family's
  CLAUDE.md, not something to go searching for). If `../rimworld-utils` is missing, stop and
  ask the user — it is the source of truth this whole migration depends on.
- Read `../rimworld-utils/CLAUDE.shared.md` for the shared conventions, and `../rimworld-utils/README.md`
  for the files a converted mod consists of. Prefer what they say over this skill where they
  conflict, and offer to fix the skill.
- Look at 1-2 sibling mods already on the shared tooling for a living reference of the current
  target shape (e.g. check `../colony-manager-redux` or any other sibling with a
  `scripts -> ../rimworld-utils/scripts` symlink). `git log --oneline -5` in
  `../rimworld-utils` also shows how recently the shared tooling changed.
- Check `git status` in this repo before touching anything — stash or otherwise account for
  any uncommitted work first, per standard git safety practice.

## 1. Inventory the current project

Determine, from the current `.csproj`/`Directory.Build.props`/source files:

- **Mod name** — matches the solution's file name (`.slnx` or `.sln`) and the main `AssemblyName`.
- **Supported RimWorld versions** — look for per-version folders (`1.3/`, `1.4/`, `1.5/`,
  `1.6/`, `1.7/`, ...) and/or `Krafs.Rimworld.Ref` version conditions in the `.csproj`(s).
- **Sub-projects** — a main project plus any interop/integration projects (e.g.
  `<ModName>.SomeOtherMod`). An integration builds into
  `Integrations/SomeOtherMod/<version>/Assemblies`; one that builds anywhere else (e.g.
  `<version>_SomeOtherMod/Assemblies`) gets moved there in step 3a.
- **Whether it uses `ilyvion.Laboratory`** — search the source for `ilyvion.Laboratory` usages
  (types like `CachedValue`, `Coroutine`, `Boxed<T>`, etc.) or an existing `ProjectReference`
  to `ilyvion.Laboratory.csproj`.
- **Whether it uses `TaggedUnions`** — search for a `ProjectReference` to `TaggedUnions.csproj`
  or generated union usage.
- **Extra files the build must ship** — anything beyond `About/`, `Common/`, `LICENSE`,
  `README.md`, `CHANGELOG.md`, `LoadFolders.xml` and the per-version folders named in
  `About/About.xml`'s `<supportedVersions>` that currently gets copied by a bespoke build
  script (other license files, an `Integrations/` folder, `Defs/`/`Textures/` at the repo root,
  etc). Check any existing
  `.vscode/build.sh`/`.ps1` or `.github/workflows/*.yml` for what it currently ships.
- **References to other Workshop mods' assemblies** — a `Reference` whose `HintPath` goes
  through `$(RimWorldSteamWorkshopFolderPath)` or a `.deps/` folder means the project needs the
  `.deps` tooling (step 2a).
- **Existing GitHub Actions setup** — note anything project-specific in the current
  workflows so it isn't lost. In particular, a hard-coded Steam Workshop `itemid:` in
  `release.yml` must end up in `About/PublishedFileId.txt` (step 6), and any unusual build
  step must move into a build hook (step 6).

## 2. Symlink the shared files

For each link in the first table of `../rimworld-utils/README.md`, "What a mod consists of", if
the destination is not already a correct relative symlink to the matching file in
`rimworld-utils`, delete whatever is there (after confirming it holds nothing project-specific
worth preserving — diff it first) and create the symlink.

Name the workspace link after the repo's existing `.code-workspace` file if it has one.

`scripts` holds every shared script (build, test, release and `.deps` refs scripts); run them from the repo root as `scripts/<name>.sh`.

Use `ln -sf` (`ln -sfn` for the `scripts` and `.claude/skills` directory links) with the relative path exactly as in the table (don't use absolute paths). Delete now
build-tooling-obsolete files that these replace if present, e.g. `.vscode/build.ps1`,
`.vscode/buildAll.ps1`, `.vscode/packages.config`, any old hand-written `.vscode/tasks.json`
or `.vscode/launch.json` content, the workflow `build.yml` (superseded by the reusable
`build_mod.yml` called from `ci.yml`/`release.yml` directly), a root-level `build.sh`, and
per-script links into `rimworld-utils` that `scripts` replaces (`bump_version.sh`,
`unreleased_changelog.sh`, `.vscode/*.sh`, `.deps/*.sh`).

If the project has its own project-specific `CLAUDE.md`, rename it to `CLAUDE.local.md` before
creating the link, and remove what the shared one already says.

If `.claude/` already holds project-specific skills, ask the user how to combine them with the
shared `.claude/skills` symlink rather than deleting them.

Leave `.vscode/settings.json` alone if present; create it with `{"xml.format.maxLineWidth": 0}`
if missing.

### 2a. `.deps` (only for projects referencing other Workshop mods' assemblies)

`Common.props` defaults `RimWorldSteamWorkshopFolderPath` to `..\..\.deps\refs`, where
`.deps/refs/<workshop id>/...` holds reference assemblies generated from the real mods, and is
committed so CI can build. Set it up as:

```
.deps/.gitignore            (copy of ../rimworld-utils/.deps/.gitignore; ignores originals/)
.deps/originals_config.sh   (from ../rimworld-utils/.deps/originals_config.example.sh)
.deps/README.md             (from ../rimworld-utils/.deps/README.example.md)
```

List the referenced Workshop IDs in `ORIGINALS` in `.deps/originals_config.sh`, then run
`scripts/link_originals.sh --yes` from the repo root, which adds the symlinks, brings `.deps/README.md`'s
ID list in sync and runs `scripts/generate_refs.sh` if a symlink changed. Delete older per-project scripts this replaces
(`update_originals.*`, `generate_refs.ps1`, `backups/`). Existing committed `refs/`
content can stay if the regenerated output matches.

### 2b. `.savedatafolder`

`launch.json` and `build.sh` use one save data folder per RimWorld version,
`.savedatafolder/<version>/`. If the project has a flat `.savedatafolder/Config` layout, move
it into `.savedatafolder/<latest supported version>/` (ask the user which version it belongs to
if unclear). Then run `scripts/setup_savedata.sh`, which creates the folder's `.gitignore` and
each supported version's `Prefs.xml` where they are missing.

The repo's root `.gitignore` should cover at least `/Source/*/obj` and `/**/Assemblies`.

## 3. `.vscode/build_config.sh`

Create or rewrite this as a plain (non-symlinked, project-specific) file:

```bash
MOD_NAME="<ModName>"
EXTRA_FILES=(
    "<any extra license files>"
    "Integrations"   # only if this project has integrations (step 3a)
)
# Only add these if the mod ships version-specific files outside its version folders:
EXTRA_RW_1_6_FILES=(...)
EXTRA_RW_1_5_FILES=(...)
```

`MOD_NAME` must match the solution's name. If that is a `.sln`, convert it with
`dotnet sln <ModName>.sln migrate`, and delete the `.sln`. Only include `EXTRA_*` arrays this project actually
needs. `../rimworld-utils/build_config.example.sh` describes every variable. A named file that
doesn't exist gives a warning, not an error.

For live game sessions by agents, run `scripts/gabs_entry.py --apply`, which adds the mod to
GABS's config. If the mod has no DevTools tests, or needs another ID than its folder's name, first
create `.vscode/gabs.json` as the top of that script describes.

### 3a. Integrations

Every integration with another mod lives under `Integrations/<OtherMod>/`, where `<OtherMod>`
is the integration sub-project's name suffix (`<ModName>.<OtherMod>`):

- `Integrations/<OtherMod>/<version>/Assemblies` — the integration project's build output
  (`OutputPath` in step 5).
- `Integrations/<OtherMod>/Common` and `Integrations/<OtherMod>/<version>` — any Defs,
  Patches, Languages, Textures etc. that only load alongside that mod.
- `LoadFolders.xml` loads them per version, behind the integrated mod's packageId:

  ```xml
  <v1.6>
      <li>Common</li>
      <li>1.6</li>
      <li IfModActive="other.packageid">Integrations/OtherMod/Common</li>
      <li IfModActive="other.packageid">Integrations/OtherMod/1.6</li>
  </v1.6>
  ```

  List `Integrations/<OtherMod>/Common` only if it exists.
- `.vscode/build_config.sh`'s `EXTRA_FILES` and the workflows' `extra_files` (step 6) list
  `Integrations`, which ships every integration for every version.

Move an integration found anywhere else into this layout. For a `<version>_<OtherMod>/`
folder (or a similar per-version folder): `git mv` any tracked content into
`Integrations/<OtherMod>/<version>/`, delete the remaining untracked build output, and rewrite
its `LoadFolders.xml` entries. Drop any `EXTRA_*`/`extra_files` entries that shipped the old
folders.

## 4. `Directory.Build.props` / `Directory.Build.targets`

Rewrite `Directory.Build.props` to just:

```xml
<Project>
    <PropertyGroup>
        <UseLaboratory>true</UseLaboratory>   <!-- only if step 1 found Laboratory usage -->
        <UseTaggedUnions>true</UseTaggedUnions>   <!-- only if step 1 found TaggedUnions usage -->
    </PropertyGroup>
    <Import Project="../rimworld-utils/Common.props" />
    <PropertyGroup>
        <VersionPrefix>{existing version}</VersionPrefix>
    </PropertyGroup>
</Project>
```

Preserve the existing `VersionPrefix` value and any other genuinely project-specific
properties that aren't already set by `Common.props` (check `../rimworld-utils/Common.props`
for what it already covers — target framework, nullable, analyzers, Harmony/Krafs.Rimworld.Ref
package references per `RimWorldVersion`, output path, debug/optimize settings, etc — don't
duplicate any of it).

With `UseLaboratory`, the mod also needs a `VersionCheckDef` in `Common/Defs/VersionCheck.xml`
that names the Laboratory version it needs; the build warns (`LAB0002`) without one. Copy the
form of a sibling mod's.

Create `Directory.Build.targets` if missing:

```xml
<Project>
    <Import Project="../rimworld-utils/Common.targets" />
</Project>
```

## 5. Strip each `.csproj`

For every `.csproj` under `Source/`, remove everything now supplied by `Common.props`/
`Common.targets` (target framework, langversion, nullable, analyzer settings, the
`RimWorldVersion`-conditioned `Choose`/`Lib.Harmony`/`Krafs.Rimworld.Ref` blocks, the
`ilyvion.Laboratory` `ProjectReference` if `UseLaboratory` is now set globally, debug/release
`PropertyGroup`s, `AppendTargetFrameworkToOutputPath`, `ProjectDependenciesBasePath`/
`RimWorldSteamWorkshopFolderPath` defaults). What should remain per project is generally just:

```xml
<Project Sdk="Microsoft.NET.Sdk">
    <PropertyGroup>
        <RootNamespace>...</RootNamespace>
        <AssemblyName>...</AssemblyName>
        <!-- any genuinely project-specific NoWarn etc -->
    </PropertyGroup>

    <!-- only for an integration sub-project (step 3a): -->
    <PropertyGroup>
        <OutputPath>../../Integrations/<OtherMod>/$(RimWorldVersion)/Assemblies</OutputPath>
    </PropertyGroup>

    <!-- only for a sub-project that exists for some supported versions but not all;
         Common.targets skips building it for any other version: -->
    <PropertyGroup>
        <SupportedRimWorldVersions>1.5;1.6</SupportedRimWorldVersions>
    </PropertyGroup>

    <!-- only for a sub-project referencing the main project and/or another mod's assembly: -->
    <ItemGroup>
        <ProjectReference Include="..\<MainProject>\<MainProject>.csproj">
            <CopyLocal>False</CopyLocal>
            <Private>false</Private>
        </ProjectReference>
        <Reference Include="...">
            <HintPath>$(RimWorldSteamWorkshopFolderPath)\...</HintPath>
            <CopyLocal>False</CopyLocal>
            <Private>false</Private>
        </Reference>
    </ItemGroup>
</Project>
```

Delete each project's own `globalusings.cs` — `Common.props` links in
`../rimworld-utils/globalusings.cs` (covers `System.Collections`, `System.Globalization`,
`System.Reflection`, `System.Runtime.CompilerServices`, `HarmonyLib`, `RimWorld`,
`UnityEngine`, `Verse`, plus `ilyvion.Laboratory`/`Coroutine` when `USE_LABORATORY` is defined)
automatically for every project. If a project's old `globalusings.cs` had extra
project-specific global usings beyond that set, keep just those in a trimmed-down file rather
than deleting it outright.

Also delete a project's own `GlobalSuppressions.cs` if it's now redundant with the shared one
`Common.props` links in — only if it has no project-specific suppressions of its own.

## 6. GitHub Actions

Rewrite the workflows `ci.yml` and `release.yml` to call the reusable
workflows in `ilyvion/rimworld-utils`, using the mod name and extra/license files determined in
step 1. Match this shape (adjust extra_files/license_files to what this project actually needs
— the top of `../rimworld-utils/.github/workflows/build_mod.yml` and `release_mod.yml` has all
inputs). Also add the `steam-description.yml` and `withdraw-release.yml` that
`../rimworld-utils/scripts/new_mod.sh` writes.

The workflows read the RimWorld versions to build and ship from `About/About.xml`'s
`<supportedVersions>`. Don't pass `rw_versions`; it is deprecated and makes the workflows emit a
warning. `build_mod.yml` builds `<mod_name>.slnx` on Ubuntu (not Windows) with the .NET SDK it
sets up, and uploads only the version folders, the fixed files listed in step 1, `extra_files`
and `license_files`.

`ci.yml`:

```yaml
name: Continuous Integration

on:
  push:
    branches:
      - main
    paths-ignore:
      - "README.md"
      - "CHANGELOG.md"
      - ".gitignore"
    tags-ignore:
      - "v*"
  pull_request:
    paths-ignore:
      - README.md
      - "CHANGELOG.md"
      - ".gitignore"

jobs:
  build:
    uses: ilyvion/rimworld-utils/.github/workflows/build_mod.yml@main
    with:
      mod_name: "<ModName>"
      artifact_suffix: ${{ github.sha }}
      extra_files: |-
        <one per line, omit if none>
      license_files: |-
        <one per line, omit to use the LICENSE-only default>
```

`release.yml`:

```yaml
name: Release

on:
  push:
    tags:
      - "v*"

jobs:
  build:
    uses: ilyvion/rimworld-utils/.github/workflows/build_mod.yml@main
    with:
      mod_name: "<ModName>"
      extra_files: |-
        <one per line, omit if none>
      license_files: |-
        <one per line, omit to use the LICENSE-only default>
      artifact_suffix: Release

  release:
    permissions:
      contents: write
    needs: build
    uses: ilyvion/rimworld-utils/.github/workflows/release_mod.yml@main
    secrets: inherit
    with:
      artifact_name: ${{ needs.build.outputs.artifact_name }}
      mod_name: "<ModName>"
```

Delete the old workflow `build.yml` if present (superseded).

`release_mod.yml` creates the GitHub release, then uploads to the Steam Workshop and updates the
Workshop item's version tags and description. It needs:

- `About/PublishedFileId.txt` holding the Workshop item ID. Without it the Steam upload is
  skipped. If the old `release.yml` hard-coded an `itemid:`, write that ID to this file. If the
  old workflow had its Steam upload commented out or absent, ask the user whether to pass
  `upload_to_steam: false` instead.
- `SteamDescription.txt` at the repo root with the Workshop description (Steam BBCode). It
  warns when the file is missing, and pushes it to the Workshop whenever it changed since the
  previous release tag. If the project has none, tell the user rather than inventing one.
- A `CHANGELOG.md` with an entry for the released version (it is read from the build artifact).

`build_mod.yml` checks out `ilyvion.Laboratory` itself wherever a project built in the
solution configuration compiles with `UseLaboratory`, so it needs no hook. Any other sibling
project dependency referenced via `ProjectDependenciesBasePath` (e.g.
`..\..\..\RealisticOrbitalTrade\...` in a `.csproj`) needs
`.github/build_hooks/<name>/action.yml`, with the name `post_checkout_hook`, so CI checks it out next to this repo, where
`ProjectDependenciesBasePath` expects it:

```yaml
runs:
  using: "composite"
  steps:
    - name: Checkout Realistic Orbital Trade Repository
      uses: actions/checkout@v7
      with:
        repository: "ilyvion/realistic-orbital-trade"
        path: "RealisticOrbitalTrade"

    - name: Move to parent, where it's expected
      shell: bash
      run: mv RealisticOrbitalTrade ..
```

Add one `actions/checkout` + `mv` per sibling dependency this project actually references —
don't add checkouts for dependencies this project doesn't use, even if you see them in another
sibling mod's hook while cross-referencing. Use the latest major version of `actions/checkout`
(and any other action a hook uses) that runs on a currently supported Node.js, matching what
`build_mod.yml` itself uses.

Any other build step the old workflows had that the shared ones don't (e.g. building a web
frontend, generating files) goes into a composite action in the matching hook:
`post_checkout_hook`, `pre_setup_dotnet_hook`, `post_setup_dotnet_hook`,
`pre_build_mod_hook`, `post_build_mod_hook`, `pre_generate_versions_directory_list_hook`,
`post_generate_versions_directory_list_hook`, `pre_upload_mod_artifacts_hook`,
`post_upload_mod_artifacts_hook` (each at `.github/build_hooks/<name>/action.yml`). Check
`build_mod.yml` for the current list.

## 7. Verify

- `scripts/build.sh <version>` (or the VS Code "build <version>" task) for each supported
  RimWorld version should complete without errors and populate the target mod folder.
  `scripts/build_all.sh` then builds every version in `<supportedVersions>` into one mod
  folder. Every folder `LoadFolders.xml` lists for a version that has build output or content
  must exist in that mod folder, including each `Integrations/<OtherMod>/<version>`.
- Confirm the "Rimworld Mod Project 1.7" and "Rimworld Mod Project Pre-1.7" launch
  configurations exist (via the symlinked `launch.json`) and their `preLaunchTask`s
  (`build 1.7` / `build <version>`, via the symlinked `tasks.json`) resolve.
- Run `OBJ_DIR=obj/agent scripts/build.sh --release <version>` for each supported version to make
  sure the stripped `.csproj` files still compile cleanly in a Release build. Always name the
  version: the default is 1.7 unless `.vscode/build_config.sh` sets another, even when the mod
  doesn't support 1.7 yet (`/update-rimworld-version`, which only the user can start, adds 1.7 support).
- If this project has a `<ModName>.Tests` project (RimTest Redux- or DevTools-based), confirm that the
  solution has `<Build Solution="Release|*" Project="false" />` for it, which keeps it out of releases.

Do not commit anything, here or in step 8. Summarize the changes, for the user to review and commit.

## 8. Filename and copyright headers

The shared tooling keeps the headers up to date (`CLAUDE.shared.md`, "Filename and copyright
headers") only in a mod where most `.cs` files have them already. Adding them changes nearly every
`.cs` file, so ask first:

1. Look for folders of other people's code in the mod, and mark each as `linguist-vendored` in
   `.gitattributes` (`<folder>/** linguist-vendored`), which makes the script skip it.
2. Run `scripts/update_headers.py`, which changes nothing without options. If it finds no wrong or
   missing lines, skip the rest of this step.
3. Run `scripts/blame_ignore.py check`, which lists the commits that look mechanical. Their years
   count in the copyright lines until they are in `.git-blame-ignore-revs`.
4. Show the user the script's list of files that others have commits to and whose header names
   nobody else. Then ask (AskUserQuestion) whether to add the headers now, and whom to name in
   those files, if there are any. Say in the question that:
   - the headers are best committed on their own, so this is the time to commit the conversion;
   - if `blame_ignore.py` listed commits, `/git-blame-ignore-revs`, which only the user can start,
     is best run before the headers are added.
5. If the user agrees, run `scripts/update_headers.py --apply --update-missing`, and add by hand
   the lines that name others. `scripts/update_headers.py --check` must then pass. If the
   user declines, give them the first command for later.
