## Start a vanilla GameCondition with `GameConditionMaker` and `RegisterCondition`
<!-- hint cs,search: \bGameConditionMaker\b|\bRegisterCondition\b -->

**Do:** there is no helper for each condition, such as a `StartAurora`:

```csharp
var condition = GameConditionMaker.MakeCondition(GameConditionDefOf.Aurora, durationTicks);
map.gameConditionManager.RegisterCondition(condition);
// to end it early:
condition.End();
```

## Detect a faction leader's death by patching `Notify_LeaderDied`, not by checking `faction.leader`
<!-- hint cs,search: \bNotify_LeaderDied\b -->

**Symptom:** a check of `faction.leader == null` or `faction.leader.Dead` on a tick never sees the death. The leader's name has just changed.

**Do:**

```csharp
[HarmonyPatch(typeof(Faction), nameof(Faction.Notify_LeaderDied))]
public static class Patch_Faction_Notify_LeaderDied
{
    public static void Prefix(Faction __instance)
    {
        var dyingLeader = __instance.leader; // still the old leader here
        // ... your reaction ...
    }
}
```

Vanilla then still sends its own letter about the death and the new leader. Don't return `false` to suppress it: that also skips `QuestUtility.SendQuestTargetSignals("NoLongerFactionLeader", ...)`, which quests about the leader need.

Patch `Faction.Notify_LeaderLost()` too if you also want to react to a leader who is captured or removed in another way.

**Why:** `Pawn.Kill` → `Pawn_HealthTracker.MakeDead` → `Faction.Notify_MemberDied` → `Notify_LeaderDied` calls `TryGenerateNewLeader()` at once, so the new leader is there before the next tick.
