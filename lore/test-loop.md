## Before fixing an error in `Player.log`, find out which mod it is from
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Could not resolve cross-reference: No Verse.ThingDef named X found to give to RimWorld.SomeProperties Y`, or another XML error, in a log with several mods.

**Do:** search the mod's source, patches included, for the missing def and for what it is given to (X and Y) with `rg`. If neither is there, the error is from another mod: tell the user which one it is, or that this mod isn't the cause, and don't work on it.

**Why:** the message names the missing def and the object that refers to it, but not the mod of either.

## Do once-per-day work in `GameComponentUpdate` with a loop that catches up on skipped days
<!-- hint cs,search: \bMakeIntervalIncidents\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** after a tester advances the time by some days with the dev action 'Increment time', nothing has happened in the mod.

**Do:** save the last day that was handled, and handle every day since:

```csharp
// In a GameComponent; lastProcessedDay is saved, and starts at -1
private const int MaxCatchUpDays = 60;

public override void GameComponentUpdate()
{
    int today = GenDate.DaysPassed;
    if (lastProcessedDay < 0)
        lastProcessedDay = today - 1;
    // Beyond the limit, skip the oldest days
    lastProcessedDay = Math.Max(lastProcessedDay, today - MaxCatchUpDays);
    while (lastProcessedDay < today)
    {
        lastProcessedDay++;
        try
        {
            ProcessDay(lastProcessedDay);
        }
        catch (Exception ex)
        {
            Log.Error($"[MyMod] ProcessDay({lastProcessedDay}): {ex}");
        }
    }
}
```

- Without the loop, a jump of 15 days counts as one, which loses the other days' random events and conditions such as `day % 5 == 0`.
- Without the limit, adding the mod to a save of several years, or a long jump, can block the game for minutes.

**Why:** 'Increment time' calls `Find.TickManager.DebugSetTicksGame(TicksGame + duration)`, which changes the counter without running ticks. `StorytellerComp.MakeIntervalIncidents` and `GameComponent.GameComponentTick` don't run for the time in between, while `GameComponentUpdate` runs every frame. Vanilla has no daily event of its own. The dev action 'Storywatcher tick 1 day' doesn't help: it ticks only the `StoryWatcher`, 60000 times.
