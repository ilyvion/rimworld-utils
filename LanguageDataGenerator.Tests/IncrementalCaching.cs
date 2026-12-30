// IncrementalCaching.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections.Immutable;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;
using Xunit;

namespace LanguageDataGenerator.Tests;

/// <summary>
/// Runs a generator before and after an edit, to test what it reuses. TaggedUnions.Tests compiles
/// this file too.
/// </summary>
internal static class IncrementalCaching
{
    /// <summary>
    /// Why each output of <paramref name="generator"/> was or wasn't produced again when the
    /// compilation changed from <paramref name="before"/> to <paramref name="after"/>, and the
    /// result of the second run.
    /// </summary>
    public static (
        IReadOnlyList<IncrementalStepRunReason> OutputReasons,
        GeneratorRunResult Result
    ) RunTwice(
        IIncrementalGenerator generator,
        Compilation before,
        Compilation after,
        ImmutableArray<AdditionalText> additionalTexts = default,
        AnalyzerConfigOptionsProvider? optionsProvider = null
    )
    {
        var result = CSharpGeneratorDriver
            .Create(
                [generator.AsSourceGenerator()],
                additionalTexts.IsDefault ? [] : additionalTexts,
                optionsProvider: optionsProvider,
                driverOptions: new GeneratorDriverOptions(
                    IncrementalGeneratorOutputKind.None,
                    trackIncrementalGeneratorSteps: true
                )
            )
            .RunGenerators(before)
            .RunGenerators(after)
            .GetRunResult()
            .Results.Single();
        Assert.Null(result.Exception);

        var reasons = result
            .TrackedOutputSteps.SelectMany(step => step.Value)
            .SelectMany(step => step.Outputs)
            .Select(output => output.Reason)
            .ToList();
        return (reasons, result);
    }

    /// <summary>Asserts that there are outputs, and that all of them were reused.</summary>
    public static void AssertReused(IReadOnlyList<IncrementalStepRunReason> outputReasons)
    {
        Assert.NotEmpty(outputReasons);
        Assert.All(outputReasons, reason => Assert.True(IsReused(reason), $"Output was {reason}"));
    }

    public static bool IsReused(IncrementalStepRunReason reason) =>
        reason is IncrementalStepRunReason.Cached or IncrementalStepRunReason.Unchanged;
}
