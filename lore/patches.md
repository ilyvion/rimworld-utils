## Wide patches: use wildcard XPath, not named-defName lookup
<!-- hint patches: defName\s*=\s*" -->

For "patch every storyteller" / "every animal" use `<xpath>/Defs/StorytellerDef/comps</xpath>` with `PatchOperationAdd`. Use a named lookup like `Defs/StorytellerDef[defName="Cassandra"]/comps` only when you mean that one def.

*Why it's tricky:* all mods' XML is merged into one document before any patch runs, so mod load order doesn't decide whether a named def is found. A named lookup fails (`Failed to find <named def>`) only when no such def exists among the active mods — a typo, or a def from an inactive DLC/mod. A wildcard also covers defs added by other mods, and never breaks on a missing name.

## `PatchOperationAdd` targets the list parent, not `list/li`
<!-- hint patches: <xpath>[^<]*/li</xpath> -->

`<xpath>/Defs/X/comps</xpath>` + `<value><li Class="..."/></value>` ✓. Targeting `comps/li` either fails or appends in the wrong place when the list is empty.

*Why it's tricky:* it feels natural to "point at where the new li goes" but XPath Add wants the parent and the new node as the value.

## Match mods by package ID, not by name
<!-- hint patches: PatchOperationFindMod\b -->

To make a patch conditional on a mod or DLC, use `ilyvion.Laboratory.PatchOperationFindModById` with the package ID (`<li>ludeon.rimworld.odyssey</li>`) in projects with `<UseLaboratory>true</UseLaboratory>`, rather than vanilla `PatchOperationFindMod`, which matches the mod's display name. It takes the same `mods`/`match`/`nomatch` fields, plus `<requireAll>true</requireAll>` (Laboratory 0.35.0 and later) to apply `match` only when all of the listed mods are active; by default, any one of them is enough.

## A Patches/ file's root element must be &lt;Patch&gt; (singular), not &lt;Patches&gt;
<!-- hint patches: <Patches> -->

Every XML file under a mod's `Patches/` folder must have `<Patch>` as its single root element (wrapping `<Operation>` entries). Using the plural `<Patches>` makes RimWorld reject the **entire file** at load with:

```
Unexpected document element in patch XML; got Patches, expected 'Patch'
```

*Why it's tricky:* the error is attributed to `[RimWorld]` (Verse's `LoadedModManager` does the parse), not the mod, so it's easy to misclassify as unrelated. The whole file is silently dropped — every PatchOperation in it just never runs, with no per-operation error — so the symptom is "my patches do nothing" rather than a crash. The folder is plural (`Patches/`) which baits the plural root tag. Fix is the one-line root + closing tag rename to `<Patch>`/`</Patch>`.
