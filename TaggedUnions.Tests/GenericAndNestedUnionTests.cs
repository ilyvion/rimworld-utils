// GenericAndNestedUnionTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using Microsoft.CodeAnalysis;
using Xunit;

namespace TaggedUnions.Tests;

/// <summary>Tests unions that are generic, and unions nested in every kind of type.</summary>
public class GenericAndNestedUnionTests
{
    [Fact]
    public void GenericUnionWorks()
    {
        var assembly = GeneratorTestHelper.Load(
            """
            using System;

            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Result<T, TError>
                where TError : Exception
            {
                private Result() { }

                public sealed partial class OK(T Value) : Result<T, TError>;
                public sealed partial class Failed(TError Error, int Code) : Result<T, TError>;
                public sealed class Pending : Result<T, TError>;
            }

            public static class Probe
            {
                private static string Describe(Result<int, FormatException> result)
                {
                    var switched = "";
                    result.Switch(
                        ok: o => switched = $"ok {o.Value + 1}",
                        failed: f => switched = $"failed {f.Error.Message} {f.Code}",
                        pending: _ => switched = "pending"
                    );
                    return switched + ", " + result.Match(
                        ok: o => $"ok {o.Value + 1}",
                        failed: f => $"failed {f.Error.Message} {f.Code}",
                        pending: _ => "pending"
                    );
                }

                public static string OK() => Describe(4);
                public static string Failed() => Describe((new FormatException("oops"), 7));
                public static string Pending() =>
                    Describe(new Result<int, FormatException>.Pending());
                public static void NullError() => Describe((null!, 7));
            }
            """
        );
        object? Call(string name) => GeneratorTestHelper.Invoke(assembly, "Sample.Probe", name);

        Assert.Equal("ok 5, ok 5", Call("OK"));
        Assert.Equal("failed oops 7, failed oops 7", Call("Failed"));
        Assert.Equal("pending, pending", Call("Pending"));
        Assert.Throws<ArgumentNullException>(() => Call("NullError"));
    }

    /// <summary>
    /// A type parameter's constraint decides whether null is a valid value of it.
    /// </summary>
    [Theory]
    [InlineData("", false)]
    [InlineData("where T : class", true)]
    [InlineData("where T : class?", false)]
    [InlineData("where T : System.Exception", true)]
    [InlineData("where T : System.Exception?", false)]
    [InlineData("where T : class?, System.IDisposable", true)]
    public void NullIsRejectedOnlyIfTheTypeParameterExcludesIt(string constraint, bool rejected)
    {
        var assembly = GeneratorTestHelper.Load(
            $$"""
            #nullable enable
            namespace Sample;

            public sealed class DisposableException : System.Exception, System.IDisposable
            {
                public void Dispose() { }
            }

            [TaggedUnions.TaggedUnion]
            public abstract partial class Option<T> {{constraint}}
            {
                private Option() { }

                public sealed partial class Some(T Value) : Option<T>;
            }

            public static class Probe
            {
                public static object Run() => new Option<DisposableException>.Some(null!);
            }
            """
        );
        object? Run() => GeneratorTestHelper.Invoke(assembly, "Sample.Probe", "Run");

        if (rejected)
        {
            Assert.Throws<ArgumentNullException>(Run);
        }
        else
        {
            Assert.NotNull(Run());
        }
    }

    [Fact]
    public void UnionWithATypeParameterCalledTResultWorks()
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(TResultSource);
        Assert.DoesNotContain(diagnostics, d => d.Severity >= DiagnosticSeverity.Warning);

