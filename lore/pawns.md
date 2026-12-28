## Show a colonist's nickname (`LabelShort`), not `NameTriple.First`
<!-- hint cs: \bNameTriple\b[^\n]*\.First\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a message uses a name that the player doesn't know.

**Do:** use `pawn.LabelShort`, or `pawn.Name.ToStringShort`. To find a pawn by a name from outside the game (input, a file, the network), compare with `Nick` first, then with `First`.

**Why:** the colonist bar shows `LabelShort`, which is `Nick`, and `Nick` often differs from `First` in generated names: `("Otto", "Crane", "Jacobson")`.

## Many trait names in the UI are degrees of a spectrum TraitDef, not defs
<!-- hint cs: \bTraitDef\.Named\b|\bDefDatabase<TraitDef>|\bHasTrait\( -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `DefDatabase<TraitDef>.GetNamed` doesn't find a trait by the name that the game shows.

**Do:** search `Defs/TraitDefs/` for the label (`rg '<label>nervous</label>'`), and read the `<defName>` and the `<degree>` around it. Then use both: `new Trait(traitDef, degree, forced: true)`.

**Why:** a spectrum has one def with a label for each degree in `<degreeDatas>`: 'nervous' is `Nerves` at -1, 'hard worker' and 'lazy' are `Industriousness` at 1 and -1, and 'pessimist' and 'depressive' are `NaturalMood` at -1 and -2. Others, such as `Kind`, are defs of their own, with degree 0.

## To let a downed humanlike crawl and attack, patch the checks of `IsMutant`, not `IsMutant` itself
<!-- hint cs,search: \bIsMutant\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a downed pawn drops its job and lies still, or enemies stop targeting it.

**Do:** for pawns of your kind only (such as `kindDef == MyDefOf.MyCrawlerKind`):

1. Return `false` from a prefix on `Pawn.ClearMind_NewTemp` when `wasDowned` is true. `Pawn_HealthTracker.MakeDowned` calls it unless `pawn.IsMutant && CanCrawl && mutant.Def.canAttackWhileCrawling`, or the pawn's duty stays active when downed (`DutyActiveWhenDown`), and it ends the current job.
2. Set `__result = true` in a postfix on the getter of `Pawn.CanAttackWhileCrawling`. `Toils_Combat` and `ThreatDisabled` use it: `if (Downed && (!CanAttackWhileCrawling || !Crawling)) return true;`.
3. Make sure that the job's def has `isCrawlingIfDowned`. The default is `true`, and only some jobs for joy, childcare and the like turn it off.

The pawn also has to be able to crawl: `CanCrawl` needs a humanlike that is awake, at least 8 years old, with a Manipulation of at least 0.15 and no hediff that prevents crawling.

**Why:** crawling to attack is part of Anomaly's shamblers. `pawn.mutant` is null for other pawns, so with a faked `IsMutant`, code that reads `pawn.mutant.Def` throws.

**Unverified:** the checks are confirmed in the code, but that patching them is enough for a humanlike to crawl and attack was not tested in the game.

## To send a colonist away for a while, use `DeSpawn` and `PassToWorld` with `KeepForever`
<!-- hint cs,search: \bPassToWorld\b -->
<!-- checked: 1.6, 1.7 -->

**Do:**

```csharp
// The pawn leaves
if (pawn.Spawned)
    pawn.DeSpawn();
if (!Find.WorldPawns.Contains(pawn))
    Find.WorldPawns.PassToWorld(pawn, PawnDiscardDecideMode.KeepForever);

// The pawn returns
if (Find.WorldPawns.Contains(pawn))
    Find.WorldPawns.RemovePawn(pawn);
GenSpawn.Spawn(pawn, DropCellFinder.TradeDropSpot(map), map);
```

- Save the pawn with `Scribe_References.Look(ref pawn, "fieldName")`. Relationships, hediffs, skills and inventory stay with it.
- Set the faction back afterwards if the pawn should stay yours. `Pawn.Notify_PassedToWorld` moves a living player pawn to its extra home faction, or a random one that isn't a colony, if its `WorldPawnSituation` is `Free`: no caravan, transport pod, quest or similar accounts for it.
- Check `pawn.Dead` now and then. The pawn can die while it is away, and the player gets no notification about a world pawn unless it is in a player caravan or transport pod, or on loan to a faction. Quests, factions and ideoligions are notified as usual.

**Why:** `PassToWorld` logs an error and refuses a pawn that is still spawned. `KeepForever` adds it to `pawnsForcefullyKeptAsWorldPawns`, which `WorldPawnGC` never discards. It also keeps every humanlike that was ever a colonist, but not necessarily others. `Pawn.Destroy()` discards the pawn, and setting `Spawned` by hand leaves `Map.mapPawns` as it was. Vanilla keeps quest pawns in `WorldPawns` too.

Most world pawns are mothballed: every 15000 ticks, their age and records are updated, while needs and hediffs stand still. Those that can't be, for example because of a hediff, tick fully and are tended automatically.

## From 1.6, `PawnsFinder` spells 'Travelling' with two l's
<!-- hint cs: \bPawnsFinder\.\w*Travel -->
<!-- hint search: PawnsFinder -->
<!-- checked: 1.5, 1.6, 1.7 -->

**Symptom:** `CS0117: 'PawnsFinder' does not contain a definition` for `AllMapsCaravansAndTravelingTransporters_Alive`.

**Do:** to find a pawn on any map, in a caravan or in a transporter, use `PawnsFinder.AllMapsCaravansAndTravellingTransporters_Alive`, or its `_FreeColonists` variant. On 1.5, it is `AllMapsCaravansAndTravelingTransportPods_Alive`. For one map, use `map.mapPawns.AllPawns`. Copy other names from the decompiler MCP (`list_members`).

## Give humanlike pawns a `NameTriple`, also for a single fixed name
<!-- hint cs: \bnew NameSingle\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** an `InvalidCastException` from `PawnRelationWorker_Parent.ResolveMyName`, sometimes, when another pawn is generated: `Specified cast is not valid`, or on 1.7 `Unable to cast object of type 'Verse.NameSingle' to type 'Verse.NameTriple'`.

**Do:** use `new NameTriple(first, nick, last)`, with the name to show in `nick`.

**Why:** to give a child a parent's last name, the method casts the names of `generatedChild.GetFather()` and `GetMother()` to `NameTriple`. That happens only if the child has no fixed last name and `ChildWantsNameOfAnyParent` is true.

## To let a pawn eat or sleep during a long job, call `CheckForJobOverride` with a minimum priority
<!-- hint cs,search: \bCheckForJobOverride\b -->
<!-- hint cs: \bToilCompleteMode\.Never\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** every few hundred ticks, check whether the pawn is hungry or tired enough for a break (`pawn.needs?.food`, `pawn.needs?.rest`; either can be null), and only then call `pawn.jobs.CheckForJobOverride(minPriority)`.

- The call can end the current job. Afterwards, return without touching the driver's state if `pawn.jobs.curDriver != this`.
- Expect no sleep under a Work schedule: `JobGiver_GetRest.GetPriority` returns 0 then, so the pawn works until it collapses.

`JobDriver_ManagingAtManagingStation` in Colony Manager Redux is an example.

**Why:** a pawn doesn't leave a long toil by itself, unless its job has an `expiryInterval` and `checkOverrideOnExpire`, which checks with a minimum priority of 0. Without the check of the needs and the minimum priority, any other work that the think tree finds can interrupt the job.
