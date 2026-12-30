// IncrementalCachingTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using LanguageDataGenerator.Tests;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Xunit;

namespace TaggedUnions.Tests;

/// <summary>Tests that an edit makes the generator redo only the unions it changes.</summary>
public class IncrementalCachingTests
{
    private const string Response = """
        namespace Sample;

        [TaggedUnions.TaggedUnion]
        public abstract partial class Response
        {
            private Response() { }

            public sealed partial class OK(string Value) : Response;
            public sealed partial class Failed(int Code, string? Message) : Response;
        }
        """;

    private const string Option = """
        namespace Sample;

        [TaggedUnions.TaggedUnion]
        public abstract partial class Option<T>
        {
            private Option() { }

            public sealed partial class Some(T Value) : Option<T>;
            public sealed class None : Option<T>;
        }
        """;

    /// <summary>Gets TU0008, since C# has no conversion from object.</summary>
    private const string WithWarning = """
        namespace Sample;

        [TaggedUnions.TaggedUnion]
        public abstract partial class Response
        {
            private Response() { }

            public sealed partial class Wrapper(object Value) : Response;
        }
        """;

    [Fact]
    public void EditInAnotherFileReusesEveryUnion()
    {
        var (reasons, _) = RunTwice([Response, Option, "class A;"], [Response, Option, "class B;"]);

        IncrementalCaching.AssertReused(reasons);
    }

    [Fact]
    public void EditOutsideTheUnionInItsOwnFileReusesIt()
    {
        var (reasons, _) = RunTwice(
            [Response],
            ["// A comment that moves the union.\n" + Response + "\nclass Added;"]
        );

        IncrementalCaching.AssertReused(reasons);
    }

    [Fact]
    public void ChangingOneUnionReusesTheOthers()
    {
        var (reasons, result) = RunTwice(
            [Response, Option],
            [Response.Replace("Failed(", "Rejected(", StringComparison.Ordinal), Option]
        );

        Assert.Single(reasons, reason => reason == IncrementalStepRunReason.Modified);
        Assert.Single(reasons, IncrementalCaching.IsReused);
        Assert.Contains(
            result.GeneratedSources,
            s => s.SourceText.ToString().Contains("Rejected", StringComparison.Ordinal)
        );
    }

    [Fact]
    public void WarningFollowsTheCaseWhenItMoves()
    {
        var moved = "// A comment that moves the union.\n" + WithWarning;

        var (_, result) = RunTwice([WithWarning], [moved]);

        var warning = Assert.Single(result.Diagnostics);
        Assert.Equal("TU0008", warning.Id);
        var span = warning.Location.SourceSpan;
        Assert.Equal("Wrapper", moved.Substring(span.Start, span.Length));
    }

    [Fact]
    public void WarningPointsIntoTheCurrentSyntaxTreeAfterAnEditInAnotherFile()
    {
        var before = GeneratorTestHelper.CreateCompilation(WithWarning, "class A;");
        var after = before.ReplaceSyntaxTree(
            before.SyntaxTrees[1],
            CSharpSyntaxTree.ParseText("class B;", path: "1.cs")
        );

        var (_, result) = IncrementalCaching.RunTwice(new TaggedUnionGenerator(), before, after);

        Assert.Same(after.SyntaxTrees[0], Assert.Single(result.Diagnostics).Location.SourceTree);
    }

    /// <summary>
    /// Runs the generator on <paramref name="before"/>, then on <paramref name="after"/>, keeping
    /// the syntax trees of the files that are the same in both.
    /// </summary>
    private static (
        IReadOnlyList<IncrementalStepRunReason> OutputReasons,
        GeneratorRunResult Result
    ) RunTwice(string[] before, string[] after)
    {
        Assert.Equal(before.Length, after.Length);
        var first = GeneratorTestHelper.CreateCompilation(before);
        var second = first;
        for (var i = 0; i < after.Length; i++)
        {
            if (before[i] != after[i])
            {
                second = second.ReplaceSyntaxTree(
                    first.SyntaxTrees[i],
                    CSharpSyntaxTree.ParseText(after[i], path: $"{i}.cs")
                );
            }
        }

        return IncrementalCaching.RunTwice(new TaggedUnionGenerator(), first, second);
    }
}
