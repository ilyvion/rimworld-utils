## `Could not find parent node named "X"` means that no active mod defines that parent
<!-- hint defs: "RawPlant" -->

**Symptom:** `Could not find parent node named "RawPlant"`.

**Do:** fix the `ParentName` if it is a typo. If the parent is from a mod or DLC that isn't active, which a vanilla-looking name can hide, add it as a dependency or put `MayRequire` on the child def.

**Why:** `XmlInheritance` registers every node of every mod, after patches, before it resolves any `ParentName`. Load order doesn't matter.

## A ScenarioDef needs a `<surfaceLayer>`: inherit `ScenarioBase`
<!-- hint defs: <ScenarioDef\b -->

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

**Symptom:** on a new game, `Could not find player faction.` from `Faction.get_OfPlayer`, then a `NullReferenceException` in your code, below `WorldGenerator.GenerateWorld → World.FinalizeInit → WorldComponent.FinalizeInit`.

**Do:** split the content into two methods, each with a saved `bool` on the `WorldComponent` that says whether it is done:

1. Content that has to be visible when the player picks the landing site (`Page_SelectStartingSite`): generate it in `FinalizeInit(fromLoad)`, without `Faction.OfPlayer`, `Faction.OfPlayerSilentFail`, `Faction.PlayerGoodwill` or `faction.HostileTo(Faction.OfPlayer)`.
2. Content that needs the player faction or anything later: a method that returns if it is done or `Faction.OfPlayerSilentFail` is null, called every frame from `GameComponent.GameComponentUpdate`.

**Why:** a new game calls it from inside `WorldGenerator.GenerateWorld`, after factions and settlements are placed, but before the scenario creates the player faction. When loading a save, `FinalizeInit(true)` runs with the player faction present. `WorldComponentUpdate` is too late for the first kind: the player has already seen the globe. By the time `Faction.OfPlayer` exists, the player has picked a tile, so no single hook covers both.

## The WorkTags value is `Constructing`; `Construction` is the WorkTypeDef
<!-- hint cs: \bWorkTags\.Construct -->
<!-- hint defs: <(workDisables|requiredWorkTags|disabledWorkTags)> -->

**Symptom:** `ArgumentException: 'Mining, Construction, Hauling' is not a valid value for Verse.WorkTags`.

**Do:** in `BackstoryDef.workDisables`, `TraitDef.disabledWorkTags` and other fields of type `WorkTags`, write `<workDisables>Mining, Constructing, Hauling</workDisables>`. Check every name in the list, since the error covers all of them at once. The values on 1.6:

None, ManualDumb, ManualSkilled, Violent, Caring, Social, Commoner, Intellectual, Animals, Artistic, Crafting, Cooking, Firefighting, Cleaning, Hauling, PlantWork, Mining, Hunting, Constructing, Shooting, AllWork.

**Why:** most `WorkTypeDef` names equal a tag, but not `Construction` (`Constructing`) and `Plant` (`PlantWork`).

## FactionDef has no `pawnNameMaker`: generate a temporary pawn to get a name for a faction
<!-- hint cs,defs,search: \bpawnNameMaker\b -->

**Do:** for a name that fits the faction without a pawn that stays, such as in a list of names for flavor:

```csharp
static string GenerateNpcName(Faction faction)
{
    var kind = faction.def.basicMemberKind ?? PawnKindDefOf.Villager;
    var pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(
        kind, faction, PawnGenerationContext.NonPlayer,
        forceGenerateNewPawn: true, allowDead: false, allowDowned: false));
    string name = pawn.LabelShortCap;
    if (Find.WorldPawns.Contains(pawn))
        Find.WorldPawns.RemovePawn(pawn);
    pawn.Destroy();
    return name;
}
```

**Why:** `pawnNameMaker` is on `CultureDef`, and `faction.ideos?.PrimaryCulture?.pawnNameMaker` can be null. `FactionDef.factionNameMaker` makes names of factions and settlements.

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

**Symptom:** `Config error in X: ends with a numerical digit, which is not allowed on ThingDefs.`

**Do:** end the name in letters, for example by appending `SMG`. The `<label>` can keep the number.

