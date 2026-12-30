// LearningHelperPins.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace ilyvion.TestKit;

/// <summary>
/// Puts the learning helper in a known state for tests, whatever the player has learned.
/// </summary>
internal static class LearningHelperPins
{
    /// <summary>
    /// Makes the player know nothing the learning helper teaches until
    /// <paramref name="restorer"/> is disposed.
    /// </summary>
    internal static void PinNothingLearned(StateRestorer restorer) =>
        restorer.Set(
            () => PlayerKnowledgeDatabase.data,
            v => PlayerKnowledgeDatabase.data = v,
            new PlayerKnowledgeDatabase.ConceptKnowledge()
        );

    /// <summary>
    /// Turns the current game's learning helper off, with no lessons showing and nothing learned,
    /// until <paramref name="restorer"/> is disposed.
    /// </summary>
    internal static void PinOff(StateRestorer restorer)
    {
        PinNothingLearned(restorer);
        restorer.Set(
            () => Prefs.data.adaptiveTrainingEnabled,
            v => Prefs.data.adaptiveTrainingEnabled = v,
            false
        );
        var readout = Find.Tutor.learningReadout;
        restorer.Set(() => readout.activeConcepts, v => readout.activeConcepts = v, []);
    }
}
