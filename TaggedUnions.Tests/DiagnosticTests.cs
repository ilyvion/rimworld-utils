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
    public void GenericUnionIsReported() =>
        AssertOnlyError(
            "TU0012",
            "Response",
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response<T>
            {
                public sealed partial class OK(string Value) : Response<T>;
            }
            """
        );

    [Theory]
    [InlineData("class Outer<T>")]
    [InlineData("struct Outer")]
    [InlineData("record Outer")]
    [InlineData("interface Outer")]
    public void UnionInAnUnsupportedContainingTypeIsReported(string containingType) =>
        AssertOnlyError(
            "TU0012",
            "Response",
            $$"""
            public partial {{containingType}}
            {
                public partial class Middle
                {
                    [TaggedUnions.TaggedUnion]
                    public abstract partial class Response
                    {
                        public sealed partial class OK(string Value) : Response;
                    }
                }
            }
            """
        );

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
