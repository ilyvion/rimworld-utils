## Diacritics on every letter mean that `.Translate()` was called with a key that doesn't exist
<!-- checked: 1.6, 1.7 -->

**Symptom:** in dev mode, a text shows up as `MýTĥìƞğ` instead of `MyThing`. Without dev mode, it is the bare key.

**Do:** pass `.Translate()` only keys that exist in `Languages/English/Keyed/*.xml`. Common causes are a `defName`, a column name or another internal name, and a key that wasn't added to the file. For text that players don't see, such as log messages, use a plain literal.

In a project with `<UseLanguageData>true</UseLanguageData>`, use the generated member (`LanguageData.MyMod_ThingLabel`) instead of `"MyMod_ThingLabel".Translate()`; a key that doesn't exist is then a compile error.

**Why:** in dev mode, vanilla marks a missing translation by adding diacritics to the lowercase letters. If the game's language lacks a key that English has, it does that to the English text instead of the key.

## Translate every text that players see: Keyed XML for code, the def's own text for defs
<!-- hint cs: (\bLabel|ButtonText|Messages\.Message)\([^;"\n]*"[A-Z][a-z]+ [a-z] -->
<!-- checked: 1.6, 1.7 -->

**Do:** write English text directly only in log and exception messages.

- **Code** (labels and descriptions of commands and gizmos, `Messages.Message`, letters, inspect strings, settings): add `<KeyName>Text</KeyName>` to `Languages/English/Keyed/<Mod>.xml`, and use `"KeyName".Translate()`, or `.Translate(a, b)` to fill the placeholders `{0}` and `{1}`.
- **Code in a project with `<UseLanguageData>true</UseLanguageData>`**: use `LanguageData.<Path>`, or `LanguageData.<Path>(a, b)` with placeholders, and never `.Translate()`. Name the placeholders in a `<!-- params: {0}: name -->` comment directly before the key in the English file. `<Path>` is the key without its stripped prefix; see `LanguageDataGenerator/GUIDE.md`.
- **Defs** (`<label>`, `<description>`, report strings): write the text in the def. Translations of it go in `Languages/<Lang>/DefInjected/<DefType>/`, in XML files with any name, and there is no English file for it.

To find hardcoded texts in a running game, switch it to a pseudo-language with `scripts/lang_pseudo.sh on`: what the mod translates then stands between « and ».

**Why:** a hardcoded text causes no error, but can't be translated. The English Keyed file is also the template for translators.

## `.Translate(args)` changes names and error messages in its arguments: put them in afterwards
<!-- hint cs: \.(Translate|Formatted)\([^;\n]*(\.Message\b|\.FullName\b|\bGetType\(\)|\b(ex|exception)\b) -->
<!-- hint search: \b(CapitalizeSentences|StripTags|MergeMultipleSpaces)\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a type, method, mod or file name or an exception's message is shown with a capital letter that it doesn't have, or without a part in angle brackets. For example, `{0}: {1}` with `ilyvion.Foo` as the second argument gives `Ilyvion.Foo`, and `List<Pawn>` becomes `List`. A test that compares with `key.Translate(args)` doesn't notice, since both sides are changed.

**Do:** pass a placeholder that has a digit but no letters, convert the translation to a `string`, and only then replace the placeholder with the detail:

```csharp
static string TranslateVerbatim(string key, params string[] details)
{
    // Private use characters, which are in no translation.
    static string Placeholder(int index) => $"\uE000{index}\uE001";

    var args = new NamedArgument[details.Length];
    for (var i = 0; i < details.Length; i++)
    {
        args[i] = Placeholder(i);
    }

    string text = key.Translate(args);
    for (var i = 0; i < details.Length; i++)
    {
        text = text.Replace(Placeholder(i), details[i]);
    }
    return text;
}
```

With `UseLanguageData`, pass the placeholders to the generated member instead. If a translation is an argument of another one, pass the placeholders through both, and replace them once at the end. Log messages need none of this, since they aren't translated.

**Why:** the game changes the finished text, arguments included, in two places:

- `GrammarResolverSimple.Formatted`, which every `Translate` with arguments calls, runs `GenText.CapitalizeSentences`. It makes the next letter upper case after a line break, `:`, `!`, `?`, or a `.` with a space after it (before 1.6, a `.` with anything but a letter after it). It skips what is in `<…>` and `{…}`. A digit counts as the next letter, so the one in the placeholder also keeps the text after it unchanged. `Formatted` then runs the language's `LanguageWorker.PostProcessed`, which merges repeated spaces within a line, and in some languages, such as French, changes words too.
- The implicit conversion from `TaggedString` to `string` runs `ColoredText.StripTags`, which removes everything in `<…>`, and tags such as `(*Name)`. It does so without arguments too. `Resolve()` and `RawText` keep the angle brackets, but the capital letters are already there.
