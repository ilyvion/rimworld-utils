## When another mod patches the same method as an opt-in feature, warn the player instead of disabling it

**Do:** if a startup scan with `Harmony.GetPatchInfo` finds foreign patches on a method that the feature patches, only report it:

- Decide whether the feature is on from the player's setting alone, never from the scan.
- Log one `Log.Message`: another mod has patched X, the feature is still on, and it can be turned off in the mod settings if there are glitches.
- Keep the result of the scan for the settings window. Always show the toggle there, with a warning line below it if the scan found something.

**Why:** most foreign patches on a method don't conflict: they record rects, draw highlights or gather data. Turning the feature off for all of them looks to the player like a broken mod.

**Unverified:** that most foreign patches don't conflict. `Harmony.GetPatchInfo` in a game with many mods, and a look at the patches that it lists, would settle it.
