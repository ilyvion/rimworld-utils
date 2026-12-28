## Give an inedible plant `<preferability>NeverForNutrition</preferability>`, not `RawBad`
<!-- hint defs: <preferability>RawBad -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Config error in Plant_X: Nutrition == 0 but preferability is RawBad instead of NeverForNutrition`.

**Do:** use `NeverForNutrition`, or give the plant a `<Nutrition>` above 0 in `<statBases>` if it is edible. `RawBad` is for plants that are edible but unappealing.

## Pass `stuff` to `PlaceBlueprintForBuild` only if the def is `MadeFromStuff`
<!-- hint cs,search: \bPlaceBlueprintForBuild\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** two errors from the game, which doesn't name your mod. The blueprint is still placed:

```
Got AdjustedCostList for Campfire with stuff WoodLog but is not MadeFromStuff.
MakeThing error: Frame_Campfire is not madeFromStuff but stuff=WoodLog. Setting to null.
```

**Do:** before `GenConstruct.PlaceBlueprintForBuild(def, cell, map, rot, faction, stuff)`:

```csharp
if (!def.MadeFromStuff)
    stuff = null;
else
    stuff ??= GenStuff.DefaultStuffFor(def);
```

**Why:** many buildings have a fixed material, even those that look as if they were made of wood, such as Campfire, TorchLamp, FueledStove and Hopper. Workbenches differ: smithies, stoves, TableMachining and FabricationBench have fixed materials, while TableButcher, TableStonecutter, the tailoring benches and the research benches are made from stuff.

## Before `Zone.AddCell`, check that everything in the cell has `def.CanOverlapZones`
<!-- hint cs,search: \b[zZ]one\w*\.AddCell\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Added zone over zone-incompatible thing X`, and the zone has fewer cells than you gave it.

**Do:**

```csharp
static bool CanAddZone(IntVec3 cell, Map map)
{
    foreach (var thing in cell.GetThingList(map))
    {
        if (!thing.def.CanOverlapZones)
            return false;
    }
    return map.zoneManager.ZoneAt(cell) == null;
}
```

**Why:** `AddCell` makes the same check of the things, logs the error and returns without adding the cell. It doesn't check for another zone, whose entry in the zone grid it overwrites.

`CanOverlapZones` is false for buildings that are impassable, have a surface (tables), hold plants, are storage or have `<canOverlapZones>false</canOverlapZones>`, and for their blueprints and frames. Items, plants and other buildings can overlap zones. `c.GetEdifice(map) == null` isn't the same check: it misses blueprints, and rejects buildings that can overlap.

## A frame with a WorkToBuild of 0 can fail forever for a builder with low Construction skill
<!-- hint cs,search: \bPlaceNoCostFrame\b|\bWorkToBuild\b -->
<!-- hint defs: <WorkToBuild>0< -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** 'Construction botched' appears over a free building again and again. Nothing is logged.

**Do:** if a mod lets unskilled pawns build such things, complete the frame instead:

```csharp
[HarmonyPatch(typeof(Frame), nameof(Frame.FailConstruction))]
public static class Patch_Frame_FailConstruction_ZeroWork
{
    public static bool Prefix(Frame __instance, Pawn worker)
    {
        if (__instance.WorkToBuild > 0f)
            return true;
        __instance.CompleteConstruction(worker);
        return false;
    }
}
```

**Why:** the tick action of `JobDriver_ConstructFinishFrame` fails if `Rand.Value < 1f - Mathf.Pow(statValue, num / workToBuild)`, for builders of the player's faction. `statValue` is `ConstructSuccessChance`, below 1 for low skill, and `num` is the work of this tick. With no work to do, the exponent is infinite, the power is 0, and the check always fails, before `workDone` increases. `FailConstruction` destroys the frame, the blueprint comes back, and the job starts over. For a skilled builder, `statValue` is exactly 1 and the power is 1, so it never fails.

