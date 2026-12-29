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