        var assembly = GeneratorTestHelper.Load(TResultSource);
        Assert.Equal(4, GeneratorTestHelper.Invoke(assembly, "Sample.Probe", "Run", "text"));
    }

    private const string TResultSource = """
        namespace Sample;

        [TaggedUnions.TaggedUnion]
        public abstract partial class Response<TResult>
        {
            private Response() { }

            public sealed partial class OK(TResult Value) : Response<TResult>;
        }

        public static class Probe
        {
            public static int Run(string value)
            {
                Response<string> response = value;
                return response.Match(ok: o => o.Value.Length);
            }
        }
        """;

    [Fact]
    public void UnionsThatDifferOnlyInTypeParameterCountCanCoexist()
    {
        var assembly = GeneratorTestHelper.Load(
            """
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                public sealed partial class OK(string Value) : Response;
            }

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response<T>
            {
                public sealed partial class OK(T Value) : Response<T>;
            }

            public static class Probe
            {
                public static string Run()
                {
                    Response plain = "text";
                    Response<int> generic = 5;
                    return plain.Match(ok: o => o.Value) + generic.Match(ok: o => o.Value);
                }
            }
            """
        );

        Assert.Equal("text5", GeneratorTestHelper.Invoke(assembly, "Sample.Probe", "Run"));
    }

    [Theory]
    [InlineData("partial class Outer<T>", "Outer<int>")]
    [InlineData("partial class Outer<@event>", "Outer<int>")]
    [InlineData("partial struct Outer", "Outer")]
    [InlineData("readonly partial struct Outer", "Outer")]
    [InlineData("ref partial struct Outer", "Outer")]
    [InlineData("partial record Outer", "Outer")]
    [InlineData("partial record struct Outer", "Outer")]
    [InlineData("partial interface Outer", "Outer")]
    public void UnionNestedInAnyKindOfTypeWorks(string declaration, string name)
    {
        var assembly = GeneratorTestHelper.Load(
            $$"""
            namespace Sample;

            public {{declaration}}
            {
                public partial class Middle
                {
                    [TaggedUnions.TaggedUnion]
                    public abstract partial class Response
                    {
                        private Response() { }

                        public sealed partial class OK(string Value) : Response;
                    }
                }
            }

            public static class Probe
            {
                public static string Run(string value)
                {
                    {{name}}.Middle.Response response = value;
                    return response.Match(ok: o => o.Value);
                }
            }
            """
        );

        Assert.Equal("text", GeneratorTestHelper.Invoke(assembly, "Sample.Probe", "Run", "text"));
    }

    [Theory]
    [InlineData("T?")]
    [InlineData("T[]")]
    [InlineData("Response<int>")]
    [InlineData("Response<int>.Other")]
    [InlineData("System.Collections.Generic.List<T?>")]
    public void OperatorIsGeneratedForTypesRelatedToTheTypeParameter(string wrappedType)
    {
        var (compilation, diagnostics) = GeneratorTestHelper.RunGenerator(
            WrappingSource(wrappedType)
        );

        Assert.DoesNotContain(diagnostics, d => d.Severity >= DiagnosticSeverity.Warning);
        var union = compilation.GetTypeByMetadataName("Sample.Response`1");
        Assert.Equal(2, union!.GetMembers("op_Implicit").Length);
    }

    [Theory]
    [InlineData("Response<T>")]
    [InlineData("Response<T>.Other")]
    [InlineData("ResponseBase<T>")]
    public void OperatorIsSkippedForTypesRelatedToTheUnion(string wrappedType)
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(WrappingSource(wrappedType));

        Assert.Equal(
            ["TU0008"],
            diagnostics.Where(d => d.Severity >= DiagnosticSeverity.Warning).Select(d => d.Id)
        );
    }

    private static string WrappingSource(string wrappedType) =>
        $$"""
            namespace Sample;

            public abstract class ResponseBase<T> { }

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response<T> : ResponseBase<T>
            {
                private Response() { }

                public sealed partial class Wrapper({{wrappedType}} Value) : Response<T>;
                public sealed partial class Other(int Value) : Response<T>;
            }
            """;

    [Theory]
    [InlineData("value", "CS0457")]
    [InlineData("new Result<string, string>.OK(value)", null)]
    public void OnlyTheConversionIsAmbiguousWhenTypeArgumentsMakeCasesWrapTheSameType(
        string expression,
        string? expectedError
    )
    {
        var (_, diagnostics) = GeneratorTestHelper.RunGenerator(
            $$"""
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Result<T, TError>
            {
                private Result() { }

                public sealed partial class OK(T Value) : Result<T, TError>;
                public sealed partial class Failed(TError Error) : Result<T, TError>;
            }

            public static class Probe
            {
                public static Result<string, string> Run(string value) => {{expression}};
            }
            """
        );

        Assert.Equal(
            expectedError is null ? [] : [expectedError],
            diagnostics
                .Where(d => d.Severity == DiagnosticSeverity.Error)
                .Select(d => d.Id)
                .Distinct()
        );
    }
}
