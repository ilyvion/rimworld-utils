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

Each dot-separated part of the key becomes a nested class. A key that is also the prefix of other keys (`Common.Manage` next to `Common.Manage.Tip`) is the member `Self` inside its class. A name that isn't a valid or unique C# identifier gets a `_` suffix (`class_`, a `Keys` group becomes `Keys_`). Each member's doc comment holds its English text.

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

## Diagnostics

| Id | Meaning |
| --- | --- |
| LD0001 | A language file isn't valid XML |
| LD0002 | A key is defined twice; the later definition is ignored |
| LD0003 | A `params:` comment has text that isn't a `{placeholder}: name` entry |
| LD0004 | A `params:` comment names a placeholder the text doesn't have |
| LD0005 | A `LanguageData:` directive is unknown or comes after the first key |
| LD0006 | A `params:` comment gives one name to two placeholders |

## Tests

`LanguageDataGenerator.Tests` holds the generator's unit tests: `dotnet test LanguageDataGenerator.Tests`. Colony Manager Redux's `Source/ColonyManagerRedux.Tests/Core/LanguageDataTests.cs` checks a generated class against the game's loaded translations.
