# LanguageDataGenerator

A Roslyn source generator that turns the Keyed language files into an internal `LanguageData` class in the project's root namespace. Code that uses it gets a compile error when a key is renamed or removed, and calls translations with typed parameters.

## Enabling it

Set `<UseLanguageData>true</UseLanguageData>` in a project. `Common.props` then passes every `*.xml` under `$(LanguageDataDir)` to the generator; it defaults to the mod's `Common/Languages/English/Keyed/`, two folders above the project. A project adds more files with:

```xml
<ItemGroup>
    <LanguageDataFile Include="..\..\Integrations\AAAA\Common\Languages\English\Keyed\*.xml" />
</ItemGroup>
```

Each project that enables it gets its own internal copy of the class. Don't enable it in a project that already sees another copy in the same namespace through `InternalsVisibleTo` (a test project), or the two copies conflict. Set `<LanguageDataStripPrefixes>` (below) in the mod's `Directory.Build.props`; without it, no prefix is stripped.

## What it generates

For `ColonyManagerRedux.Common.GoToJob`, with `ColonyManagerRedux.` stripped:

| Member | What it is |
| --- | --- |
| `LanguageData.Keys.Common.GoToJob` | `const string` holding the full key, for APIs that take a key (`TipRegionByKey`, `CanTranslate`) |
| `LanguageData.Common.Manage.Self` | `TaggedString` property, for a key without placeholders |
| `LanguageData.Common.GoToJob(jobName)` | method returning `TaggedString`, for a key with placeholders |

Each dot-separated part of the key becomes a nested class. A key that is also the prefix of other keys (`Common.Manage` next to `Common.Manage.Tip`) is the member `Self` inside its class. A name that isn't a valid or unique C# identifier, or that is a member of `object`, gets a `_` suffix (`class_`, `Equals_`, a `Keys` group becomes `Keys_`). Each member's doc comment holds its English text.

## Parameters

Parameters are `NamedArgument`, so anything `Translate` accepts can be passed. Each argument slot up to the highest `{n}` in the text gets a parameter, named `param1` for `{0}`, `param2` for `{1}`, and so on. A named placeholder (`{PAWNKIND_labelPlural}`) gets a parameter named after it (`pawnkind`), whose argument the method labels with the placeholder's name; it takes the first slot no `{n}` uses, or comes after the numbered ones.

A `params:` comment directly before the key names them:

```xml
<!-- params: {0}: jobName, {1}: mapName -->
<ColonyManagerRedux.Example>Go to {0} job on {1}</ColonyManagerRedux.Example>
<!-- params: {PAWNKIND}: pawnKind -->
<ColonyManagerRedux.Livestock.ListEntryTooltip>{PAWNKIND_labelPlural}: ...</ColonyManagerRedux.Livestock.ListEntryTooltip>
```

Entries can also be one per line, and a key can have several `params:` comments. Other comments are ignored.

## Prefixes

`<LanguageDataStripPrefixes>` (semicolon-separated, set in `Directory.Build.props`) lists the key prefixes to leave out; the longest one that matches is used. A file overrides it with a directive before its first key:

```xml
<!-- LanguageData: StripPrefix=EU.;ColonyManagerRedux. -->
```

## Key groups

Keys that differ only in an enum member's name (`Livestock.MasterMode.All`, `Livestock.MasterMode.Hunters`, …) can be declared as a key group with a `group:` comment anywhere in the file. Each `{name: EnumType}` hole names a parameter and its enum:

```xml
<!-- group: ColonyManagerRedux.Livestock.MasterMode.{mode: MasterMode except Specific} -->
<!-- group: ColonyManagerRedux.Livestock.CullingStrategy.{strategy: ManagerJob_Livestock.LivestockCullingStrategy}.Tip -->
<!-- group: ColonyManagerRedux.Trading.{direction: TradeDirection} as Trading.Direction -->
<!-- group: MyMod.Pick.{first: FirstEnum}.Or.{second: SecondEnum} -->
```

