---
name: new-rimworld-mod
disable-model-invocation: true
description: Creates a new, empty RimWorld mod that uses the shared rimworld-utils tooling, in the current folder, and checks that it builds.
argument-hint: "<Display Name or ModName>"
---

# New RimWorld mod

Creates an empty mod in the current folder, which the user has already created and run `git init` in. Do neither yourself.

The mod's name is: $ARGUMENTS

If it is empty, ask for it; don't take it from the folder's name. It is either the display name with spaces, such as `Chain of Command`, or a name in PascalCase, such as `MyNewMod`. Pass it on exactly as given.

## 1. Create the files

```bash
../rimworld-utils/scripts/new_mod.sh --yes "<name>"
```

`--yes` answers its question whether this is the right folder: starting this skill in it did.
If it fails, it has written nothing. Pass its message on to the user and stop. `README.md` in `../rimworld-utils`, "What a mod consists of", describes the files.

## 2. Build

Run `OBJ_DIR=obj/agent scripts/build_all.sh`, then `OBJ_DIR=obj/agent scripts/build.sh --release 1.7`.

No warnings are expected. If any are reported, `new_mod.sh` is out of date: fix that script and its test, not only this mod.

Don't launch the game.

## 3. Add the GABS entry

Run `scripts/gabs_entry.py --apply`, which agents need for live sessions of the mod. It adds the mod to `~/.gabs/config.json` under its folder's name.

## 4. Tell the user

- `About/ModIcon.png` and `About/Preview.png` are missing. Don't make placeholders.
- The display name and the name in code, which the script prints. If the name was given in PascalCase, the display name was made by splitting it at its capital letters. If `<name>` in `About/About.xml` is changed, `<modName>` in `Common/Defs/VersionCheck.xml` has to be too.
- If the script said that the changelog's URL is a guess: `/setup-github-repo` creates the repository, and the `[Unreleased]` link in `CHANGELOG.md` has to match it.
- For the Steam Workshop: `SteamDescription.txt` (in Steam's BBCode), and `About/PublishedFileId.txt` after a first upload by hand. Releases skip Steam until that file exists.
- What `gabs_entry.py` printed after the entry: where the previous config is, and when GABS has to be restarted.

Don't commit anything.
