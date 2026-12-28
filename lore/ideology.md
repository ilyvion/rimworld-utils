## PreceptDef random-generation uses defaultSelectionWeight, NOT selectionWeight — defaults to 0
<!-- hint defs: <PreceptDef\b|<selectionWeight> -->

PreceptDef has TWO weight fields and they do different things:

- `selectionWeight` (default 1f) — used when a precept is picked because of the ideoligion's memes: those with one of its memes in `associatedMemes`, and those in a meme's `requireOne` or `selectOneOrNone`.
- `defaultSelectionWeight` (default **0f**) — used by `IdeoFoundation.RandomizePrecepts` for picking ONE precept per IssueDef during random ideoligion generation, and when a removed precept is replaced by its issue's default.

If your custom precept omits `defaultSelectionWeight` and no meme brings it in, `TryRandomElementByWeight` skips it — your precept is **never picked** in random ideo generation. The player can still add it manually in the ideoligion editor, which is why this bug looks like "works in the editor, missing from generated ideos."

Fix: give every PreceptDef that should appear in random ideos regardless of their memes `<defaultSelectionWeight>1</defaultSelectionWeight>` (or higher to weight it more).

Precepts with `canGenerateAsSpecialPrecept` that don't count towards the precept limit are added separately, whatever these weights are.

*Why it's tricky:* the field name `selectionWeight` is the obvious one to set, and it's the one that exists by default value 1f, so things "look right." The generator quietly skips your precept and the player only notices "this precept never shows up in random ideos." The smoking gun is in `IdeoFoundation.RandomizePrecepts`: its `TryRandomElementByWeight` call weights by `defaultSelectionWeight`.

## Hide a ritual QualityFactor row when it doesn't apply: override Applies AND GetQualityFactor
<!-- hint cs,search: \bGetQualityFactor\b -->

A `RitualOutcomeComp_Quality` subclass needs TWO methods to fully hide itself from both the runtime quality math AND the ritual-preview UI when its precondition isn't met:

- `public override bool Applies(LordJob_Ritual ritual)` — return false to skip the comp during ritual execution. `RitualOutcomeEffectWorker_FromQuality` (and Bestowing) guards every comp use with `comp is RitualOutcomeComp_Quality && comp.Applies(jobRitual)`.
- `public override QualityFactor GetQualityFactor(Precept_Ritual ritual, ...)` — return null to omit the row from the dialog that previews the ritual (e.g. `Dialog_BeginLordJob` filters with `if (qualityFactor == null) continue;`).

If you only override one, you get a half-fix: the comp still influences quality at runtime OR the preview still lists the row with a 0 value.

*Why it's tricky:* the base `Applies` returns `true` unconditionally on `RitualOutcomeComp_Quality`, and `QualityOffset` is called without consulting `Applies` from inside the base class — `Applies` is a higher-level gate the worker uses to decide whether to call this comp at all. Returning null from `Count` doesn't help (it's a float). Returning null from `GetQualityFactor` is safe and is the vanilla pattern (`RitualOutcomeComp_PawnAge` does this).
