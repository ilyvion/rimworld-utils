// IncrementalCachingTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using Microsoft.CodeAnalysis;
using Xunit;

namespace LanguageDataGenerator.Tests;

/// <summary>Tests that a code edit makes the generator redo only what it changes.</summary>
public class IncrementalCachingTests
{
    private const string LanguageFile = """
        <LanguageData>
            <Greeting>Hello</Greeting>
            <!-- group: Mode.{mode: Mode} -->
            <Mode.First>First</Mode.First>
            <Mode.Second>Second</Mode.Second>
        </LanguageData>
        """;

    private const string ModeEnum = "namespace Sample { public enum Mode { First, Second } }";

    [Fact]
    public void EditThatLeavesTheGroupedEnumAloneReusesTheOutput()
    {
        var reasons = GeneratorTestHelper.OutputReasonsAfterEdit(
            LanguageFile,
            ModeEnum,
            "class Added;\n" + ModeEnum
        );

        IncrementalCaching.AssertReused(reasons);
    }

    [Fact]
    public void ChangingTheGroupedEnumUpdatesTheOutput()
    {
        var reasons = GeneratorTestHelper.OutputReasonsAfterEdit(
            LanguageFile,
            ModeEnum,
            ModeEnum.Replace("Second", "Second, Third", StringComparison.Ordinal)
        );

        Assert.Equal([IncrementalStepRunReason.Modified], reasons);
    }
}
