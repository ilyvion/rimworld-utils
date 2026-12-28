## Create a hidden faction when it is first needed: `requiredCountAtGameStart` doesn't guarantee it
<!-- hint defs: <requiredCountAtGameStart> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Find.FactionManager.FirstFactionOfDef(MyFaction)` returns null in some games, for example only with custom scenarios.

**Do:** get the faction through one helper wherever you spawn something for it:

```csharp
public static Faction GetOrCreateMyFaction()
{
    var faction = Find.FactionManager.FirstFactionOfDef(MyDefOf.MyFaction);
    if (faction == null)
    {
        FactionGenerator.CreateFactionAndAddToManager(MyDefOf.MyFaction);
        faction = Find.FactionManager.FirstFactionOfDef(MyDefOf.MyFaction);
    }
    return faction;
}
```

It is saved with the game once created. For a faction that lives in orbit, use the overload with a planet layer: `CreateFactionAndAddToManager(Find.WorldGrid.Orbit, def)`.

**Why:** the world creation page calls `FactionGenerator.GenerateFactionsIntoWorldLayer(layer, factions)` with a list. `InitializeFactions` then adds only the factions in it and doesn't read `requiredCountAtGameStart`. The page fills the list with the defs whose `maxConfigurableAtWorldCreation` is above 0, each `startingCountAtWorldCreation` times.

Vanilla creates DLC factions that a loaded save lacks (Empire, HoraxCult, Entities, TradersGuild, Salvagers) in the same way, in `BackCompatibility.FactionManagerPostLoadInit`.

## `FactionDef.styles` needs `<fixedIdeo>true</fixedIdeo>`
<!-- hint defs: <fixedIdeo>|<styles> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** the faction's pawns spawn with vanilla-styled gear, without an error.

**Do:**

```xml
<FactionDef ...>
  <fixedIdeo>true</fixedIdeo>
  <styles>
    <li>YourStyleCategory</li>
  </styles>
  ...
</FactionDef>
```

`PawnApparelGenerator.PostProcessApparel` and `PawnWeaponGenerator.TryGenerateWeaponFor` then find the styled `ThingStyleDef` for each item that the category covers, through `pawn.Ideo.GetStyleFor(def)`.

**Why:** without `fixedIdeo`, `IdeoGenerator.GenerateIdeo` → `IdeoFoundation.Init` → `RandomizeStyles` takes categories only from the `thingStyleCategories` of the culture and the memes. With it, `MakeFixedIdeo` clears those and adds the ones in `styles`. The field is also a filter in `IdeoUtility.CanUseIdeo`, when an existing ideoligion is picked, but if none matches, the generated one ignores it. Vanilla's `TradersGuild` has `<styles>` without `<fixedIdeo>`, so it is no example to follow.
