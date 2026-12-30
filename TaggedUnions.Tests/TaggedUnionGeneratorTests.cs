// TaggedUnionGeneratorTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using Microsoft.CodeAnalysis;
using Xunit;

namespace TaggedUnions.Tests;

public class TaggedUnionGeneratorTests
{
    [Fact]
    public void ShorthandCaseCompilesAndGeneratesPropertiesAndOperator()
    {
        const string source = """
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                private Response() { }

                public sealed partial class OK(string Value) : Response;
            }
            """;

        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        AssertNoErrors(diagnostics);

        var responseType = compilation.GetTypeByMetadataName("Sample.Response");
        Assert.NotNull(responseType);

        var okType = responseType!.GetTypeMembers("OK").Single();
        var valueProperty = okType.GetMembers("Value").OfType<IPropertySymbol>().SingleOrDefault();
        Assert.NotNull(valueProperty);

        var implicitOperator = responseType
            .GetMembers("op_Implicit")
            .OfType<IMethodSymbol>()
            .SingleOrDefault(m =>
                m.Parameters is [{ Type.SpecialType: SpecialType.System_String }]
            );
        Assert.NotNull(implicitOperator);
    }

    [Fact]
    public void HandAuthoredConstructorIsNotOverwrittenAndStillGetsOperator()
    {
        const string source = """
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                public int Status { get; }

                private Response(int status) => Status = status;

                public sealed class Failed : Response
                {
                    public string ErrorMessage { get; }

                    public Failed(int status, string errorMessage) : base(status)
                    {
                        if (status == 0) throw new System.ArgumentException("status cannot be 0");
                        ErrorMessage = errorMessage ?? throw new System.ArgumentNullException(nameof(errorMessage));
                    }
                }
            }
            """;

        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        AssertNoErrors(diagnostics);

        var responseType = compilation.GetTypeByMetadataName("Sample.Response");
        Assert.NotNull(responseType);

        var implicitOperator = responseType!
            .GetMembers("op_Implicit")
            .OfType<IMethodSymbol>()
            .SingleOrDefault(m => m.Parameters is [{ Type.IsTupleType: true }]);
        Assert.NotNull(implicitOperator);
    }

    [Fact]
    public void AmbiguousConstructorReportsDiagnostic()
    {
        const string source = """
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                private Response() { }

                public sealed class Weird : Response
                {
                    public Weird() { }
                    public Weird(int x) { }
                }
            }
            """;

        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        Assert.Contains(diagnostics, d => d.Id == "TU0004");
    }

    [Fact]
    public void CollidingOperatorSignaturesReportDiagnostic()
    {
        const string source = """
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                private Response() { }

                public sealed partial class A(string Value) : Response;
                public sealed partial class B(string Value) : Response;
            }
            """;

        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        Assert.Contains(diagnostics, d => d.Id == "TU0005");
    }

    [Fact]
    public void CaseWrappingInterfaceSkipsOperatorAndWarns()
    {
        const string source = """
            using System.Collections.Generic;

            namespace Sample;

            public interface ICondition { }

            [TaggedUnions.TaggedUnion]
            public abstract partial class Outcome
            {
                private Outcome() { }

                public sealed partial class Waiting(IEnumerable<ICondition> Conditions) : Outcome;
            }
            """;

        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        AssertNoErrors(diagnostics);
        Assert.Contains(
            diagnostics,
            d => d.Id == "TU0008" && d.Severity == DiagnosticSeverity.Warning
        );

        var outcomeType = compilation.GetTypeByMetadataName("Sample.Outcome");
        Assert.NotNull(outcomeType);
        Assert.Empty(outcomeType!.GetMembers("op_Implicit"));

        // The property/null-check shorthand generation still happens even though the operator was skipped.
        var conditionsProperty = outcomeType
            .GetTypeMembers("Waiting")
            .Single()
            .GetMembers("Conditions")
            .OfType<IPropertySymbol>()
            .SingleOrDefault();
        Assert.NotNull(conditionsProperty);
    }

