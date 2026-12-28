## Silence music from a GameCondition with `ForceFadeoutAndSilenceFor`, never `disabled = true`
<!-- hint cs,search: \b[mM]usicManagerPlay\b|\bForceFadeoutAndSilenceFor\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** after `MusicManagerPlay.disabled = true`, the current song keeps playing.

**Do:**

```csharp
Find.MusicManagerPlay.ForceFadeoutAndSilenceFor(9999f, 5f, preventDangerTransition: true);
// to resume:
Find.MusicManagerPlay.ScheduleNewSong();
```

Both times are in real seconds. Without `preventDangerTransition: true`, combat music ends the silence. Even with it, a `MusicTransitionDef` of Anomaly or Odyssey can.

**Why:** when `disabled` is set, `MusicUpdate()` returns before `UpdateFadeout()`, so nothing changes the audio source.

## Change the weather at once by setting `curWeather` and `lastWeather`
<!-- hint cs,search: \b(curWeather|lastWeather)\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** after `TransitionTo(...)`, the old weather is still visible for a while.

**Do:**

```csharp
map.weatherManager.curWeather = WeatherDefOf.Clear;
map.weatherManager.lastWeather = WeatherDefOf.Clear;
map.weatherManager.ResetSkyTargetLerpCache();
```

This skips what else `TransitionTo` does: it sets `curWeatherAge` to 0, and calls `OnWeatherEnd` on the old weather's `Worker` and `OnWeatherStart` on the new one's. Call those yourself if either weather's worker relies on them.

**Why:** `TransitionTo` blends from the old weather to the new one over 4000 ticks.
