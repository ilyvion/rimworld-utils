// GeneratedCodeTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using Xunit;

namespace TaggedUnions.Tests;

/// <summary>Tests that load and run the generated code.</summary>
public class GeneratedCodeTests
{
    private const string ResponseSource = """
        namespace Sample;

        [TaggedUnions.TaggedUnion]
        public abstract partial class Response
        {
            internal Response() { }

            public sealed partial class OK(string Value) : Response;
            public sealed partial class Failed(int Code, string? Message) : Response;
            public sealed class Pending : Response;
        }

        // Not nested in the union, so the generated code doesn't know it.
        public sealed class Stray : Response;

        public static class Probe
        {
            public static Response FromValue(string value) => value;
            public static Response FromTuple(int code, string? message) => (code, message);
            public static Response NewPending() => new Response.Pending();
            public static Response NewStray() => new Stray();

            public static string Match(Response response) =>
                response.Match(
                    ok: o => "ok " + o.Value,
                    failed: f => $"failed {f.Code} {f.Message ?? "null"}",
                    pending: _ => "pending"
                );

            public static string Switch(Response response)
            {
                var calls = "";
                response.Switch(
                    ok: o => calls += "ok " + o.Value,
                    failed: f => calls += $"failed {f.Code} {f.Message ?? "null"}",
                    pending: _ => calls += "pending"
                );
                return calls;
            }
        }
        """;

    [Theory]
    [InlineData("Match")]
    [InlineData("Switch")]
    public void OnlyTheHandlerOfTheActualCaseRuns(string methodName)
    {
        var assembly = GeneratorTestHelper.Load(ResponseSource);
        object? Call(string name, params object?[] arguments) =>
            GeneratorTestHelper.Invoke(assembly, "Sample.Probe", name, arguments);

        Assert.Equal("ok text", Call(methodName, Call("FromValue", "text")));
        Assert.Equal("failed 7 oops", Call(methodName, Call("FromTuple", 7, "oops")));
        Assert.Equal("failed 7 null", Call(methodName, Call("FromTuple", 7, null)));
        Assert.Equal("pending", Call(methodName, Call("NewPending")));
    }

    [Theory]
    [InlineData("Match")]
    [InlineData("Switch")]
    public void UnknownCaseThrowsNamingTheUnion(string methodName)
    {
        var assembly = GeneratorTestHelper.Load(ResponseSource);
        var stray = GeneratorTestHelper.Invoke(assembly, "Sample.Probe", "NewStray");

        var exception = Assert.Throws<InvalidOperationException>(() =>
            GeneratorTestHelper.Invoke(assembly, "Sample.Probe", methodName, stray)
        );

        Assert.Equal("Unreachable: unknown case of Response.", exception.Message);
    }

    [Theory]
    [InlineData("Result<string>.Group.Extra")]
    [InlineData("Result<int>.Text")]
    public void NestedClassThatIsNotACaseThrows(string strayType)
    {
        var assembly = GeneratorTestHelper.Load(
            $$"""
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Result<T>
            {
                private Result() { }

                public sealed partial class OK(T Value) : Result<T>;
                public sealed class Text : Result<string>;

                public static class Group
                {
                    public sealed class Extra : Result<T>;
                }
            }

            public static class Probe
            {
                public static string Run()
                {
                    Result<string> result = new {{strayType}}();
                    return result.Match(ok: o => o.Value);
                }
            }
            """
        );

        Assert.Throws<InvalidOperationException>(() =>
            GeneratorTestHelper.Invoke(assembly, "Sample.Probe", "Run")
        );
    }

    [Fact]
    public void NullForNonNullableShorthandParameterThrows()
    {
        var assembly = GeneratorTestHelper.Load(ResponseSource);

        var exception = Assert.Throws<ArgumentNullException>(() =>
            GeneratorTestHelper.Invoke(assembly, "Sample.Probe", "FromValue", [null])
        );

        Assert.Equal("Value", exception.ParamName);
    }

    [Fact]
    public void UnionNestedInAnotherClassWorks()
    {
        var assembly = GeneratorTestHelper.Load(
            """
            namespace Sample;

            public static partial class Outer
            {
                internal partial class Inner
                {
                    [TaggedUnions.TaggedUnion]
                    public abstract partial class Response
                    {
                        private Response() { }

                        public sealed partial class OK(string Value) : Response;
                    }
                }

                public static string Run(string value)
                {
                    Inner.Response response = value;
                    return response.Match(ok: o => o.Value);
                }
            }
            """
        );

        Assert.Equal("text", GeneratorTestHelper.Invoke(assembly, "Sample.Outer", "Run", "text"));
    }

    [Fact]
    public void UnionInTheGlobalNamespaceWorks()
    {
        var assembly = GeneratorTestHelper.Load(
            """
            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                private Response() { }

                public sealed partial class OK(string Value) : Response;
            }

            public static class Probe
            {
                public static string Run(string value)
                {
                    Response response = value;
                    return response.Match(ok: o => o.Value);
                }
            }
            """
        );

        Assert.Equal("text", GeneratorTestHelper.Invoke(assembly, "Probe", "Run", "text"));
    }

    /// <summary>
    /// The names a case can share with something inside the generated code: a local variable, an
    /// operator, the System namespace or a keyword.
    /// </summary>
    [Theory]
    [InlineData("Case0", "case0")]
    [InlineData("Case1", "case1")]
    [InlineData("Matched0", "matched0")]
    [InlineData("Matched1", "matched1")]
    [InlineData("matched1", "matched1")]
    [InlineData("Matched_0", "matched_0")]
    [InlineData("Nameof", "nameof")]
    [InlineData("System", "system")]
    [InlineData("Default", "@default")]
    public void CaseNamedLikeSomethingInTheGeneratedCodeWorks(string caseName, string parameter)
    {
        var assembly = GeneratorTestHelper.Load(
            $$"""
            namespace Sample;

            [TaggedUnions.TaggedUnion]
            public abstract partial class Response
            {
                private Response() { }

                public sealed partial class {{caseName}}(string Value) : Response;
                public sealed partial class Other(int Value) : Response;
            }

            public static class Probe
            {
                public static string Run(bool first)
                {
                    Response response = first ? "text" : 5;
                    var switched = "";
                    response.Switch(
                        {{parameter}}: c => switched = c.Value,
                        other: o => switched = $"other {o.Value}"
                    );
                    return switched + ", " + response.Match(
                        {{parameter}}: c => c.Value,
                        other: o => $"other {o.Value}"
                    );
                }
            }
            """
        );

        Assert.Equal(
            "text, text",
            GeneratorTestHelper.Invoke(assembly, "Sample.Probe", "Run", true)
        );
        Assert.Equal(
            "other 5, other 5",
            GeneratorTestHelper.Invoke(assembly, "Sample.Probe", "Run", false)
        );
    }
}
