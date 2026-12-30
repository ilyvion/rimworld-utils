// Usage.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using DevTools.Testing;

namespace TestKitCheck;

/// <summary>Uses the kit the way a mod's fixtures do. Only compiled, never run.</summary>
[TestFixture(TestType.Playing)]
internal sealed class Usage : SceneFixture
{
    [Test]
    public IEnumerator UsesTheScene()
    {
        Scene.Set(() => Prefs.PauseOnLoad, v => Prefs.PauseOnLoad = v, false);
        yield return TestScene.TickFor(1);
        yield return TestScene.TickUntil(() => Scene.TicksElapsed > 1, 60, "a tick passed");
        Expect.IsEmpty(LogCapture.Errors(() => { }));
    }

#if USE_LABORATORY
    [Test]
    public static void UsesTheLaboratoryHelpers()
    {
        using var restorer = new StateRestorer();
        restorer.Set(new Setting<bool>("Example", false), true);
        _ = ScribeRoundTrip.Save(new Exposable());
    }

    private sealed class Exposable : IExposable
    {
        public void ExposeData() { }
    }
#endif
}
