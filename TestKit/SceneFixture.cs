// SceneFixture.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Diagnostics.CodeAnalysis;
using DevTools.Testing;

namespace ilyvion.TestKit;

/// <summary>
/// Base for a <c>TestType.Playing</c> fixture whose every test gets its own scene, made by
/// <see cref="CreateScene"/> before the test and disposed after it. Fixtures deriving from it don't
/// declare their own <c>[SetUp]</c> or <c>[TearDown]</c>; anything to do around each test goes in
/// <see cref="CreateScene"/> or the scene.
/// </summary>
[SuppressMessage(
    "Design",
    "CA1001:Types that own disposable fields should be disposable",
    Justification = "DevTools owns the fixture's lifetime; the scene is disposed in TearDown."
)]
internal abstract class SceneFixture<TScene>
    where TScene : TestScene
{
    protected TScene Scene { get; private set; } = null!;

    protected abstract TScene CreateScene();

    // The fixture's scene is the outermost one, so any scene still open is a leftover, including
    // one from an earlier attempt of the same test.
    [SetUp]
    public void SetUpScene()
    {
        Scene = null!;
        TestScene.DisposeLeftoverScenes();
        Scene = CreateScene();
    }

    // DevTools runs this even when SetUpScene threw, which leaves no scene.
    [TearDown]
    public void TearDownScene() => Scene?.Dispose();
}

/// <summary>A <see cref="SceneFixture{TScene}"/> with a plain <see cref="TestScene"/> on the current map.</summary>
internal abstract class SceneFixture : SceneFixture<TestScene>
{
    protected static Map Map => Find.CurrentMap;

    protected override TestScene CreateScene() => new(Map);
}
