// MissingSinceVersionAnalyzerTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections.Immutable;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;
using Xunit;

namespace LaboratoryVersionAnalyzer.Tests;

public class MissingSinceVersionAnalyzerTests
{
    private const string Attribute = """
        namespace ilyvion.Laboratory
        {
            [System.AttributeUsage(System.AttributeTargets.All, Inherited = false)]
            [SinceVersion(0, 19, 0)]
            public sealed class SinceVersionAttribute : System.Attribute
            {
                [SinceVersion(0, 19, 0)]
                public SinceVersionAttribute(int major, int minor, int build) { }
            }
        }
        """;

    [Theory]
    [InlineData("public class C { }", "C")]
    [InlineData("public struct S { }", "S")]
    [InlineData("public interface I { }", "I")]
    [InlineData("public delegate void D();", "D")]
    [InlineData("public enum E { }", "E")]
    public async Task ReportsTypes(string declaration, string name)
    {
        Assert.Equal([name], await Reported(declaration));
    }

    [Theory]
    [InlineData("public void M() { }", "C.M()")]
    [InlineData("protected void M() { }", "C.M()")]
    [InlineData("protected internal void M() { }", "C.M()")]
    [InlineData("public C(int x) { }", "C.C(int)")]
    [InlineData("public int P { get; set; }", "C.P")]
    [InlineData("public int this[int i] => i;", "C.this[int]")]
    [InlineData("public int F;", "C.F")]
    [InlineData("public const int F = 1;", "C.F")]
    [InlineData("public event System.Action E;", "C.E")]
    [InlineData("public event System.Action E { add { } remove { } }", "C.E")]
    [InlineData("public static C operator +(C a, C b) => a;", "C.operator +(C, C)")]
    [InlineData("public static implicit operator int(C c) => 0;", "C.implicit operator int(C)")]
    [InlineData("public class N { }", "C.N")]
    public async Task ReportsMembersOfATypeThatHasTheAttribute(string member, string name)
    {
        Assert.Equal(
            [name],
            await Reported($"[SinceVersion(0, 1, 0)] public class C {{ {member} }}")
        );
        Assert.Empty(
            await Reported(
                $"[SinceVersion(0, 1, 0)] public class C {{ [SinceVersion(0, 2, 0)] {member} }}"
            )
        );
    }

    [Theory]
    [InlineData("public enum E { A }", "E.A")]
    [InlineData("public interface I { void M(); }", "I.M()")]
    public async Task ReportsMembersThatArePublicWithoutSayingSo(string declaration, string name)
    {
        Assert.Equal([name], await Reported($"[SinceVersion(0, 1, 0)] {declaration}"));
    }

    [Fact]
    public async Task ReportsAnOverloadWithoutTheAttribute()
    {
        Assert.Equal(
            ["C.M(int)"],
            await Reported(
                "[SinceVersion(0, 1, 0)] public class C { [SinceVersion(0, 1, 0)] public void M() { } public void M(int x) { } }"
            )
        );
    }

    [Theory]
    [InlineData("internal class C { public void M() { } public class N { } }")]
    [InlineData(
        "[SinceVersion(0, 1, 0)] public class C { private void A() { } internal int B; private protected int D; private class N { public int F; } }"
    )]
    [InlineData("[SinceVersion(0, 1, 0)] public class C { static C() { } ~C() { } }")]
    [InlineData(
        "[SinceVersion(0, 1, 0)] public class C { public override string ToString() => \"\"; }"
    )]
    [InlineData(
        "[SinceVersion(0, 1, 0)] public class C : System.IDisposable { void System.IDisposable.Dispose() { } }"
    )]
    public async Task AcceptsWhatModsCannotUseOrAlreadyCould(string declaration)
    {
        Assert.Empty(await Reported(declaration));
    }

