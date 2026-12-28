---
name: convert-langdata
disable-model-invocation: true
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

It groups the keys by their first dot-separated part and prints the longest prefix each group shares. If one prefix covers nearly all keys (it's normally the mod's name, like `ColonyManagerRedux.` or `ilyvion.Laboratory.`; leave out any parts after the name), add `<LanguageDataStripPrefixes>Prefix.</LanguageDataStripPrefixes>` to the `PropertyGroup` after the `Common.props` import. Otherwise, ask the user which prefixes to strip; several can be given, separated by `;`.

## 3. Run the script

The projects must build first. Pass every project from step 1 in one call:

```bash
python3 ../rimworld-utils/.claude/skills/convert-langdata/convert_langdata.py Source/A Source/B
```

It builds each project once (a minute or so each; intermediate output goes to `obj/agent/langdata/`) and prints one summary line per project, plus a `mismatch` line for each `Translate` call whose argument count doesn't match the key's placeholders, a `grouped key` line for each literal of a key a key group covers, and a `dynamic key` line for each key built at runtime. What it changes:

- `"Key".Translate(args)` with the right number of arguments becomes `LanguageData.Path(args)` (or `LanguageData.Path` without placeholders).
- Every other literal that equals a key, a mismatched `Translate` call included, becomes `LanguageData.Keys.Path`. A mismatch therefore keeps its runtime behavior and gets the compile-time key check.
- Key literals in the arguments of a converted call and in the holes of interpolated strings (`$"{"Key".Translate()} {x}"`) are converted too. A `$` or `@` string without holes or escapes counts as a plain literal.
- An interpolated string that spells out a key group's pattern, translated with the group's placeholder count, becomes the group's method: `$"Prefix.Mode.{mode}".Translate()` becomes `LanguageData.Mode(mode)`.
- Other keys built at runtime stay as they are and are listed as `dynamic key` lines, each with the keys it can produce: an interpolated string whose text matches keys (`$"Prefix.{value}"`), or a literal that is the start of keys (`"Prefix." + value`). Vanilla keys, other mods' keys, comments and raw strings are left alone.
- In a file whose namespace is outside the project's root namespace, the class is written `global::Root.LanguageData`.

`--dry-run` reports without writing. Run the script again after fixing something it reported only if source files changed; it only touches literals that are still keys.

### Dynamic keys

The listed keys are a guess from the string's text (a hole matching one dot-separated part of a key, or any text if that matches nothing), so read the call site before relying on them. A dynamic key that lists fewer keys than its hole has values, or one that lists none of the keys its text plainly means, can point to a key missing from the Keyed files; check it in the Keyed files.

- **Hole is an enum value**: declare a key group for the family with a `group:` comment in its Keyed file (GUIDE.md's "Key groups"), one per pattern (`Prefix.{mode: ModeEnum}` and `Prefix.{mode: ModeEnum}.Tip` are two groups). Write nested enums as `Outer.Inner`; list members that have no key on purpose after `except`. Then build: fix every LD0008 (missing key: report it, see step 6), LD0009 and LD0010 (`as Path.Of` when the group's name is already a key), and every call site that used one of the group's keys as a member (`LanguageData.Prefix.Mode.First` becomes `LanguageData.Prefix.Mode(ModeEnum.First)`). Run the script again: it rewrites each `$"Prefix.{value}".Translate(args)` that spells out a group's pattern into the group's method, and prints a key group call count. A group the project can't use the enum of is left out without a warning, so check the summary line's key group count against the comments you added; LD0015 names each such group and the reason (GUIDE.md's "Diagnostics" says how to see it).
- **Hole chooses between a fixed few keys at the call site**: rewrite it by hand. A `bool` (`$"Prefix.Male{(plural ? ".Plural" : "")}"`) becomes a `switch` or `?:` over `LanguageData.Prefix.Male.Self` and `LanguageData.Prefix.Male.Plural`; a constant (`$"Prefix.{Gender.Female}"`) becomes `LanguageData.Prefix.Female`.
- **Anything else** (a string such as a def name): leave it as it is.

A `grouped key` line is a `"Key".Translate()` literal whose key a group covers; rewrite it to the group's method with the enum member.

## 4. Name the parameters

Give every key with placeholders a `params:` comment (GUIDE.md's "Parameters") if it doesn't have one, in all the English Keyed files the projects read, including an integration's own. List the keys with placeholders and the existing comments with:

```bash
rg -n '\{[^}]+\}|params:' Common/Languages/English/Keyed
```

- Name each parameter after what the call site passes for it, in camelCase (`{0}: jobName, {1}: mapName`); search for the key's `LanguageData` path to find the call.
- Put the comment directly before the key, below any other comment. Keep existing comments that explain the placeholders in prose: the generator ignores them, but translators read them.
- For a key group, put the comment at its first key only; it names the parameters of the whole group.

## 5. Build, format, test

- Build the version you test on (CLAUDE.md's "Verifying a build succeeds"). The conversion normally compiles as is. For an error, open only the file and line it names.
- Run `OBJ_DIR=obj/agent scripts/build_all.sh --format` until every version reports 0 warnings and 0 errors.
- Run the full test suite once (`scripts/run_tests.sh`, CLAUDE.md "Running the test suite"). The conversion keeps behavior, so it needs no new tests; the existing suite is the check.

## 6. Report

- Give the script's summary lines and `git diff --shortstat`.
- List every mismatch with its file, line and key. Each is either extra arguments the text ignores (harmless, but maybe a text that lost a placeholder) or fewer arguments than the text uses (a likely bug, which shows a raw `{n}` in game). Don't change them yourself; the user decides.
- List the key groups you declared, the dynamic keys you rewrote by hand, and the ones left as they are. For each missing key (an LD0008, or a dynamic key that may point to one), give the file, line, the key it builds and the keys that exist; don't add the key or an `except` yourself, the user decides.
- Give the number of `params:` comments you added, and list any parameter whose meaning the call site didn't make clear.
- There's no CHANGELOG entry: players see no difference. Don't commit unless asked.
