// TestRunKnowledge.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using DevTools.Testing;

namespace ilyvion.TestKit;

/// <summary>
/// Keeps test runs and the learning helper's saved knowledge (<c>Knowledge.xml</c>) apart: a run
/// starts with nothing learned, never writes the file, and brings back the player's knowledge when
/// it ends.
/// </summary>
/// <remarks>
/// The game writes the file whenever it returns to the main menu, which every run with
/// <c>Playing</c> tests does before it ends. Every loaded test assembly has its own copy of this
/// class; only the first to load does anything, since a second would take the first one's empty
/// knowledge for the player's.
/// </remarks>
[StaticConstructorOnStartup]
internal static class TestRunKnowledge
{
    // AppDomain data is shared by every copy of this class, whichever assembly it's in.
    private const string ClaimName = "ilyvion.TestKit.TestRunKnowledge";

    private static StateRestorer? restorer;

    static TestRunKnowledge()
    {
        if (AppDomain.CurrentDomain.GetData(ClaimName) != null)
        {
            return;
        }
        AppDomain.CurrentDomain.SetData(ClaimName, true);

        TestRunner.OnTestRunnerStateChange += running =>
        {
            if (running)
            {
                Isolate();
            }
            else
            {
                BringBack();
            }
        };
        if (TestRunner.Active)
        {
            Isolate();
        }
    }

    private static void Isolate()
    {
        BringBack();
        restorer = new StateRestorer();
        LearningHelperPins.PinNothingLearned(restorer);
        IDisposable hook = new ScopedMethodHook(
            AccessTools.Method(
                typeof(PlayerKnowledgeDatabase),
                nameof(PlayerKnowledgeDatabase.Save)
            ),
            prefix: new HarmonyMethod(typeof(TestRunKnowledge), nameof(SkipSave))
        );
        restorer.OnDispose(hook.Dispose);
    }

    private static void BringBack()
    {
        restorer?.Dispose();
        restorer = null;
    }

    private static bool SkipSave() => false;
}
