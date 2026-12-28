## `<volumeRange>` of a SubSoundDef goes from 0 to 100, not 0 to 1
<!-- hint defs: <volumeRange> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a sound can't be heard, without an error.

**Do:** write, for example, `<volumeRange><min>85</min><max>100</max></volumeRange>`.

**Why:** `SubSoundDef.RandomizedVolume()` divides the value by 100.

## Sounds for the camera or UI need `<onCamera>true</onCamera>` on every subSound
<!-- hint defs: <SoundDef\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Tried to play <Def> on camera but it has no on-camera subSounds.`, and nothing plays. If only some subSounds have the tag, the others can't be heard, without an error. For a sustainer, `Playing sound <Def> on camera, but it has sub-sounds in the world.`

**Do:** set it on every `<li>` in `<subSounds>` of a SoundDef that is played with `PlayOneShotOnCamera`, or as a sustainer with `SoundInfo.OnCamera(...)`.

## `<clipPath>` is relative to `Sounds/`, without the extension or a leading slash
<!-- hint defs: <clipPath> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Could not load AudioClip at '...' in any active mod`, although the file is there.

**Do:** write `<clipPath>Emission/emission_warning</clipPath>` for `Sounds/Emission/emission_warning.ogg`.

## Play a one-shot sound with `PlayOneShotOnCamera()`; its Map argument only suppresses it
<!-- hint cs,search: \bPlayOneShotOnCamera\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** the sound doesn't play, without an error.

**Do:** call `mySoundDef.PlayOneShotOnCamera()` without the argument, unless the sound should play only while the player looks at that map. Call it on the main thread.

**Why:** with `onlyThisMap`, the sound is skipped unless `Find.CurrentMap` is that map and `WorldRendererUtility.DrawingMap` is true. The method also returns silently if `UnityData.IsInMainThread` is false.

## Start a looping sound with `MaintenanceType.None`, and end it yourself
<!-- hint cs,search: \bTrySpawnSustainer\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** the sound stops right after it starts, without an error.

**Do:**

```csharp
var sustainer = mySoundDef.TrySpawnSustainer(SoundInfo.OnCamera(MaintenanceType.None));
// later
sustainer?.End();
```

Use `MaintenanceType.PerTick` only if you call `sustainer.Maintain()` on every tick.

**Why:** a `PerTick` sustainer ends itself after a tick without that call.

## Add `using Verse.Sound;` for `PlayOneShotOnCamera`, `TrySpawnSustainer` and the like
<!-- checked: 1.6, 1.7 -->

**Symptom:** the compiler doesn't find the methods on a `SoundDef`.

**Do:** add the `using`. `SoundDef` is in `Verse`, but its extension methods are in `Verse.Sound.SoundStarter`.

## Check `SoundDef.sustain` before `TrySpawnSustainer`
<!-- hint cs,search: \bTrySpawnSustainer\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Tried to spawn a sustainer from non-sustainer sound X.`, possibly on every tick.

**Do:**

```csharp
if (!triedToStart)
{
    triedToStart = true;
    if (sound is { sustain: true })
        sustainer = sound.TrySpawnSustainer(SoundInfo.InMap(pawn, MaintenanceType.PerTick));
}
```

These vanilla sounds are sustainers (`Data/Core/Defs/SoundDefs/Building_Sustainers_Ambiences.xml`):

- `CrashedShipPart_Ambience`: ominous drone
- `GeothermalPlant_Ambience`: low industrial hum
- `WindTurbine_Ambience`, `WaterMill_Ambience`: gentler hums
- `Television_Ambience`: household drone
- `WoodFiredGenerator_Ambience`, `ChemfuelFiredGenerator_Ambience`: combustion hums

**Why:** without `<sustain>True</sustain>` in the def, the method logs the error and returns null. It doesn't throw. Names don't tell: `PsychicSootheGlobal` and `PsychicPulseGlobal` are one-shot sounds, as are `LetterArrive_*`. Among weapon sounds, `Flamethrower_Firing` and `OrbitalTargeter_Aiming` are sustainers.

## Give a positional sound a `<distRange>` with a maximum over 15, or it is silent at every zoom level
<!-- hint defs: <distRange> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a sound on the map can't be heard, without an error.

**Do:** use `<distRange>15~30</distRange>` or similar for a sound that is only heard when zoomed in, and vanilla's most common `<distRange>0~70</distRange>` for one that is heard at every zoom level. Try it with `PlayOneShot(SoundInfo.InMap(new TargetInfo(thing.Position, thing.Map)))`.

**Why:** the listener is at the camera, whose height is between `CameraDriver.MinAltitude` (15) and `MaxAltitude` (65). A sound has its full volume up to the minimum of the range, and is silent from the maximum on, so one with `4~14` is always too far away. The default is `25~70`.

## To let a Sustainer finish its current clip before it stops, move the clip's scheduled end
<!-- hint cs: \b[sS]ustainer\??\.End\( -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** music with a `<sustainRelease>` fades out before its clip has ended, when the sustainer is kept from starting the next clip.

**Do:** publicize `Sustainer.subSustainers`, `SubSustainer.nextSampleStartTime` and `SubSustainer.samples`. Then:

1. For each sub-sustainer, set `nextSampleStartTime` to `float.MaxValue`, so that no new clip starts, and for each of its `samples`, add `subDef.sustainRelease + 0.1f` to the public `scheduledEndTime`.
2. If the sustainer is a `PerTick` one, keep calling `sustainer.Maintain()` on every tick. Without it, the sustainer ends after one tick, and destroys its samples after the def's `sustainFadeoutTime` (0 by default, so at once).
3. When all `samples` are empty, call `sustainer.End()`.
4. For a limit on the wait, use `Time.realtimeSinceStartup`. Ticks run 3 times as fast at speed 2 and 6 times or more at speed 3, which would cut off long clips.

This is for subSounds with `<sustainLoop>false</sustainLoop>`. By default, a clip loops, so the added time plays its start again.

**Why:** `SampleSustainer.Volume` fades every clip during its last `sustainRelease` seconds (0 by default), which the start of the next clip (`sustainAttack`) normally covers. Moving the end puts the fade after the audible part. It is separate from the fade of `Sustainer.End()`.
