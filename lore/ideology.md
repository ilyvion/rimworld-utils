## Set `defaultSelectionWeight` on a PreceptDef that random ideoligions should get: its default is 0
<!-- hint defs: <PreceptDef\b|<selectionWeight> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** the precept can be added in the ideoligion editor, but generated ideoligions never have it.

**Do:** give the precept `<defaultSelectionWeight>1</defaultSelectionWeight>`, or more. `selectionWeight` doesn't do it.

**Why:**

- `defaultSelectionWeight` (default 0) is used by `IdeoFoundation.RandomizePrecepts` to pick one precept for each IssueDef, and when a removed precept is replaced by its issue's default.
- `selectionWeight` (default 1) is used when a precept is picked because of a meme: one in the precept's `associatedMemes`, or one that has the precept in `requireOne` or `selectOneOrNone`.

Precepts with `canGenerateAsSpecialPrecept` that don't count towards the precept limit are added separately, whatever the weights are.

## Hide a ritual quality factor that doesn't apply by overriding `Applies` and `GetQualityFactor`
<!-- hint cs,search: \bGetQualityFactor\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a subclass of `RitualOutcomeComp_Quality` is left out of the result, but still has a row with 0 in the preview, or the other way round.

**Do:** override both:

- `public override bool Applies(LordJob_Ritual ritual)`: return `false` to leave the comp out when the ritual runs.
- `public override QualityFactor GetQualityFactor(Precept_Ritual ritual, ...)`: return null to leave its row out of the preview, as `RitualOutcomeComp_PawnAge` does.

**Why:** `RitualOutcomeEffectWorker_FromQuality` (and Bestowing) checks `comp is RitualOutcomeComp_Quality && comp.Applies(jobRitual)` before it uses a comp, and the base `Applies` returns `true`. `QualityOffset` doesn't check it. The preview (`Dialog_BeginRitual.PredictedQuality`) doesn't ask `Applies`: it leaves out the row only for a null factor or one with an empty label.
