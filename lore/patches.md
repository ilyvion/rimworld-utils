## To patch every def of a kind, use an XPath without a `defName`
<!-- hint patches: defName\s*=\s*" -->

**Symptom:** `Failed to find <named def>`.

**Do:** for all storytellers, all animals and the like, use `<xpath>/Defs/StorytellerDef/comps</xpath>` with `PatchOperationAdd`. Name one, as in `Defs/StorytellerDef[defName="Cassandra"]/comps`, only when you mean that def.

**Why:** a named lookup fails if no active mod or DLC has that def. One without a name also covers other mods' defs. Load order doesn't decide what is found, since all mods' XML is merged before any patch runs.

## `PatchOperationAdd` targets the list, not `list/li`
<!-- hint patches: <xpath>[^<]*/li</xpath> -->

**Do:** `<xpath>/Defs/X/comps</xpath>` with `<value><li Class="..."/></value>`.

**Why:** the value is added inside the node that the XPath finds. `comps/li` adds it inside an existing entry, or fails if there is none.

## Match mods by package ID with `PatchOperationFindModById`, not by name
<!-- hint patches: PatchOperationFindMod\b -->

**Do:** in projects with `<UseLaboratory>true</UseLaboratory>`, make a patch conditional on a mod or DLC with `ilyvion.Laboratory.PatchOperationFindModById` and its package ID (`<li>ludeon.rimworld.odyssey</li>`). It has the same `mods`, `match` and `nomatch` fields as vanilla's `PatchOperationFindMod`, plus `<requireAll>true</requireAll>` (Laboratory 0.35.0 and later) to apply `match` only when all of the listed mods are active. By default, any one of them is enough.

**Why:** `PatchOperationFindMod` compares the mod's display name, which can change.

## The root element of a file in `Patches/` is `<Patch>`, not `<Patches>`
<!-- hint patches: <Patches> -->

**Symptom:** none of a file's patches do anything. The log has `Unexpected document element in patch XML; got Patches, expected 'Patch'`, which doesn't name the mod.

**Do:** use one `<Patch>` around all `<Operation>` elements.

**Why:** the game skips the whole file otherwise.
