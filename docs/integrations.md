# Integrations with other mods

## Layout (`Integrations/`)

Code and content that only load alongside another mod live under `Integrations/<OtherMod>/`, where `<OtherMod>` is the integration project's name suffix (`Source/<ModName>.<OtherMod>`):

- The integration project builds into `Integrations/<OtherMod>/<version>/Assemblies` (`<OutputPath>../../Integrations/<OtherMod>/$(RimWorldVersion)/Assemblies</OutputPath>` in its `.csproj`).
- Its Defs, Patches, Languages, Textures etc. go in `Integrations/<OtherMod>/Common` or `Integrations/<OtherMod>/<version>`.
- `LoadFolders.xml` lists those folders in each version's block behind the other mod's packageId, e.g. `<li IfModActive="other.packageid">Integrations/OtherMod/1.6</li>`.
- `Integrations` is in `.vscode/build_config.sh`'s `EXTRA_FILES` and in the workflows' `extra_files`, so every integration ships.

## Other mods' reference assemblies (`.deps/`)

Integration projects reference another mod's assembly through `$(RimWorldSteamWorkshopFolderPath)\<workshop id>\$(RimWorldVersion)\Assemblies\<Name>.dll`. Locally and in CI that path is the repo's `.deps/refs`, which holds reference assemblies (made by refasmer) of the installed mods:

- `.deps/originals_config.sh` lists the workshop ids; `scripts/link_originals.sh` symlinks them into `.deps/originals/` and keeps `.deps/README.md` in sync. It asks before most changes, so agents run it with `--yes`, after a look at what `--dry-run` prints: `--yes` also deletes links and lines of mods that aren't in the config, and runs `generate_refs.sh` if a link changed. If that fails, run `scripts/generate_refs.sh` itself after fixing the cause, since the links no longer change. `link_originals.sh` exits with 1 if it can't read a mod's name, whose line then has to be added to the README by hand. `scripts/generate_refs.sh` rebuilds `.deps/refs` from every DLL under `.deps/originals/`, and leaves it unchanged if a link there is broken or refasmer fails.
- The repo's `/**/Assemblies` ignore rule matches `.deps/refs`, so its tracked files were force-added. After regenerating, `git add -f` each new DLL a project's `Reference` points at (e.g. `.deps/refs/3020706506/1.7/Assemblies/DynamicTradeInterface.dll`); otherwise CI can't find it. Add only those: the tracked set leaves out the other DLLs and version folders refasmer produces, and new untracked folders it creates (other versions, `Source/` builds) get deleted.
- `scripts/check_refs.sh` compares each tracked ref with what refasmer makes from its original now. On its own, it lists the stale refs and builds every supported version against fresh ones; `--list` only lists them; `--update` overwrites the stale tracked refs in place, so no `git add -f` is needed. `build_all.sh` lists stale refs after its summary, `bump_version.sh` aborts a release whose mod doesn't build against fresh refs (`--skip-refs-check` overrides), and `rimworld-utils/scripts/check_all_refs.sh [--list]` runs the check in every sibling repo.
- `build.sh` resolves references from `$REFS_DIR` instead of `.deps/refs` when it is set.
- A `Reference` whose `$(RimWorldVersion)` folder doesn't exist resolves from `$(RimWorldFallbackVersion)` (`1.6` on 1.7 builds, see `Common.targets`), so a mod with no build for the newest version is compiled against its previous one.
