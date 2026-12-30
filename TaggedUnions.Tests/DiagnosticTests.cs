// DiagnosticTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Globalization;
using Microsoft.CodeAnalysis;
using Xunit;

namespace TaggedUnions.Tests;

/// <summary>
/// Tests that a mistake in a union is reported on the user's own code, by one diagnostic and with
/// no compile errors besides it.
/// </summary>
public class DiagnosticTests
{
    [Fact]
    public void NonPartialUnionIsReported() =>
        AssertOnlyError(
            "TU0002",
            "Response",
            """
            [TaggedUnions.TaggedUnion]
            public abstract class Response
            {
                public sealed class Pending : Response;
            }
            """
        );

    [Fact]
    public void UnsealedCaseIsReported() =>
        AssertOnlyError(
            "TU0003",
            "Pending",
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                public class Pending : Response;
            }
            """
        );

    [Fact]
    public void RecordUnionIsReported() =>
        AssertOnlyError(
            "TU0006",
            "Response",
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial record Response
            {
                public sealed partial record OK(string Value) : Response;
            }
            """
        );

    [Theory]
    [InlineData("struct")]
    [InlineData("record struct")]
    [InlineData("interface")]
    public void UnionThatIsNotAClassIsReported(string keyword)
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(
            $$"""
            [TaggedUnions.TaggedUnion]
            public partial {{keyword}} Response { }
            """
        );

        Assert.Single(diagnostics, d => d.Id == "TU0006");
    }

    [Fact]
    public void UnionWithoutCasesIsReportedAsWarning()
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                public sealed class Unrelated;
            }
            """
        );

        Assert.DoesNotContain(diagnostics, d => d.Severity == DiagnosticSeverity.Error);
        var warning = Assert.Single(diagnostics, d => d.Id == "TU0007");
        Assert.Equal(DiagnosticSeverity.Warning, warning.Severity);
    }

    [Fact]
    public void NonPartialShorthandCaseIsReported() =>
        AssertOnlyError(
            "TU0009",
            "OK",
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                public sealed class OK(string Value) : Response
                {
                    public int Length => Value.Length;
                }

                public sealed class Pending : Response;
            }
            """
        );

    [Theory]
    [InlineData("Match")]
    [InlineData("Switch")]
    [InlineData("TResult")]
    public void CaseNamedLikeAGeneratedMemberIsReported(string caseName) =>
        AssertOnlyError(
            "TU0010",
            caseName,
            $$"""
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                public sealed partial class {{caseName}}(string Value) : Response;
                public sealed class Pending : Response;
            }
            """
        );

    [Fact]
    public void CasesWithTheSameParameterNameAreReported()
    {
        var error = AssertOnlyError(
            "TU0011",
            "Ok",
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                public sealed partial class OK(string Value) : Response;
                public sealed partial class Ok(int Value) : Response;
            }
            """
        );

        Assert.Contains(
            "'OK' and 'Ok'",
            error.GetMessage(CultureInfo.InvariantCulture),
            StringComparison.Ordinal
        );
    }

    [Fact]
    public void GenericCaseIsReported() =>
        AssertOnlyError(
            "TU0012",
            "OK",
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                public sealed partial class OK<T>(T Value) : Response;
                public sealed class Pending : Response;
            }
            """
        );

    [Theory]
    [InlineData("", "partial class Response")]
    [InlineData("internal Response() { }", "internal Response")]
    [InlineData("protected Response() { }", "protected Response")]
    [InlineData("private protected Response() { }", "private protected Response")]
    [InlineData("private Response() { } protected Response(int code) { }", "protected Response")]
    public void ConstructorThatIsNotPrivateIsReportedAsWarning(string constructors, string location)
    {
        var source = $$"""
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                {{constructors}}
                public sealed partial class OK(string Value) : Response;
            }
            """;
        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        Assert.DoesNotContain(diagnostics, d => d.Severity == DiagnosticSeverity.Error);
        var warning = Assert.Single(diagnostics, d => d.Id == "TU0013");
        Assert.Equal(DiagnosticSeverity.Warning, warning.Severity);
        // The span is only the name, so what precedes it tells the class and constructors apart.
        Assert.EndsWith(
            location,
            source[..warning.Location.SourceSpan.End],
            StringComparison.Ordinal
        );
        Assert.Single(compilation.GetTypeByMetadataName("Response")!.GetMembers("Match"));
    }

    [Theory]
    [InlineData("private Response() { }")]
    [InlineData("Response() { }")]
    [InlineData("static Response() { } private Response() { }")]
    [InlineData("private Response() { } private Response(int code) { }")]
    public void PrivateConstructorsAreNotReported(string constructors)
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(
            $$"""
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                {{constructors}}
                public sealed partial class OK(string Value) : Response;
            }
            """
        );

        Assert.DoesNotContain(diagnostics, d => d.Severity >= DiagnosticSeverity.Warning);
    }

    [Theory]
    [InlineData("public static class Group { public sealed class Extra : Result<T>; }")]
    [InlineData("public struct Group { public sealed class Extra : Result<T>; }")]
    [InlineData("public static class A { public class B<U> { public class Extra : Result<U>; } }")]
    [InlineData("public sealed class Extra : Result<string>;")]
    [InlineData("public sealed class Extra<U> : Result<U>;")]
    [InlineData(
        "public sealed class Pending : Result<T> { public sealed class Extra : Result<T>; }"
    )]
    public void NestedClassThatIsNotACaseIsReportedAsWarning(string members)
    {
        var source = $$"""
            [TaggedUnions.TaggedUnion]
            public abstract partial class Result<T>
            {
                private Result() { }

                public sealed partial class OK(T Value) : Result<T>;
                {{members}}
            }
            """;
        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        var warning = Assert.Single(diagnostics, d => d.Severity >= DiagnosticSeverity.Warning);
        Assert.Equal("TU0014", warning.Id);
        Assert.Equal(DiagnosticSeverity.Warning, warning.Severity);
        var span = warning.Location.SourceSpan;
        Assert.Equal("Extra", source.Substring(span.Start, span.Length));
        Assert.Contains(
            "derive it from 'Result<T>'",
            warning.GetMessage(CultureInfo.InvariantCulture),
            StringComparison.Ordinal
        );
        Assert.Single(compilation.GetTypeByMetadataName("Result`1")!.GetMembers("Match"));
    }

    [Fact]
    public void NestedClassThatIsNotACaseIsReportedInAUnionInAGenericType()
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(
            """
            public partial class Outer<T>
            {
                [TaggedUnions.TaggedUnion]
                public abstract partial class Response
                {
                    private Response() { }

                    public sealed partial class OK(T Value) : Response;
                    public sealed class Extra : Outer<int>.Response;
                }
            }
            """
        );

        var warning = Assert.Single(diagnostics, d => d.Severity >= DiagnosticSeverity.Warning);
        Assert.Equal("TU0014", warning.Id);
    }

    [Fact]
    public void NestedTypesThatDoNotDeriveFromTheUnionAreNotReported()
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial class Result<T>
            {
                private Result() { }

                public sealed partial class OK(T Value) : Result<T>
                {
                    public class Details;
                    public sealed class MoreDetails : Details;
                }

                public static class Group
                {
                    public sealed class List : System.Collections.Generic.List<Result<T>>;
                    public enum Kind { First }
                }
            }
            """
        );

        Assert.DoesNotContain(diagnostics, d => d.Severity >= DiagnosticSeverity.Warning);
    }

    [Fact]
    public void PragmaSuppressesAWarning()
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                private Response() { }

            #pragma warning disable TU0008
                public sealed partial class Suppressed(object Value) : Response;
            #pragma warning restore TU0008
                public sealed partial class Reported(object Value) : Response;
            }
            """
        );

        var warning = Assert.Single(diagnostics, d => d is { Id: "TU0008", IsSuppressed: false });
        Assert.Contains(
            "'Reported'",
            warning.GetMessage(CultureInfo.InvariantCulture),
            StringComparison.Ordinal
        );
    }

    /// <summary>
    /// Asserts that <paramref name="source"/> has a single error, <paramref name="id"/>, located on
    /// the name <paramref name="location"/> in the source itself.
    /// </summary>
    private static Diagnostic AssertOnlyError(string id, string location, string source)
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        var errors = diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error).ToList();
        Assert.True(
            errors.Select(e => e.Id).SequenceEqual([id]),
            $"Expected only {id}, got:\n{string.Join("\n", errors)}"
        );
        var span = errors[0].Location.SourceSpan;
        Assert.Equal(location, source.Substring(span.Start, span.Length));
        return errors[0];
    }
}
