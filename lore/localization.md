## Diacritics on every letter mean that `.Translate()` was called with a key that doesn't exist

**Symptom:** a text shows up as `MỳTḩịṇg` instead of `MyThing`.

**Do:** pass `.Translate()` only keys that exist in `Languages/English/Keyed/*.xml`. Common causes are a `defName`, a column name or another internal name, and a key that wasn't added to the file. For text that players don't see, such as log messages, use a plain literal.

In a project with `<UseLanguageData>true</UseLanguageData>`, use the generated member (`LanguageData.MyMod_ThingLabel`) instead of `"MyMod_ThingLabel".Translate()`; a key that doesn't exist is then a compile error.

**Why:** vanilla marks a missing translation by adding the diacritics to the key.

## Translate every text that players see: Keyed XML for code, the def's own text for defs
<!-- hint cs: (\bLabel|ButtonText|Messages\.Message)\([^;"\n]*"[A-Z][a-z]+ [a-z] -->

**Do:** write English text directly only in log and exception messages.

- **Code** (labels and descriptions of commands and gizmos, `Messages.Message`, letters, inspect strings, settings): add `<KeyName>Text</KeyName>` to `Languages/English/Keyed/<Mod>.xml`, and use `"KeyName".Translate()`, or `.Translate(a, b)` to fill the placeholders `{0}` and `{1}`.
- **Code in a project with `<UseLanguageData>true</UseLanguageData>`**: use `LanguageData.<Path>`, or `LanguageData.<Path>(a, b)` with placeholders, and never `.Translate()`. Name the placeholders in a `<!-- params: {0}: name -->` comment directly before the key in the English file. `<Path>` is the key without its stripped prefix; see `LanguageDataGenerator/GUIDE.md`.
- **Defs** (`<label>`, `<description>`, report strings): write the text in the def. Translators generate `Languages/<Lang>/DefInjected/<DefType>/<DefName>.xml` from it, and there is no English file for it.

**Why:** a hardcoded text causes no error, but can't be translated. The English Keyed file is also the template for translators.
