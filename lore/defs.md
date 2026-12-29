## `Could not find parent node named "X"`: no active mod defines that parent, or only one that loads later
<!-- hint defs: "RawPlant" -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `XML error: Could not find parent node named "RawPlant" for node "ThingDef".`

**Do:**

- Fix the `ParentName` if it is a typo.
- If the parent is from a mod or DLC that isn't active, which a vanilla-looking name can hide, add it as a dependency or put `MayRequire` on the child def.
- If the parent's mod is active but loads after yours, add it to `<loadAfter>`.

**Why:** `XmlInheritance` registers every node of every mod, after patches, before it resolves any `ParentName`. But `GetBestParentFor` accepts only a parent from the child's own mod or from one that loads earlier, and takes the latest of those.

## A ScenarioDef needs a `<surfaceLayer>`: inherit `ScenarioBase`
<!-- hint defs: <ScenarioDef\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `scenario has null part`, although every entry in `<parts>` is fine.

**Do:** use `ParentName="ScenarioBase"` (Core), which has the `<surfaceLayer>` and, for Odyssey, the matching `<li Class="ScenPart_PlanetLayer">` in `<parts>` with `MayRequire="Ludeon.RimWorld.Odyssey"`. Otherwise add both yourself. The layer, inside `<scenario>`:

```xml
<surfaceLayer>
  <def>SurfaceLayerFixed</def>
  <tag>Surface</tag>
  <layer>Surface</layer>
  <settingsDef>Surface</settingsDef>
  <hide>true</hide>
  <connections>
    <Orbit MayRequire="Ludeon.RimWorld.Odyssey"><zoomMode>ZoomOut</zoomMode></Orbit>
  </connections>
</surfaceLayer>
```

**Why:** `Scenario.ConfigErrors` goes through `AllParts`, which gives `playerFaction`, `surfaceLayer` and then the `parts`, and reports a null in any of them with the same message.