## In a WorldComponent, use `world`, not `Find.World`, which can be the previous world
<!-- hint cs: \bFinalizeInit\(bool\b -->

**Symptom:** the content that a mod generates is missing from the world after the player goes back from the world preview and generates another one. The first world is fine, and there is no error.

**Do:** use the component's public `world` field, never `Find.World` or `Find.WorldGrid`:

```csharp
public override void FinalizeInit(bool fromLoad)
{
    base.FinalizeInit(fromLoad);
    if (!generated)
    {
        var grid = world.grid;
        int seed = world.info.Seed;
        // ... generate ...
    }
}
```

**Why:** `FinalizeInit(false)` runs while the new world is `Current.CreatingWorld`. `Find.World` returns `Current.Game.World` if it isn't null, and `Current.CreatingWorld` only otherwise. On the first generation it is null; on later ones it is the previous world, so tile IDs and the seed are the old planet's.

## Write a mod's own types with their namespace in Def fields of type `Type` and in `Class`

**Symptom:** `Could not find a type named X`, then a `NullReferenceException` in `ConfigErrors()` of the def or during world generation, because the field stayed null.

**Do:** write `<li>MyMod.WorldDrawLayer_Radiation</li>` and `Class="MyMod.HediffCompProperties_X"`. It applies to every field of type `Type` or `List<Type>`, such as `PlanetLayerDef.worldDrawLayers`, `IncidentDef.workerClass`, `JobDef.driverClass` and `HediffDef.hediffClass`.

**Why:** `GenTypes.GetTypeInAnyAssembly` finds a name without a namespace only in these:

```
RimWorld, Verse, LudeonTK, Verse.AI, Verse.AI.Group, Verse.Sound, Verse.Grammar,
RimWorld.Planet, RimWorld.BaseGen, RimWorld.QuestGen, RimWorld.SketchGen, System
```

## Keep `[]{}` out of a def's `<label>`, also if your code replaces the tokens
<!-- hint defs: <label>[^<]*[\[\]{}] -->

**Symptom:** `Config error in <DefName>: label contains illegal character(s): "[]{}". This can cause issues during grammar resolution.`, or a label or letter title that reads `{PAWN}`.

**Do:** use tokens such as `{PAWN}` only in the `<description>` or in letter text that is resolved at runtime. If a label really needs them, set `ignoreIllegalLabelCharacterConfigError` on the def.

**Why:** the label is checked when defs load, and menus and debug lists show it as it is.

## Some comps have no CompProperties class: give the bare `<compClass>`
<!-- hint defs: Class="CompProperties_ -->

**Symptom:** `System.ArgumentException: Could not find type named CompProperties_Foo from node …`, and `No ThingDef named X found` wherever the def is used, since it wasn't registered.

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

If several precepts share the need but differ in, for example, how fast it falls, put `<enablesNeeds>` on each and check `HasPrecept(...)` in `Need.NeedInterval` or `Need.ShouldShow`.

Replace a postfix on `ShouldHaveNeed` or `AddOrRemoveNeedsAsAppropriate` that adds or removes the need, as in older mods, with these fields.

**Why:** `Pawn_NeedsTracker.ShouldHaveNeed` asks `pawn.Ideo.EnablesNeed(def)` when `onlyIfCausedByIdeo` is set, and `AddOrRemoveNeedsAsAppropriate` then adds and removes the need, also when the precepts change.

## Defs loaded from XML keep their field initializers: `RecipeDef.fixedIngredientFilter` is never null
<!-- hint cs,search: \bfixedIngredientFilter\b -->

**Do:** to mimic a missing XML tag in a test, leave the field at the value that `new SomeDef()` gives it. Setting it to `null` builds a def that the game never produces.

A recipe without `<fixedIngredientFilter>` has an empty filter, which allows nothing. That is also the case for a recipe from `RecipeDefGenerator` whose ingredients are all fixed, since it fills the filter only for ingredients made of stuff.

**Why:** the loader (`DirectXmlToObject.ObjectFromXml`) creates defs with `Activator.CreateInstance`, which runs the initializers. `Bill.IsFixedOrAllowedIngredient` calls `recipe.fixedIngredientFilter.Allows(thing)` without a null check. Vanilla accepts an ingredient if a slot with `IngredientCount.IsFixedIngredient` (a filter that allows exactly one def) allows it, and otherwise only if `fixedIngredientFilter` does.
