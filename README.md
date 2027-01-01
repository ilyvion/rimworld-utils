# rimworld-utils

The build settings, scripts, GitHub workflows and agent instructions that ilyvion's RimWorld mods share. It is not a mod.

It is made for one setup: Linux, with Steam installed as a Flatpak. Some files have absolute paths of ilyvion's computer in them, such as `launch.json` and `.mcp.json`.

## Folders

The mods use this repository's working tree through relative links and imports, so all repositories have to be in the same folder:

```
RimWorld/
├── rimworld-utils/
├── ilyvion.Laboratory/      for mods with UseLaboratory
├── Third-Party/DevTools/    for in-game tests
└── MyNewMod/
```

`scripts/doctor.sh` lists the programs, games and checkouts that are missing on this computer, and how to get them.

## Starting a new mod

```
mkdir MyNewMod && cd MyNewMod && git init
../rimworld-utils/scripts/new_mod.sh MyNewMod
scripts/build_all.sh
```

The result is an empty mod for RimWorld 1.6 and 1.7 that uses ilyvion.Laboratory. The name can also be the display name in quotes, such as `"My New Mod"`, which is then kept as typed. In Claude Code, `/new-rimworld-mod` does the same, and lists what is left to do by hand.

To move an existing mod to this tooling, use the `convert-rimworld-shared` skill.

## What a mod consists of

Links to the shared files, which are committed as relative symlinks:

| In the mod | Links to |
| --- | --- |
| `.editorconfig` | `../rimworld-utils/.editorconfig` |
| `.mcp.json` | `../rimworld-utils/.mcp.json` |
| `CLAUDE.md` | `../rimworld-utils/CLAUDE.shared.md` |
| `scripts` | `../rimworld-utils/scripts` |
| `<ModName>.code-workspace` | `../rimworld-utils/mod.code-workspace` |
| `.claude/skills` | `../../rimworld-utils/.claude/skills` |
| `.vscode/launch.json` | `../../rimworld-utils/launch.json` |
| `.vscode/tasks.json` | `../../rimworld-utils/tasks.json` |

Files of its own:

| File | Purpose |
| --- | --- |
| `<ModName>.slnx`, or `<ModName>.sln` if there is none | What the scripts and workflows build. It turns a `.Tests` project off for Release, as [tests.md](docs/tests.md#the-in-game-test-project) describes, so releases don't contain it. |
| `Directory.Build.props` | Imports `Common.props`, and sets the options below and the version |
| `Directory.Build.targets` | Imports `Common.targets` |
| `.vscode/build_config.sh` | Settings for the scripts. [build_config.example.sh](build_config.example.sh) describes all of them; only `MOD_NAME` is required. |
| `.vscode/gabs.json` | How the mod's GABS entry differs from the shared settings (optional). The top of `scripts/gabs_entry.py` describes it. |
| `About/About.xml` | `<supportedVersions>` decides which versions are built and released, and `<modVersion>` has to match the version in `Directory.Build.props` |
| `LoadFolders.xml`, `Common/` | Loaded for every version, and `<version>/` for one. Assemblies are built into `<version>/Assemblies`, which git ignores. |
| `Common/Defs/VersionCheck.xml` | The version of ilyvion.Laboratory that the mod needs, if it uses it |
| `CHANGELOG.md` | Has an `## [Unreleased]` section, and at the end an `[Unreleased]: https://github.com/<owner>/<repository>/compare/v<version>...HEAD` link, which `scripts/bump_version.sh` needs |
| `CLAUDE.local.md` | Agent instructions for this mod only (optional) |
| `.savedatafolder/<version>/` | Save folder of the games launched for development. `scripts/setup_savedata.sh` creates its settings. |
| `.deps/` | Reference assemblies of other mods, if the mod builds against any: [integrations.md](docs/integrations.md) |

Options in `Directory.Build.props`, set before the import, or in a project:

| Property | Effect |
| --- | --- |
| `UseLaboratory` | References ilyvion.Laboratory |
| `UseLanguageData` | Generates a class from the translation keys: [GUIDE.md](LanguageDataGenerator/GUIDE.md) |
| `UseTaggedUnions` | Generates the code of `[TaggedUnion]` classes: [GUIDE.md](TaggedUnions/GUIDE.md) |
| `UseTestKit` | Compiles the shared test helpers into an in-game test project: [project-setup.md](devtools/project-setup.md) |
| `UseLocalRimWorldAssemblies` | `false` builds against the `Krafs.Rimworld.Ref` reference assemblies only. By default, a Debug build uses the installed game's assemblies if they are the same build, so that an IDE shows the game's code. |

## GitHub workflows

A mod's workflows call the ones in this repository, from its pushed `main`. Each describes its inputs at its top.

| In the mod | Calls | When |
| --- | --- | --- |
| `ci.yml` | [build_mod.yml](.github/workflows/build_mod.yml) | On a push or pull request |
| `release.yml` | `build_mod.yml`, then [release_mod.yml](.github/workflows/release_mod.yml) | On a version tag |
| `steam-description.yml` | [update_steam_description.yml](.github/workflows/update_steam_description.yml) | Started by hand |
| `withdraw-release.yml` | [withdraw_release.yml](.github/workflows/withdraw_release.yml) | Started by hand, to go back to the previous release |

`extra_files` and `license_files` name what a release contains besides the standard files; the workflows don't read `build_config.sh`. Uploads to the Steam Workshop need `About/PublishedFileId.txt`, `SteamDescription.txt` and these repository secrets: `STEAM_USERNAME`, `STEAM_PASSWORD`, `STEAM_TFASEED` and `STEAM_SESSION_TOKEN`. `ANNOUNCEMENTS_WEBHOOK` is for the Discord announcement, and optional. [release.md](docs/release.md) has the steps of a release.

## Live game sessions

Agents drive a running game through GABS, which needs an entry for each mod in `~/.gabs/config.json`. `scripts/gabs_entry.py`, called in the mod, shows what it would add or update there, and writes it with `--apply`. After a change to the shared settings in [gabs-entry.json](gabs-entry.json), `scripts/gabs_entry.py --all --apply` updates the entries of all mods that have one.

## More

- [CLAUDE.shared.md](CLAUDE.shared.md): how to work on a mod: conventions, building and testing
- [CLAUDE.md](CLAUDE.md): how to work on this repository, and which checks a change needs
- [running-tests.md](docs/running-tests.md) and [tests.md](docs/tests.md): running and writing tests
- [lore/](lore): pitfalls of RimWorld modding
- `scripts/steam_comment_extractor.py` and `scripts/json_to_md.py`: save a Workshop item's comments, and convert them to Markdown
- `scripts/html_to_steam.py`: converts HTML to Steam's markup
- `scripts/test_tools.sh`: runs this repository's own checks

## License

Licensed under either of the [Apache License, Version 2.0](LICENSE.Apache-2.0) or the [MIT license](LICENSE.MIT), at your option.