    [Theory]
    [InlineData("private readonly bool f;", true)]
    [InlineData("internal bool f;", true)]
    [InlineData("[SinceVersion(0, 1, 0)] private bool f;", false)]
    [InlineData("[Verse.Unsaved] private bool f;", false)]
    [InlineData("private static bool f;", false)]
    [InlineData("private const bool f = true;", false)]
    [InlineData("private void M() { }", false)]
    public async Task ReportsNonPublicFieldsThatPatchesCanSet(string member, bool reported)
    {
        const string Game =
            "namespace Verse { [SinceVersion(0, 1, 0)] public class PatchOperation { } internal class UnsavedAttribute : System.Attribute { } }";
        var diagnostics = await Analyze(
            Attribute,
            $"{Game} [SinceVersion(0, 1, 0)] public class Base : Verse.PatchOperation {{ }} [SinceVersion(0, 1, 0)] public class C : Base {{ {member} }}"
        );

        Assert.Equal(
            reported
                ?
                [
                    "'C.f' is a field that patches can set without a version; add [SinceVersion(major, minor, build)] with the version that adds it",
                ]
                : [],
            diagnostics.Select(Message)
        );
    }

    [Fact]
    public async Task ReportsMembersOfExtensionBlocksButNotTheBlock()
    {
        Assert.Equal(
            ["C.extension(string).M()"],
            await Reported(
                "[SinceVersion(0, 1, 0)] public static class C { extension(string s) { public void M() { } [SinceVersion(0, 1, 0)] public void N() { } } }"
            )
        );
    }

    [Fact]
    public async Task OnePartOfAPartialTypeWithTheAttributeIsEnough()
    {
        Assert.Empty(
            await Reported(
                "public partial class C { } [SinceVersion(0, 1, 0)] public partial class C { }"
            )
        );
    }

    [Fact]
    public async Task MessageNamesTheTargetTheAttributeNeeds()
    {
        var diagnostics = await Analyze(
            Attribute,
            "[SinceVersion(0, 1, 0)] public sealed record R(int P);"
        );

        Assert.Equal(
            [
                "'R.P' is public API without a version; add [property: SinceVersion(major, minor, build)] with the version that adds it",
                "'R.R(int)' is public API without a version; add [method: SinceVersion(major, minor, build)] with the version that adds it",
            ],
            diagnostics.Select(Message).Order(StringComparer.Ordinal)
        );
        Assert.Empty(
            await Reported(
                "[SinceVersion(0, 1, 0)] [method: SinceVersion(0, 1, 0)] public sealed record R([property: SinceVersion(0, 1, 0)] int P);"
            )
        );
    }

    [Fact]
    public async Task IgnoresAssembliesThatOnlyUseTheLaboratory()
    {
        using var stream = new MemoryStream();
        Assert.True(Compile([Attribute], []).Emit(stream).Success);
        var library = MetadataReference.CreateFromImage(stream.ToArray());

        Assert.Empty(await Analyze(Compile(["public class C { }"], [library])));
    }

    [Fact]
    public async Task TheLaboratoryNeedsNoVersionCheckDefForItself()
    {
        var diagnostics = await Compile([Attribute], [])
            .WithAnalyzers([new SinceVersionAnalyzer()])
            .GetAnalyzerDiagnosticsAsync();

        Assert.Empty(diagnostics);
    }

    private static string Message(Diagnostic diagnostic) =>
        diagnostic.GetMessage(System.Globalization.CultureInfo.InvariantCulture);

    /// <summary>The names in the messages about <paramref name="code"/>, in order of name.</summary>
    private static async Task<IEnumerable<string>> Reported(string code) =>
        (await Analyze(Attribute, code).ConfigureAwait(true))
            .Select(d => Message(d).Split('\'')[1])
            .Order(StringComparer.Ordinal);

    private static Task<ImmutableArray<Diagnostic>> Analyze(string attribute, string code) =>
        Analyze(Compile([attribute, $"using ilyvion.Laboratory;\n{code}"], []));

    private static async Task<ImmutableArray<Diagnostic>> Analyze(CSharpCompilation compilation)
    {
        Assert.Empty(
            compilation.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error)
        );
        var diagnostics = await compilation
            .WithAnalyzers([new MissingSinceVersionAnalyzer()])
            .GetAnalyzerDiagnosticsAsync()
            .ConfigureAwait(true);
        Assert.All(diagnostics, d => Assert.Equal("LAB0003", d.Id));
        return diagnostics;
    }

    private static CSharpCompilation Compile(string[] sources, MetadataReference[] references) =>
        CSharpCompilation.Create(
            "Library",
            sources.Select(source => CSharpSyntaxTree.ParseText(source)),
            [.. SinceVersionAnalyzerTests.PlatformReferences, .. references],
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary)
        );
}
