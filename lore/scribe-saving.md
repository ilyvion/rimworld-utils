## Save your own collection of WorldObjects with `LookMode.Reference`, and never set their ID
<!-- hint cs: :\s*WorldObject\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** in dev mode, a warning, `<TypeName> was already deepsaved at .`, for each object on every save. After loading, two copies of each object, or references to the wrong one.

**Do:** in a GameComponent or WorldComponent that also holds the objects, use `LookMode.Reference`, not `LookMode.Deep`. Use the `obj.ID` that `WorldObjectMaker.MakeWorldObject` sets as the key of a dictionary, and don't replace it with a counter of your own.

**Why:** `Find.WorldObjects` already saves every world object that was added to it, except those whose def has `<saved>false</saved>`. A reference is resolved by `GetUniqueLoadID()`, which is `"WorldObject_" + ID`, so an ID that another object also has breaks it.

## Reset static caches between games: they keep the data of the previous one
<!-- hint cs: \bstatic (readonly )?(Dictionary|List|HashSet)<(Pawn|Thing|Map|Faction|int)\b[^\n(]*> \w+\s*(;|=(?!>)) -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** after the player goes to the main menu and loads another save, data of the first game appears in it. For example, a `thingIDNumber` finds an old entry, or a world tile's content is put on the wrong map.

**Do:** with ilyvion's Laboratory 0.37.0 or later, put `[ClearOnGameEnd]` on the static field, or keep the value in a `static readonly GameScoped<T>`, which creates it again for each game. Both are cleared when the player goes to the main menu or loads a save. `[ClearOnGameEnd]` empties collections, arrays and anything else with a public `void Clear()`, and sets other fields to their default value, not to their initializer's.

Without it, give each cache a method that clears it, and call them all from a `GameComponent.FinalizeInit()`, which runs for new and loaded games. Catch and log exceptions for each, so that one doesn't stop the rest.

**Why:** static fields live as long as the process.

## End a Sustainer with `MaintenanceType.None` when its owner is gone
<!-- checked: 1.6, 1.7 -->

**Symptom:** a looping sound goes on after its pawn or building is gone, also in the next game.

**Do:** call `sustainer.End()` where the owner's other state is cleaned up, if `sustainer.Ended` is false.

**Why:** `None` is the default of `SoundInfo.InMap`. With `PerTick`, `PerTickRare` or `PerFrame`, the sustainer ends by itself once nothing calls `Maintain()` on it.

## Natural rock and chunks can't be saved by reference: save their cell and def
<!-- hint cs: \bScribe_References\.Look\(ref \w*([tT]hing|[rR]ock|[cC]hunk|[mM]ineable|[tT]arget)\w* -->
<!-- hint cs,search: saveCompressible|Compressib -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a `Scribe_References` reference to a rock or chunk is null after loading, but not for a damaged or designated one, so a test with such a rock passes.

**Do:** save the thing's cell and def, and look it up with `map.thingGrid.ThingsListAtFast(cell)` once the map has finished loading. In `PostLoadInit`, compressed things aren't on the map yet.

**Why:** things whose def has `saveCompressible` are usually written to the map's compressed grid instead of being saved individually. `CompressibilityDeciderUtility.IsSaveCompressible` makes exceptions, such as for things that are damaged, designated or reserved.

## An object whose `ExposeData` throws while loading is null or half loaded, depending on the pass
<!-- hint cs,search: \b(DoAllPostLoadInits|ResolveAllCrossReferences|SaveableFromNode)\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** if a half-loaded object is unsafe to use, save it through a wrapper `IExposable` that calls the object's `ExposeData()` itself in a try/catch, and marks it as unusable when any pass throws. `SavedManagerRun` in Colony Manager Redux does this.

**Why:** `ExposeData` runs in three passes when loading, and Scribe catches and logs exceptions in all of them:

- `LoadingVars`: `Scribe_Deep.Look` gives `null`.
- `ResolvingCrossRefs` and `PostLoadInit`: the object stays where it is, half loaded.
