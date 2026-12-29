---
name: new-rimworld-mod
disable-model-invocation: true
description: Creates a new, empty RimWorld mod that uses the shared rimworld-utils tooling, in the current folder, and checks that it builds.
argument-hint: "<ModName>"
---

# New RimWorld mod

Creates an empty mod in the current folder, which the user has already created and run `git init` in. Do neither yourself.

The mod's name, in PascalCase, is: $ARGUMENTS

If it is empty, ask for it; don't take it from the folder's name.

## 1. Create the files

```bash
../rimworld-utils/scripts/new_mod.sh <ModName>
```

If it fails, it has written nothing. Pass its message on to the user and stop. `README.md` in `../rimworld-utils`, "What a mod consists of", describes the files.

## 2. Build

Run `OBJ_DIR=obj/agent scripts/build_all.sh`, then `dotnet build --configuration Release --property BaseIntermediateOutputPath=obj/agent/1.7/ <ModName>.sln`.

The only expected warning is `CS0436` in `<ModName>.Tests`, once for each version. It goes away with the first test file. If anything else is reported, `new_mod.sh` is out of date: fix that script and its test, not only this mod.

Don't launch the game.

## 3. Tell the user

- `About/ModIcon.png` and `About/Preview.png` are missing. Don't make placeholders.
- `<name>` in `About/About.xml` was made by splitting the mod's name at its capital letters. If it is changed, `<modName>` in `Common/Defs/VersionCheck.xml` has to be too.
- If the script said that the changelog's URL is a guess: `/setup-github-repo` creates the repository, and the `[Unreleased]` link in `CHANGELOG.md` has to match it.
- For the Steam Workshop: `SteamDescription.txt` (in Steam's BBCode), and `About/PublishedFileId.txt` after a first upload by hand. Releases skip Steam until that file exists.
- For live game sessions, the mod needs an entry in GABS, which the top of `scripts/gabs-launch.sh` describes.

Don't commit anything.
