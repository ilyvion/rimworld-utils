## Start a vanilla GameCondition with `GameConditionMaker` and `RegisterCondition`
<!-- hint cs,search: \bGameConditionMaker\b|\bRegisterCondition\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** there is no helper for each condition, such as a `StartAurora`:

```csharp
var condition = GameConditionMaker.MakeCondition(GameConditionDefOf.Aurora, durationTicks);
map.gameConditionManager.RegisterCondition(condition);
// to end it early:
condition.End();
```

## Detect a faction leader's death by patching `Notify_LeaderDied`, not by checking `faction.leader`
<!-- hint cs,search: \bNotify_LeaderDied\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a check of `faction.leader == null` or `faction.leader.Dead` on a tick doesn't see the death: there is already a new leader. `leader` is null only if the faction couldn't generate one.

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

Vanilla then still sends its own letter about the death and the new leader, except for a `temporary` faction. Don't return `false` to suppress it: that also skips `QuestUtility.SendQuestTargetSignals("NoLongerFactionLeader", ...)`, which quests about the leader need.

Patch `Faction.Notify_LeaderLost()` too if you also want to react to a leader who is recruited or otherwise leaves the faction. Capture alone calls neither: the prisoner stays the leader.

**Why:** `Pawn.Kill` → `Faction.Notify_MemberDied` → `Notify_LeaderDied` calls `TryGenerateNewLeader()` at once, so the new leader is there before the next tick.
