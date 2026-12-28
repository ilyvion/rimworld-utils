## When a custom WorldObject is held in your own collection, scribe it as a Reference, not Deep — and never override its ID
<!-- hint cs: :\s*WorldObject\b -->

If you subclass `WorldObject` and also keep your objects in your own `Dictionary`/`List` on a GameComponent/WorldComponent, that collection must scribe them with `LookMode.Reference`, NOT `LookMode.Deep`. `Find.WorldObjects` already deep-saves every live WorldObject; deep-saving again from your collection throws `<TypeName> was already deepsaved at .` (a warning, ×N per object, attributed to your mod). Reference scribing works because WorldObject implements `ILoadReferenceable` (`GetUniqueLoadID()` returns `"WorldObject_" + ID`).

Also: `WorldObjectMaker.MakeWorldObject` already assigns a globally-unique `obj.ID` via `Find.UniqueIDsManager.GetNextWorldObjectID()`. Do NOT overwrite `army.ID` with your own counter — it collides with other world objects' IDs and breaks reference resolution on load. Use the maker-assigned `obj.ID` as your dictionary key so the key matches what reference-scribing resolves against.

*Why it's tricky:* the object saves and loads fine in a fresh session (no error until the SECOND save of the same live object), and the error is only a yellow warning, so it's easy to miss until savegames start corrupting army references.

## Static caches and Sustainers leak across exit-to-menu + load; reset them in a GameComponent FinalizeInit
<!-- hint cs: \bstatic (readonly )?(Dictionary|List|HashSet)<(Pawn|Thing|Map|Faction|int)\b[^\n(]*> \w+\s*(;|=(?!>)) -->

Any `static` Dictionary/List/HashSet you use as a transient cache (pawn→leader maps, pending-event queues, rolling counters, letter digests, portrait caches) is NOT cleared when the player exits to the main menu and loads a different save — statics live for the whole process. Result: a prior game's state leaks into the new one. The classic symptom is recycled `thingIDNumber`s resolving to a stale cached entry, or per-world-tile keys injecting content onto the wrong map.

Recipe with ilyvion's Laboratory (0.37.0 or later): put `[ClearOnGameEnd]` on the static field, or keep the value in a `static readonly GameScoped<T>`, which creates it again for each game. Both are cleared when the player goes to the main menu or loads a save. `[ClearOnGameEnd]` empties collections, arrays and anything else with a public `void Clear()`, and sets other fields to their default value, not to their initializer's.

Recipe without it: give each such cache a `public static void Reset()`/`Clear()` and call them all from a `GameComponent.FinalizeInit()` (which runs on every load AND new game). Wrap each in its own try/catch so one failure doesn't skip the rest.

Separately: a `Sustainer` (looping sound, e.g. an ambient hum on a special pawn) created with `MaintenanceType.None`, the default of `SoundInfo.InMap`, must be explicitly `.End()`-ed when its owner dies/despawns — it does NOT auto-stop just because the pawn is gone, and the audio keeps playing/leaking. With `PerTick`, `PerTickRare` or `PerFrame` it ends by itself once nothing calls `Maintain()` on it anymore. Pair sustainer ownership with the same cleanup path that removes the pawn's cached state. Check `sustainer.Ended` before calling `.End()`.

*Why it's tricky:* both bugs are invisible in a single continuous play session (the only one most testing covers) and only manifest on the second loaded game or after a boss dies — easy to ship.

## Natural rock and chunks can't be saved by reference — save their cell and def
<!-- hint cs: \bScribe_References\.Look\(ref \w*([tT]hing|[rR]ock|[cC]hunk|[mM]ineable|[tT]arget)\w* -->
<!-- hint cs,search: saveCompressible|Compressib -->

Things whose def has `saveCompressible` set (natural rock, rock chunks) are usually written to the map's compressed grid instead of being saved individually, so a `Scribe_References` reference to one can't be resolved after loading. They are only saved individually in some cases (`CompressibilityDeciderUtility.IsSaveCompressible`), such as when they're damaged, designated or reserved.

Save the thing's cell and def instead, and look it up with `map.thingGrid.ThingsListAtFast(cell)` once the map has finished loading. Compressed things aren't on the map yet in `PostLoadInit`.

*Why it's tricky:* a reference to a rock that happens to be designated or damaged when the game is saved loads fine, so a test with such a rock passes.

## An object whose ExposeData throws while loading is null or half loaded, depending on the pass
<!-- hint cs,search: \b(DoAllPostLoadInits|ResolveAllCrossReferences|SaveableFromNode)\b -->

`ExposeData` runs in three passes when loading, and Scribe catches and logs exceptions in all of them:

- `LoadingVars`: `Scribe_Deep.Look` gives `null`.
- `ResolvingCrossRefs` and `PostLoadInit`: the object stays where it is, half loaded.

If a half-loaded object is unsafe to use, save it through a wrapper `IExposable` that calls the object's `ExposeData()` itself in a try/catch and marks it as unusable when any pass throws. `SavedManagerRun` in Colony Manager Redux does this.