## `WorldComponent.FinalizeInit(false)` runs before the player faction exists: defer what needs it
<!-- hint cs: :\s*WorldComponent\b|\bFinalizeInit\(bool\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** on a new game, `Could not find player faction.` from `Faction.get_OfPlayer`, then a `NullReferenceException` in your code, below `WorldGenerator.GenerateWorld → World.FinalizeInit → WorldComponent.FinalizeInit`.

**Do:** split the content into two methods, each with a saved `bool` on the `WorldComponent` that says whether it is done:

1. Content that has to be visible when the player picks the landing site (`Page_SelectStartingSite`): generate it in `FinalizeInit(fromLoad)`, without `Faction.OfPlayer`, `Faction.OfPlayerSilentFail`, `Faction.PlayerGoodwill` or `faction.HostileTo(Faction.OfPlayer)`.
2. Content that needs the player faction or anything later: a method that returns if it is done or `Faction.OfPlayerSilentFail` is null, called every frame from `GameComponent.GameComponentUpdate`.

**Why:** a new game calls it from inside `WorldGenerator.GenerateWorld`, after factions and settlements are placed, but before the scenario creates the player faction. When loading a save, `FinalizeInit(true)` runs with the player faction present. `WorldComponentUpdate` is too late for the first kind: `World.WorldUpdate` draws the globe before it calls it.

The faction exists once `GenerateWorld` has returned, before the player picks a tile. `GameComponentUpdate` also runs while the landing page is open, so the second method can run there, before there is a map.

## The WorkTags value is `Constructing`; `Construction` is the WorkTypeDef
<!-- hint cs: \bWorkTags\.Construct -->
<!-- hint defs: <(workDisables|requiredWorkTags|disabledWorkTags)> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `ArgumentException: 'Mining, Construction, Hauling' is not a valid value for Verse.WorkTags`, and the def isn't loaded.

**Do:** in `BackstoryDef.workDisables`, `TraitDef.disabledWorkTags` and other fields of type `WorkTags`, write `<workDisables>Mining, Constructing, Hauling</workDisables>`, or one `<li>` for each. Check every name in a comma-separated list, since the error covers all of them at once. The values:

None, ManualDumb, ManualSkilled, Violent, Caring, Social, Commoner, Intellectual, Animals, Artistic, Crafting, Cooking, Firefighting, Cleaning, Hauling, PlantWork, Mining, Hunting, Constructing, Shooting, AllWork.

**Why:** only some `WorkTypeDef` names equal a tag, such as `Mining` and `Hauling`. Others don't: `Construction` has `Constructing`, `Growing` and `PlantCutting` have `PlantWork`, `Handling` has `Animals`, `Doctor` has `Caring`, and `Research` has `Intellectual`. The `<workTags>` of a `WorkTypeDef` lists its tags.

## FactionDef has no `pawnNameMaker`: get a name from `PawnBioAndNameGenerator.GenerateFullPawnName`
<!-- hint cs,defs,search: \bpawnNameMaker\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** for a name that fits the faction without generating a pawn, such as in a list of names for flavor:

```csharp
static string GenerateNpcName(Faction faction)
{
    var kind = faction.def.basicMemberKind ?? PawnKindDefOf.Villager;
    var gender = Rand.Bool ? Gender.Male : Gender.Female;
    return PawnBioAndNameGenerator.GenerateFullPawnName(
        kind.race, kind.GetNameMaker(gender),
        primaryCulture: faction.ideos?.PrimaryCulture, gender: gender).ToStringShort;
}
```

**Why:** `pawnNameMaker` is on `CultureDef`, and a faction's `PrimaryCulture` can be null. The method then takes a name from the game's name database. `FactionDef.factionNameMaker` names the faction, and `settlementNameMaker` its settlements.

A generated pawn is not a cheap source of a name: `Pawn.Destroy()` passes one that isn't a world pawn to `WorldPawns`.

## Override an inherited `<colorGenerator>` with `Inherit="False"`
<!-- hint defs: <colorGenerator\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** items of a ThingDef that inherits a `<colorGenerator>`, as from `ApparelArmorPowerBase`, get a random color. Or: `XML error: <options>... doesn't correspond to any field in type ColorGenerator_White`.

**Do:** replace the options with one white entry:

```xml
<colorGenerator Class="ColorGenerator_Options">
  <options Inherit="False">
    <li><only>(1,1,1)</only></li>
  </options>
</colorGenerator>
```

or replace the whole generator:

```xml
<colorGenerator Class="ColorGenerator_White" Inherit="False" />
```

**Why:**

- Without a `<colorGenerator>` of its own, the def inherits the parent's.
- Without `Inherit="False"` on the options, the entry is added to the parent's options.
- Without it on `ColorGenerator_White`, the class is replaced, but the parent's `<options>` stay, a field that this class doesn't have.

**Unverified:** replacing the whole generator follows from the inheritance code (`XmlInheritance.RecursiveNodeCopyOverwriteElements`), but wasn't tried in the game.

## A ThingDef's `<defName>` can't end in a digit
<!-- hint defs: <ThingDef\b[^>]*>\s*<defName>\w*\d</defName> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Config error in X: ends with a numerical digit, which is not allowed on ThingDefs.`

**Do:** end the name in letters, for example by appending `SMG`. The `<label>` can keep the number.

## Write a mod's own types with their namespace in Def fields of type `Type` and in `Class`
<!-- checked: 1.6, 1.7 -->

**Symptom:** for a field, `Could not find a type named X`, then possibly a `NullReferenceException` where the def is used, because the field stayed null. For a `Class` attribute, `ArgumentException: Could not find type named X from node …`, and the def isn't loaded.

**Do:** write `<li>MyMod.WorldDrawLayer_Radiation</li>` and `Class="MyMod.HediffCompProperties_X"`. It applies to every field of type `Type` or `List<Type>`, such as `PlanetLayerDef.worldDrawLayers`, `IncidentDef.workerClass`, `JobDef.driverClass` and `HediffDef.hediffClass`.

**Why:** `GenTypes.GetTypeInAnyAssembly` finds a name without a namespace only in these:

```
RimWorld, Verse, LudeonTK, Verse.AI, Verse.AI.Group, Verse.Sound, Verse.Grammar,
RimWorld.Planet, RimWorld.BaseGen, RimWorld.QuestGen, RimWorld.SketchGen, System
```

## Keep `[]{}` out of a def's `<label>`, also if your code replaces the tokens
<!-- hint defs: <label>[^<]*[\[\]{}] -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Config error in <DefName>: label contains illegal character(s): "[]{}". This can cause issues during grammar resolution.`, or a label or letter title that reads `{PAWN}`.

**Do:** use tokens such as `{PAWN}` only in the `<description>` or in letter text that is resolved at runtime. If a label really needs them, set `ignoreIllegalLabelCharacterConfigError` on the def.

**Why:** the label is checked when defs load, and menus and debug lists show it as it is.

## Some comps have no CompProperties class: give the bare `<compClass>`
<!-- hint defs: Class="CompProperties_ -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `System.ArgumentException: Could not find type named CompProperties_Foo from node …`. The def isn't loaded, so what uses it logs `Could not resolve cross-reference to Verse.ThingDef named X` or `Failed to find Verse.ThingDef named X`.

**Do:** look `CompProperties_Foo` up with the decompiler MCP (`search_types`), or in the assembly or defs of the mod that the comp is from. If it doesn't exist:

```xml
<comps>
  <li>
    <compClass>CompQuality</compClass>
  </li>
</comps>
```

**Why:** a comp without settings, like vanilla's `CompQuality`, doesn't need a properties class.

## Tie a NeedDef to a precept with `onlyIfCausedByIdeo` and `enablesNeeds`, without Harmony
<!-- hint cs,defs,search: \bonlyIfCausedByIdeo\b|<NeedDef\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** to give only the pawns whose ideoligion has a precept a need, with no bar for the others:

```xml
<NeedDef>
  <defName>MyNeed</defName>
  <needClass>MyMod.Need_MyNeed</needClass>
  <onlyIfCausedByIdeo>true</onlyIfCausedByIdeo>
  ...
</NeedDef>

<PreceptDef>
  <defName>MyPrecept_Required</defName>
  <enablesNeeds>
    <li>MyNeed</li>
  </enablesNeeds>
  ...
</PreceptDef>
```

If several precepts share the need but differ in, for example, how fast it falls, put `<enablesNeeds>` on each and check `pawn.Ideo.HasPrecept(...)` in `Need.NeedInterval` or `Need.ShowOnNeedList`.

Replace a postfix on `ShouldHaveNeed` or `AddOrRemoveNeedsAsAppropriate` that adds or removes the need, as in older mods, with these fields.

**Why:** `Pawn_NeedsTracker.ShouldHaveNeed` asks `pawn.Ideo.EnablesNeed(def)` when `onlyIfCausedByIdeo` is set, and `AddOrRemoveNeedsAsAppropriate` then adds and removes the need, also when the precepts change.

## Give a def created after loading a short hash, and enter it for `DefDatabase<T>.GetByShortHash`
<!-- hint cs,search: \bGetByShortHash\b|\bShortHashGiver\b|\bGiveShortHash\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `GetByShortHash` returns null for a def that was created in code, such as in a `[StaticConstructorOnStartup]` class, even if it was given a short hash with `ShortHashGiver.GiveShortHash`. Without a short hash, a second such `TerrainDef` makes saving and loading a map throw for a duplicate key.

**Do:** call `def.GiveShortHash()` (`ilyvion.Laboratory.Extensions`, ilyvion's Laboratory 0.38.0) after adding the def to its `DefDatabase`. Without the Laboratory, call the private `ShortHashGiver.GiveShortHash` with the set of the def type in `takenHashesPerDeftype`, and then set the def in the private `DefDatabase<T>.defsByShortHash`, all through `Publicize`.

- Use the topmost def class that isn't abstract as the type, such as `ThingDef` for a class derived from it. The game keeps short hashes only for those.
- Set `shortHash` to 0 first on a def that is a copy of another one, since the copy has the original's.
- Defs added in time for `ShortHashGiver.GiveAllShortHashes`, such as implied defs, need none of this.
- Don't call `DefDatabase<T>.InitializeShortHashDictionary` in place of setting the one def: it also enters defs without a short hash, under 0.

**Why:** `GiveAllShortHashes` runs once while the game loads, before the static constructors, and is the only caller of `InitializeShortHashDictionary`, which fills the dictionary. `DefDatabase<T>.Add` does neither. Roofs, deep resources, rivers, roads, tile mutators and biomes are looked up with `GetByShortHash`; terrain and compressed things such as rocks have lookups of their own, made from `AllDefs`.

## After adding a TerrainDef in code, call `WealthWatcher.ResetStaticData()`, or counting wealth throws
<!-- hint cs,search: \bDefDatabase<TerrainDef>\.Add\b|\bnew TerrainDef\b|\bcachedTerrainMarketValue\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** an `IndexOutOfRangeException` in `WealthWatcher.CalculateWealthFloors`, over and over, on a map that has terrain whose def was created in code, such as in a `[StaticConstructorOnStartup]` class.

**Do:** call the public `WealthWatcher.ResetStaticData()` once, after all such defs are in `DefDatabase<TerrainDef>`. The defs also need a short hash, as in the entry about `GetByShortHash`. Terrain defs from XML, and implied ones, need neither.

**Why:** `CalculateWealthFloors` looks up each cell's market value in an array with one place for each terrain def's `index`. `ResetStaticData` makes that array. The game calls it in `PlayDataLoader.ResetStaticDataPost`, before the static constructors, so the index of a def added later is past the end. A failed count doesn't update the time of the last one, so each later use of the map's wealth counts and throws again.

## Defs loaded from XML keep their field initializers: `RecipeDef.fixedIngredientFilter` is never null
<!-- hint cs,search: \bfixedIngredientFilter\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** to mimic a missing XML tag in a test, leave the field at the value that `new SomeDef()` gives it. Setting it to `null` builds a def that the game never produces.

A recipe without `<fixedIngredientFilter>` has an empty filter, which allows nothing. That is also the case for a recipe from `RecipeDefGenerator` whose ingredients are all fixed, since it fills the filter only for ingredients made of stuff.

**Why:** the loader (`DirectXmlToObjectNew`) creates defs with their constructor, which runs the initializers. `Bill.IsFixedOrAllowedIngredient` calls `recipe.fixedIngredientFilter.Allows(thing)` without a null check. Vanilla accepts an ingredient if a slot with `IngredientCount.IsFixedIngredient` (a filter that allows exactly one def) allows it, and otherwise only if both `fixedIngredientFilter` and the bill's own `ingredientFilter` do.
