---
name: convert-langdata
description: "Move a RimWorld mod's code from string translation keys (\"Key\".Translate(...)) onto the generated LanguageData class: turn on UseLanguageData in its projects, set the key prefix to strip, and rewrite the call sites with a script instead of by hand. Use when asked to convert a mod or project to LanguageData/UseLanguageData, or to replace its hard-coded translation keys."
---

# Converting a mod to LanguageData

`LanguageDataGenerator/GUIDE.md` (in rimworld-utils) describes what the generator produces; read it first. `convert_langdata.py`, next to this file, does the rewriting.

**Keep token use low.** The script edits files without you reading them. Don't `Read` converted files or print `git diff`; use `git diff --shortstat`, and open a file only when a build error names it.

## 1. Pick the projects

Convert every non-test project under `Source/` that translates the mod's own Keyed keys. Leave test projects (`*.Tests`) alone: they see the main project's class through `InternalsVisibleTo`, and their own copy would conflict with it.

For each project:

- Add `<UseLanguageData>true</UseLanguageData>` to its csproj's first `PropertyGroup` if it isn't there.
- If it translates keys from Keyed files outside the mod's `Common/Languages/English/Keyed/` (an integration's own folder, say), add those files: `<ItemGroup><LanguageDataFile Include="..\..\Integrations\X\Common\Languages\English\Keyed\*.xml" /></ItemGroup>`.

## 2. Set the prefix to strip

If `Directory.Build.props` has no `<LanguageDataStripPrefixes>`, run:

```bash
python3 ../rimworld-utils/.claude/skills/convert-langdata/convert_langdata.py --suggest-prefix .
```

If one prefix covers nearly all keys (it's normally the mod's name, like `ColonyManagerRedux.`), add `<LanguageDataStripPrefixes>Prefix.</LanguageDataStripPrefixes>` to the `PropertyGroup` after the `Common.props` import. Otherwise, ask the user which prefixes to strip; several can be given, separated by `;`.

## 3. Run the script

The projects must build first. Pass every project from step 1 in one call:

```bash
python3 ../rimworld-utils/.claude/skills/convert-langdata/convert_langdata.py Source/A Source/B
```

It builds each project once (a minute or so each; intermediate output goes to `obj/agent/langdata/`) and prints one summary line per project, plus a `mismatch` line for each `Translate` call whose argument count doesn't match the key's placeholders. What it changes:

- `"Key".Translate(args)` with the right number of arguments becomes `LanguageData.Path(args)` (or `LanguageData.Path` without placeholders).
- Every other literal that equals a key, a mismatched `Translate` call included, becomes `LanguageData.Keys.Path`. A mismatch therefore keeps its runtime behavior and gets the compile-time key check.
- Keys built at runtime (`$"Prefix.{value}"`), vanilla keys and other mods' keys stay as they are. Comments and interpolated, verbatim and raw strings are left alone.
- In a file whose namespace is outside the project's root namespace, the class is written `global::Root.LanguageData`.

`--dry-run` reports without writing. Run the script again after fixing something it reported only if source files changed; it only touches literals that are still keys.

## 4. Build, format, test

- Build the version you test on (CLAUDE.md's "Verifying a build succeeds"). The conversion normally compiles as is. For an error, open only the file and line it names.
- Run `csharpier format .`, then `OBJ_DIR=obj/agent .vscode/build_all.sh`, until every version reports 0 warnings and 0 errors.
- Run the full test suite once (CLAUDE.md's GABS section). The conversion keeps behavior, so it needs no new tests; the existing suite is the check.

## 5. Report

- Give the script's summary lines and `git diff --shortstat`.
- List every mismatch with its file, line and key. Each is either extra arguments the text ignores (harmless, but maybe a text that lost a placeholder) or fewer arguments than the text uses (a likely bug, which shows a raw `{n}` in game). Don't change them yourself; the user decides.
- Don't add `params:` comments to name parameters unless the user asks; call sites pass arguments by position, so the default names don't affect them.
- There's no CHANGELOG entry: players see no difference. Don't commit unless asked.