    [Fact]
    public void NoImplicitOperatorAttributeSuppressesWarningAndOperator()
    {
        const string source = """
            using System.Collections.Generic;

            namespace Sample;

            public interface ICondition { }

            [TaggedUnions.TaggedUnion]
            public abstract partial class Outcome
            {
                private Outcome() { }

                [TaggedUnions.NoImplicitOperator]
                public sealed partial class Waiting(IEnumerable<ICondition> Conditions) : Outcome;
            }
            """;

        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        AssertNoErrors(diagnostics);
        Assert.DoesNotContain(diagnostics, d => d.Id == "TU0008");

        var outcomeType = compilation.GetTypeByMetadataName("Sample.Outcome");
        Assert.NotNull(outcomeType);
        Assert.Empty(outcomeType!.GetMembers("op_Implicit"));
    }

    [Fact]
    public void ParameterlessCaseCompilesWithoutOperatorAndStillMatches()
    {
        const string source = """
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            internal abstract partial class JobPhaseOutcome
            {
                private JobPhaseOutcome() { }

                [TaggedUnions.NoImplicitOperator]
                public sealed partial class Ready(object Value) : JobPhaseOutcome;

                public sealed class NotImplemented : JobPhaseOutcome
                {
                    public NotImplemented() { }
                }
            }
            """;

        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        AssertNoErrors(diagnostics);

        var outcomeType = compilation.GetTypeByMetadataName("Sample.JobPhaseOutcome");
        Assert.NotNull(outcomeType);

        // NotImplemented has no constructor parameters, so there is nothing to convert from -
        // it must not produce a bogus `implicit operator JobPhaseOutcome(())`.
        Assert.Empty(outcomeType!.GetMembers("op_Implicit"));
    }

    [Fact]
    public void NullableGenericArgumentDoesNotProduceNullabilityMismatchWarning()
    {
        const string source = """
            namespace Sample;

            public sealed class AnyBoxed<T>
            {
                public AnyBoxed(T value) { }
            }

            public sealed class PendingJobWork { }

            [TaggedUnions.TaggedUnion]
            public abstract partial class JobDriverPhase
            {
                private JobDriverPhase() { }

                public sealed partial class Ready(AnyBoxed<PendingJobWork?> Value) : JobDriverPhase;
            }
            """;

        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        AssertNoErrors(diagnostics);
        Assert.DoesNotContain(diagnostics, d => d.Id is "CS8619" or "CS8620");
    }

    [Fact]
    public void NonAbstractUnionReportsDiagnostic()
    {
        const string source = """
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public partial class Response
            {
                public sealed partial class A(string Value) : Response;
            }
            """;

        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        Assert.Contains(diagnostics, d => d.Id == "TU0001");
    }

    [Theory]
    [InlineData("Default", "default")]
    [InlineData("Null", "null")]
    [InlineData("Event", "event")]
    [InlineData("IS", "is")]
    public void CaseNamedLikeAKeywordCompiles(string caseName, string parameterName)
    {
        var source = $$"""
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                private Response() { }

                public sealed partial class {{caseName}}(string Value) : Response;
                public sealed partial class Other(int Value) : Response;
            }
            """;

        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        AssertNoErrors(diagnostics);

        var responseType = compilation.GetTypeByMetadataName("Sample.Response");
        Assert.NotNull(responseType);
        foreach (var methodName in new[] { "Match", "Switch" })
        {
            var method = responseType!.GetMembers(methodName).OfType<IMethodSymbol>().Single();
            Assert.Equal([parameterName, "other"], method.Parameters.Select(p => p.Name));
        }
    }