The group becomes one method that takes the enums, then the keys' placeholder parameters, and picks the key with a `switch`: `LanguageData.Livestock.MasterMode(mode)`, `LanguageData.Pick(first, second)` (one key for each combination of members). Its keys get no members of their own; their `Keys` consts stay. Code that wants one key passes the member: `LanguageData.Livestock.MasterMode(MasterMode.All)`.

- **Enum type**: resolved like a C# name written in the project's root namespace (that namespace, then each enclosing one, then the global one); a nested type is written `Outer.Inner`. A project that can't see the enum (it's in another assembly, or internal there) leaves the group out and keeps its keys as members. LD0015 says so and why, also for a misspelled type.
- **Missing keys**: every member needs a key (LD0008); list the ones that have none on purpose after `except`. A value with no key (an `except` member, or a flags combination that isn't a member) translates the key the pattern spells out, as `$"…{mode}"` would. Members with the same value share one key.
- **Method name**: the pattern with its prefix stripped, each hole taken out of its segment, and the segments between the first and last hole left out: `Livestock.CullingStrategy.{s}.Tip` gives `Livestock.CullingStrategy.Tip`, `Trading.Add{d}.Tip` gives `Trading.Add.Tip`, `Foo.{x}.Or.{y}.And.{z}` gives `Foo`. A name that also has child members is `Self` in its class (`Livestock.CullingStrategy.Self(s)` next to `.Tip(s)`). A name that is already a key or another group is reported (LD0010); `as Path` names the method instead, e.g. `as Forestry.JobType.Of` next to the `Forestry.JobType` key.
- **Placeholders**: every key of the group must have the same placeholders, in any order. A `params:` comment at one of the keys names them for the whole group; comments at several keys must not contradict each other (LD0009).

## Diagnostics

| Id | Meaning |
| --- | --- |
| LD0001 | A language file isn't valid XML |
| LD0002 | A key is defined twice; the later definition is ignored |
| LD0003 | A `params:` comment has text that isn't a `{placeholder}: name` entry |
| LD0004 | A `params:` comment names a placeholder the text doesn't have |
| LD0005 | A `LanguageData:` directive is unknown or comes after the first key |
| LD0006 | A `params:` comment gives one name to two placeholders |
| LD0007 | A `group:` comment can't be read; the group is ignored |
| LD0008 | A key group has no key for an enum member not listed after `except` |
| LD0009 | A key group's keys have different placeholders, or `params:` comments that name them differently; the group is ignored |
| LD0010 | A key group's name is already a key or another group; the group is ignored |
| LD0011 | No key was found in any language file, so `LanguageData` is empty: check `LanguageDataDir` and the project's `LanguageDataFile` items |
| LD0012 | A key group lists a name after `except` that isn't a member of the hole's enum, in the game version being built |
| LD0013 | A `params:` comment has no key after it |
| LD0014 | A string literal in the code equals a key; use the key's `LanguageData` member, or its `LanguageData.Keys` const where an API takes a key |
| LD0015 | A key group's enum wasn't found, isn't an enum, isn't accessible or is ambiguous (several referenced assemblies have an accessible type of that name), so this project leaves the group out |

LD0015 is an Info, since leaving a group out can be intended; the others are warnings. `dotnet build` prints it only with `-v:d`, and only when it compiles the project (`--no-incremental`). The generated `LanguageData.g.cs` also starts with a `// LanguageData left out:` line for each, which the convert-langdata script prints.

LD0014 covers the keys of every language file the project reads, wherever the literal stands (a `Translate` call, a const, an attribute). A key without a dot is reported only where it is passed as a key to `Translate` and the game's other translation methods, or to `TipRegionByKey`, since unrelated text can equal it. A literal that is one piece of a longer string (`$"Prefix.{value}"`, `"Prefix." + value`) isn't reported.

## Tests

`LanguageDataGenerator.Tests` holds the unit tests of the generator and of the analyzer behind LD0014: `scripts/test_tools.sh LanguageDataGenerator.Tests`. Colony Manager Redux's `Source/ColonyManagerRedux.Tests/Core/LanguageDataTests.cs` checks a generated class against the game's loaded translations.