A blueprint without material costs (`TotalMaterialCost().Count == 0`: no cost list, not made from stuff) becomes a frame through `WorkGiver_ConstructDeliverResourcesToBlueprints.NoCostFrameMakeJobFor`, which gives the job `PlaceNoCostFrame`, and `Toils_Construct.MakeSolidThingFromBlueprintIfNecessary`. Vanilla's `SleepingSpot` and `DoubleSleepingSpot` have a `WorkToBuild` of 0 (from `SleepingSpotBase` in `Buildings_Furniture.xml`).

**Unverified:** the loop follows from the decompiled code, but was not reproduced in the game.

## To make a hediff stronger with each event, raise its severity instead of adding it again
<!-- hint cs: \bAddHediff\( -->
<!-- checked: 1.6, 1.7 -->

**Do:** for something like a kill counter that changes its label and bonuses, call `HealthUtility.AdjustSeverity(pawn, def, 1f)`, or:

```csharp
var hediff = pawn.health.hediffSet.GetFirstHediffOfDef(def);
if (hediff != null)
{
    hediff.Severity += 1f;
}
else
{
    hediff = HediffMaker.MakeHediff(def, pawn);
    hediff.Severity = 1f;
    pawn.health.AddHediff(hediff);
}
```

In the HediffDef, define `<stages>` with a `<minSeverity>` (such as 0, 3, 7), a `<label>` and `statOffsets` each. The health tab then has one entry whose stage follows the severity. The setter of `Severity` keeps it between `def.minSeverity` and `def.maxSeverity`.

**Why:** `HediffSet.AddDirect` calls `TryMergeWith` on each hediff that the pawn has. The base method merges one of the same def on the same body part: it adds the new severity (the def's `initialSeverity` unless you set it) and resets `ageTicks` to 0. Some classes, such as `Hediff_Injury` and `Hediff_DarknessExposure`, refuse in some or all cases, which gives an entry for each call.

## Don't change a collection that a getter returns: `ThingsOfDef` and `ThingsInGroup` are internal lists
<!-- hint cs: \b(var|List<Thing>) \w+ =[^;]*\b(ThingsOfDef|ThingsInGroup)\([^()]*\); -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** an `InvalidCastException` far away, in code that casts the things of a group, for example for a Blueprint in the group of Corpses. Or an exception or skipped elements while going through the list.

**Do:** only read it, or copy it first: `var copy = new List<Thing>(map.listerThings.ThingsOfDef(def));`. For any collection from a property or method, assume the same unless you have checked. Read the getter with the decompiler MCP (`get_decompiled_source`): one that returns a field hands out the game's own list.

**Why:** nothing in a signature shows who owns the collection. Adding to or removing from `listerThings`' lists breaks its groups. For a def or group without things, the getters return one shared static empty list, so an addition shows up in all of them.

**Unverified:** the `InvalidCastException` follows from the code. Adding a thing to a group's list in a running game would confirm it.

## For an NPC group that travels the world map, subclass `Caravan`, not `WorldObject`
<!-- hint cs: :\s*(Caravan|WorldObject)\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** add a `WorldObjectDef` with your subclass in `<worldObjectClass>`. Copy the icon textures, `<useDynamicDrawer>` and the `<inspectorTabs>` that you want from vanilla's `Caravan` def. Create it like `CaravanMaker.MakeCaravan` does:

```csharp
var army = (YourArmy)WorldObjectMaker.MakeWorldObject(MyDefOf.YourArmy);
army.Tile = startTile;
army.SetFaction(faction);
Find.WorldObjects.Add(army);
foreach (var pawn in pawns)
{
    army.AddPawn(pawn, addCarriedPawnToWorldPawnsIfAny: true);
    if (!pawn.IsWorldPawn())
        Find.WorldPawns.PassToWorld(pawn);
}
army.SetUniqueId(Find.UniqueIDsManager.GetNextCaravanID());
army.pather.StartPath(targetTile, new YourArrivalAction(), repathImmediately: true);
```

Give the pawns food for the journey. Hunger and malnutrition work as in a player's caravan, which also rests at night, and stops when it carries too much or when all its owners are downed or in a mental state. Set `army.Name` for a label other than the def's.

**Why:** `Caravan` already has smooth movement (`Caravan_Tweener.TweenedPos`; override `DrawPos` to add to it), faction colors, inventory, and saving of the pawns and the path. `Caravan.TickInterval` handles needs for every faction, and `WorldPawns` doesn't mothball caravan members.

## Move a floating thing on z, not y: y is the draw order
<!-- hint cs: override void DrawAt\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a thing that bobs up and down flickers, in front of and behind pawns and motes, instead of floating.

**Do:**

```csharp
protected override void DrawAt(Vector3 drawLoc, bool flip = false)
{
    drawLoc.x += Mathf.Sin(bobPhase * 0.7f) * 0.12f;
    drawLoc.z += 0.6f + Mathf.Sin(bobPhase) * 0.18f;
    Graphic.Draw(drawLoc, flip ? Rotation.Opposite : Rotation, this);
}
```

- Override `DrawAt`, not `DrawPos`, which labels, selection brackets, culling and holders also use.
- Choose the `altitudeLayer` that the thing belongs in, such as `MoteOverhead` above pawns, and leave y alone.
- Don't use `category` `Item` for something that is only visual: `Thing.TrueCenter` then goes through `ItemCenterAt`, which moves it when another item is in the cell. Use `Projectile` or `Ethereal`.

**Why:** the camera looks straight down the y axis, and `def.Altitude`, `AltitudeLayer` and `ToVector3ShiftedWithAltitude` put the draw order into y. Up on the screen is +z. Vanilla's falling things move the same way: `Skyfaller.GetDrawPositionAndRotation` uses `zPositionCurve`.

**Unverified:** that moving on y causes the flicker through the draw order was not confirmed in the game.

## `TryAttachFire` works only on pawns: use `FireUtility.TryStartFireIn` for anything else
<!-- hint cs,search: \bTryAttachFire\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** an item, plant or building doesn't catch fire, without an error.

**Do:** start a fire in its cell: `FireUtility.TryStartFireIn(item.Position, item.Map, fireSize, instigator);`. It returns false without starting one if the cell already has a fire, so it can be called every tick, and also if nothing there can burn or filth there doesn't allow fire.

**Why:** the extension method `FireUtility.TryAttachFire` returns early if `CanEverAttachFire()` is false, which requires `ThingCategory.Pawn`, a flammable def and `CompAttachBase`. A fire in a cell damages one random flammable thing there at a time (`Fire.DoComplexCalcs`), so not necessarily yours first.

## A WorldObject's ID is `ID`, not `loadID`; a PlanetTile's is `tileId`, not `TileID`
<!-- hint cs,search: \bTileID\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** use `obj.ID` as the key for world objects, and never set it: `WorldObjectMaker.MakeWorldObject` gets it from `Find.UniqueIDsManager.GetNextWorldObjectID()`. For a tile, use `tile.tileId`, or `(int)tile`, and `tile.Valid` (`tileId >= 0`) to check it.

**Why:** some other types do have a `loadID`. From 1.6, a tile is the readonly struct `PlanetTile`, not an int. It converts implicitly to and from `int`, so older code that treats `settlement.Tile` as an int still compiles, but loses the layer: an int becomes a tile on the surface.

## Comps don't tick unless the ThingDef has a `<tickerType>`
<!-- hint cs: override void CompTick(Rare|Long)?\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `CompTick()` or `CompTickRare()` never runs, without an error. `PostSpawnSetup` and drawing work.

**Do:** set `<tickerType>Rare</tickerType>` on the ThingDef for `CompTickRare`, `Long` for `CompTickLong`, or `Normal` for `CompTick`.

**Why:** `Thing.DoTick` calls `Tick`, `TickRare` or `TickLong` by the def's `tickerType`, and none of them for `Never`, the default.

## Natural ground rejects filth whose `<placementMask>` has `Terrain`
<!-- hint defs: <(filthAcceptanceMask|placementMask)> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `FilthMaker.TryMakeFilth` returns false on sand, soil or grass, without an error.

**Do:** for filth that can be on natural ground and on floors, leave `<placementMask>` out, as `Filth_Blood` does. Adding flags only restricts it further: `Terrain` with `Unnatural` is still rejected on natural ground.

**Why:** the mask lists what kind of filth it is, not where it can go, and the terrain has to accept **every** flag, including the `additionalFlags` passed to `TryMakeFilth`:

- `<filth><placementMask>`: `Terrain` (made of terrain, such as dirt), `Natural`, `Unnatural` or `Pawn`. The default is `Unnatural`.
- `<filthAcceptanceMask>` of the TerrainDef: the default is `Any`. Natural terrain has only `Unnatural`; deep water, lava and space have `None`.

Vanilla's `Filth_Dirt` is only `Terrain`, so it can't be placed on natural ground. `TryMakeFilth` also fails at random by the terrain's `FilthMultiplier` stat, unless it is told to ignore the stat or the mask has `Natural`.

## `<weaponClasses>` takes WeaponClassDefs, and there is no `Medieval` one
<!-- hint defs: <weaponClasses> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Could not resolve cross-reference to WeaponClassDef named <X> (wanter=weaponClasses)`.

**Do:** use one of the ten vanilla classes: `Melee`, `MeleeBlunt`, `MeleePiercer`, `Neolithic`, `Ranged`, `LongShots`, `ShortShots`, `RangedLight`, `RangedHeavy`, `Ultratech`. For a medieval melee weapon, that is `MeleePiercer` (as for LongSword) or `MeleeBlunt` (as for Mace), with `<techLevel>Medieval</techLevel>` and a tag such as `MedievalMeleeDecent` or `MedievalMeleeAdvanced` in `<weaponTags>` for the tier.

If the parent def already has the right class, remove the child's `<weaponClasses>`.

**Why:** ideoligions use the classes for noble and despised weapons (`Precept_Weapon`), and xenotypes for the weapons that their pawns get. `weaponTags` are free text, which `PawnWeaponGenerator` compares with the `weaponTags` of the PawnKindDef.

## A Cooler with `Rot4.North` cools the cell to its south
<!-- hint cs,search: \bBuilding_Cooler\b|\bThingDefOf\.Cooler\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a freezer that a mod builds gets warmer instead of colder.

**Do:** choose the rotation for which the room's cell is at `Position + IntVec3.South.RotatedBy(Rotation)`: `Rot4.North` for a cooler in the room's north wall, `Rot4.South` for one in its south wall, and so on.

Keep the cells on both of those sides free of walls and other impassable buildings, planned ones included. Walls beside the cooler don't matter. Check the place with `GenConstruct.CanPlaceBlueprintAt(coolerDef, cell, rot, map)`, and log `.Reason` and stop if it is rejected.

**Why:** `Building_Cooler.TickRare` cools that cell and heats `Position + IntVec3.North.RotatedBy(Rotation)`. `PlaceWorker_Cooler.AllowsPlacing` needs both cells free of impassable things, and of blueprints and frames of impassable buildings.

## Colonists below a building's `constructionSkillPrerequisite` are never offered the job
<!-- hint cs,defs,search: \bconstructionSkillPrerequisite\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** nobody builds a blueprint, and pawns are idle, without an error or a botched attempt. Haulers can still deliver the materials, which leaves a frame that nobody finishes.

**Do:** when a mod places blueprints, compare the field with the colonists' Construction skill, and choose buildings without it for a colony of low skill. To see which have it, search the defs in `Data/Core/Defs/`: many buildings, such as Heater and Cooler (5) and several in `Buildings_Power.xml` (4 to 8), and some floors (3 to 6) have it.

**Why:** `GenConstruct.CanConstruct` checks the skill before a construction job is given. The blueprint and frame defs copy the value from the building.

## Call `EffectTick(parent, parent)` every `CompTick` to run an Effecter from a ThingComp
<!-- hint cs: \bEffecter\b|\bEffectTick\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** the effect isn't visible, without an error.

**Do:** keep the `Effecter` in a field, and call `effecter.EffectTick(parent, parent)` in `CompTick()`, as vanilla's `CompFireBurst` does. The ThingDef needs `<tickerType>Normal</tickerType>`.

**Why:** effecters such as `SubEffecter_SprayerChance` need the position of the parent to spawn their motes and flecks.