    [Fact]
    public void KeywordConstructorParameterNamesCompile()
    {
        const string source = """
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                private Response() { }

                public sealed partial class Single(string @class) : Response;
                public sealed partial class Pair(string @event, int @default) : Response;
            }
            """;

        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        AssertNoErrors(diagnostics);

        var responseType = compilation.GetTypeByMetadataName("Sample.Response");
        Assert.NotNull(responseType);
        Assert.Equal(2, responseType!.GetMembers("op_Implicit").Length);
        Assert.Single(responseType.GetTypeMembers("Single").Single().GetMembers("class"));
        var pair = responseType.GetTypeMembers("Pair").Single();
        Assert.Single(pair.GetMembers("event"));
        Assert.Single(pair.GetMembers("default"));
    }

    [Fact]
    public void KeywordTypeAndNamespaceNamesCompile()
    {
        const string source = """
            namespace Sample.@namespace
            {
                public partial class @class
                {
                    [TaggedUnions.TaggedUnion]
                    public abstract partial class @event
                    {
                        private @event() { }

                        public sealed partial class @default(string Value) : @event;
                    }
                }
            }
            """;

        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(source);

        AssertNoErrors(diagnostics);

        var unionType = compilation.GetTypeByMetadataName("Sample.namespace.class+event");
        Assert.NotNull(unionType);
        Assert.Single(unionType!.GetMembers("op_Implicit"));
        Assert.Single(unionType.GetMembers("Match"));
    }

    [Theory]
    [InlineData("object")]
    [InlineData("object?")]
    [InlineData("dynamic")]
    [InlineData("ResponseBase")]
    [InlineData("Response")]
    [InlineData("Response?")]
    [InlineData("Response.Other")]
    public void CaseWrappingTypeWithoutUserDefinedConversionSkipsOperatorAndWarns(
        string wrappedType
    )
    {
        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(
            WrappingSource(wrappedType, attribute: "")
        );

        AssertNoErrors(diagnostics);
        var warning = Assert.Single(diagnostics, d => d.Id == "TU0008");
        Assert.Equal(DiagnosticSeverity.Warning, warning.Severity);
        Assert.Contains(
            "'Wrapper'",
            warning.GetMessage(System.Globalization.CultureInfo.InvariantCulture),
            StringComparison.Ordinal
        );

        var responseType = compilation.GetTypeByMetadataName("Sample.Response");
        Assert.NotNull(responseType);

        // Only Other's operator is left.
        var implicitOperator = Assert.Single(
            responseType!.GetMembers("op_Implicit").OfType<IMethodSymbol>()
        );
        Assert.Equal(
            SpecialType.System_Int32,
            Assert.Single(implicitOperator.Parameters).Type.SpecialType
        );
        Assert.Single(
            responseType
                .GetTypeMembers("Wrapper")
                .Single()
                .GetMembers("Value")
                .OfType<IPropertySymbol>()
        );
    }

    [Fact]
    public void NoImplicitOperatorAttributeSuppressesWarningForObject()
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(
            WrappingSource("object", attribute: "[TaggedUnions.NoImplicitOperator]")
        );

        AssertNoErrors(diagnostics);
        Assert.DoesNotContain(diagnostics, d => d.Id == "TU0008");
    }

    [Fact]
    public void TupleOperatorIsGeneratedForCaseWithObjectAmongItsParameters()
    {
        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(
            WrappingSource("string Name, object", attribute: "")
        );

        AssertNoErrors(diagnostics);
        Assert.DoesNotContain(diagnostics, d => d.Id == "TU0008");

        var responseType = compilation.GetTypeByMetadataName("Sample.Response");
        Assert.Equal(2, responseType!.GetMembers("op_Implicit").Length);
    }

    private static string WrappingSource(string wrappedType, string attribute) =>
        $$"""
            namespace Sample;

            public abstract class ResponseBase { }

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response : ResponseBase
            {
                private Response() { }

                {{attribute}}
                public sealed partial class Wrapper({{wrappedType}} Value) : Response;
                public sealed partial class Other(int Value) : Response;
            }
            """;

    private static void AssertNoErrors(
        System.Collections.Immutable.ImmutableArray<Diagnostic> diagnostics
    )
    {
        var errors = diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error).ToList();
        Assert.True(errors.Count == 0, string.Join("\n", errors.Select(e => e.ToString())));
    }
}
