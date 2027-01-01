// PatchCheckTests.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using HarmonyLib;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Emit;

namespace PatchCheck.Tests;

/// <summary>Checks small mods, compiled against a made-up game and the real Harmony.</summary>
public sealed class PatchCheckTests : IDisposable
{
    private const string Game = """
        using System.Collections.Generic;
        namespace Game
        {
            public class Thing
            {
                private int hidden;
                public virtual void Tick() { }
                public virtual string Label(int count) => "";
                public Thing() { }
                public Thing(string name) { }
                public int Size { get; set; }
                public int ReadOnly => 0;
                public int this[string key] => 0;
                public event System.Action Changed { add { } remove { } }
                private void Secret(Thing other) { }
                public static bool operator ==(Thing a, Thing b) => true;
                public static bool operator !=(Thing a, Thing b) => false;
                public IEnumerable<int> Count(int upTo) { yield return upTo; }
                public async System.Threading.Tasks.Task Wait(int time) { await System.Threading.Tasks.Task.Yield(); }
                public ref int Reference() => ref hidden;
            }
            public class Pawn : Thing
            {
                public override void Tick() { }
                public class Inner { public void Run() { } }
            }
            public class Box<T>
            {
                public void Put(T item, List<T> others) { }
            }
            public class PawnBox : Box<Pawn> { }
            public abstract class Worker
            {
                public abstract int Cost { get; }
                public abstract void Work(int time);
            }
            public class Digger : Worker
            {
                public override int Cost => 1;
                public override void Work(int time) { }
            }
            public interface IWorker { void Work(); }
            public static class Widgets
            {
                public static bool Button(string label) => true;
                public static bool Button(string label, int? size, string[] tips, in int width) => true;
                public static void Recruit(Pawn recruiter, out string letter, ref int chance) { letter = ""; }
                public static void Show(Thing thing) { }
                public static void Show(Box<int> box) { }
            }
        }
        """;

    private static readonly MetadataReference[] Framework =
    [
        .. ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator)
            .Where(path => Path.GetFileName(path).StartsWith("System.", StringComparison.Ordinal))
            .Select(path => MetadataReference.CreateFromFile(path)),
    ];

    private readonly string root = Directory.CreateTempSubdirectory("patch-check-tests").FullName;

    /// <summary>What the debug symbols have before the name of a source file.</summary>
    private string sourceFolder = "";

    public void Dispose() => Directory.Delete(root, recursive: true);

    private string Compile(string name, string source, params string[] references)
    {
        var path = Path.Combine(root, name + ".dll");
        using var assembly = File.Create(path);
        using var symbols = File.Create(Path.ChangeExtension(path, ".pdb"));
        var result = Compilation(name, source, references)
            .Emit(
                assembly,
                symbols,
                options: new EmitOptions(debugInformationFormat: DebugInformationFormat.PortablePdb)
            );
        Assert.Empty(result.Diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error));
        return path;
    }

    private CSharpCompilation Compilation(string name, string source, string[] references) =>
        CSharpCompilation.Create(
            name,
            [
                CSharpSyntaxTree.ParseText(
                    source,
                    path: $"{sourceFolder}{name}.cs",
                    encoding: System.Text.Encoding.UTF8
                ),
            ],
            [.. Framework, .. references.Select(file => MetadataReference.CreateFromFile(file))],
            new CSharpCompilationOptions(
                OutputKind.DynamicallyLinkedLibrary,
                nullableContextOptions: NullableContextOptions.Enable
            )
        );

    /// <summary>The report's lines about a mod, without the first, which counts.</summary>
    private List<string> Check(
        string mod,
        out string count,
        string? game = null,
        ExpectedMisses? expected = null
    )
    {
        var harmony = typeof(Harmony).Assembly.Location;
        var gamePath = Compile("Game", Game);
        var modPath = Compile(
            "Mod",
            $"using System; using System.Collections.Generic; using System.Reflection; using Game; using HarmonyLib;\n{mod}",
            gamePath,
            harmony
        );
        if (game != null)
        {
            gamePath = Compile("Game", game);
        }

        List<string> lines = [];
        using var assembly = new PatchedAssembly(
            modPath,
            [gamePath, harmony, .. Framework.Select(reference => reference.Display!)]
        );
        var passed = Program.Report(assembly.FindTargets(), lines.Add, expected);
        Assert.Equal(
            passed,
            !lines.Exists(line => line.Contains(": error: ", StringComparison.Ordinal))
        );
        count = lines[0];
        return lines[1..];
    }

    private void Passes(string mod, int targets = 1)
    {
        Assert.Empty(Check(mod, out var count));
        Assert.Equal($"{targets} patch targets and lookups checked", count);
    }

    private void Reports(string expected, string mod) =>
        Assert.Contains(expected, Assert.Single(Check(mod, out _)), StringComparison.Ordinal);

    [Theory]
    [InlineData("typeof(Pawn), nameof(Pawn.Tick)")]
    [InlineData("typeof(Thing), \"Secret\"")]
    [InlineData("typeof(Pawn.Inner), \"Run\"")]
    [InlineData("typeof(Widgets), \"Button\", [typeof(string)]")]
    [InlineData("typeof(Widgets), \"Show\", [typeof(Pawn)]")]
    [InlineData("typeof(Widgets), \"Show\", [typeof(Box<int>)]")]
    [InlineData("typeof(Box<Pawn>), \"Put\", [typeof(Pawn), typeof(List<Pawn>)]")]
    [InlineData(
        "typeof(Widgets), \"Button\", [typeof(string), typeof(int?), typeof(string[]), typeof(int)], [ArgumentType.Normal, ArgumentType.Normal, ArgumentType.Normal, ArgumentType.Ref]"
    )]
    [InlineData(
        "typeof(Widgets), \"Recruit\", [typeof(Pawn), typeof(string), typeof(int)], [ArgumentType.Normal, ArgumentType.Out, ArgumentType.Ref]"
    )]
    [InlineData("typeof(Thing), \"Size\", MethodType.Getter")]
    [InlineData("typeof(Thing), \"Size\", MethodType.Setter")]
    [InlineData("typeof(Thing), MethodType.Getter, [typeof(string)]")]
    [InlineData("typeof(Thing), \"Changed\", MethodType.EventAdd")]
    [InlineData("typeof(Thing), MethodType.Constructor")]
    [InlineData("typeof(Thing), MethodType.Constructor, [typeof(string)]")]
    [InlineData("typeof(Thing), MethodType.OperatorEquality, [typeof(Thing), typeof(Thing)]")]
    [InlineData("typeof(Thing), \"Count\", MethodType.Enumerator")]
    [InlineData("typeof(Thing), \"Wait\", MethodType.Async")]
    [InlineData("\"Game.Pawn+Inner\", \"Run\"")]
    public void FindsATarget(string attribute) =>
        Passes($"[HarmonyPatch({attribute})] static class Patch {{ static void Prefix() {{ }} }}");

    [Theory]
    [InlineData(
        "typeof(Widgets), \"Button\", [typeof(string), typeof(int)]",
        "no overload has these parameters"
    )]
    [InlineData(
        "typeof(Widgets), \"Recruit\", [typeof(Pawn), typeof(string), typeof(int)]",
        "no overload has these parameters\n    Recruit(Game.Pawn recruiter, System.String& letter, System.Int32& chance)"
    )]
    [InlineData("typeof(Widgets), \"Button\"", "it is ambiguous")]
    [InlineData("typeof(Box<Pawn>), \"Put\", [typeof(Thing), typeof(List<Pawn>)]", "no overload")]
    [InlineData("typeof(Pawn), \"Renamed\"", "there is no such method")]
    [InlineData(
        "typeof(Pawn), nameof(Pawn.Label)",
        "the type only inherits it: patch it on Game.Thing"
    )]
    [InlineData("typeof(Pawn), MethodType.Constructor, [typeof(string)]", "no overload")]
    [InlineData("typeof(Thing), \"ReadOnly\", MethodType.Setter", "the property has no setter")]
    [InlineData("typeof(Pawn), \"Size\", MethodType.Getter", "there is no such property")]
    [InlineData("typeof(Pawn)", "the patch names no method")]
    [InlineData("\"Tick\"", "the patch names no type")]
    public void ReportsATargetThatHarmonyWouldNotFind(string attribute, string problem) =>
        Reports(
            problem,
            $"[HarmonyPatch({attribute})] static class Patch {{ static void Prefix() {{ }} }}"
        );

    [Fact]
    public void ReportsTheTargetOfAPatchClassWithoutPatchMethods() =>
        Reports(
            "Patch: error: Game.Pawn.Renamed: there is no such method",
            "[HarmonyPatch(typeof(Pawn), \"Renamed\")] static class Patch { }"
        );

    [Fact]
    public void AMethodsAttributeAddsToThatOfItsClass() =>
        Passes(
            """
            [HarmonyPatch(typeof(Thing))]
            static class Patch
            {
                [HarmonyPatch("Tick"), HarmonyPrefix] static void One() { }
                [HarmonyPatch("Label", [typeof(int)]), HarmonyPostfix] static void Two(int count) { }
                static void Helper(int whatever) { }
            }
            """,
            targets: 2
        );

    [Theory]
    [InlineData("static void Prefix(string letter, Pawn recruiter)")]
    [InlineData(
        "static void Prefix(object __instance, MethodBase __originalMethod, object[] __args)"
    )]
    [InlineData("static void Finalizer(Exception __exception, bool __runOriginal, int __state)")]
    [InlineData("static void Prefix(Pawn __0, ref int __2)")]
    [InlineData("static void Prefix([HarmonyArgument(\"chance\")] int other)")]
    [InlineData("static void Prefix([HarmonyArgument(2)] int other)")]
    [InlineData("[HarmonyArgument(\"other\", \"chance\")] static void Prefix(int other)")]
    [InlineData(
        "static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> code)"
    )]
    public void AcceptsParametersThatHarmonyCanFill(string patch) => Passes(Recruit(patch));

    [Theory]
    [InlineData("static void Prefix(Pawn pawn)", "'pawn', only (recruiter, letter, chance)")]
    [InlineData("static void Postfix(Pawn pawn)", "no parameter 'pawn'")]
    [InlineData("static void Finalizer(Pawn pawn)", "no parameter 'pawn'")]
    [InlineData("static void Prefix(int __3)", "no parameter number 3")]
    [InlineData("static void Prefix(int __other)", "no parameter '__other'")]
    [InlineData("static void Prefix([HarmonyArgument(\"pawn\")] Pawn recruiter)", "'pawn'")]
    [InlineData("static void Prefix([HarmonyArgument(3)] Pawn recruiter)", "number 3")]
    [InlineData("static void Postfix(bool __result)", "returns no value for __result")]
    [InlineData("static void Prefix(int ___hidden)", "has no field for the parameter '___hidden'")]
    public void ReportsParametersThatHarmonyCannotFill(string patch, string problem) =>
        Reports(problem, Recruit(patch));

    private static string Recruit(string patch) =>
        $"[HarmonyPatch(typeof(Widgets), \"Recruit\")] static class Patch {{ {patch} => throw new Exception(); }}";

    [Fact]
    public void FindsPrivateFieldsOfBaseTypes() =>
        Passes(
            "[HarmonyPatch(typeof(Pawn), \"Tick\")] static class Patch { static void Prefix(int ___hidden) { } }"
        );

    [Fact]
    public void TheFirstParameterOfAPassthroughPostfixHasAnyName()
    {
        const string Patch =
            "[HarmonyPatch(typeof(Thing), \"Label\")] static class Patch {{ static {0}(string text, int count) => default; }}";
        Passes(string.Format(null, Patch, "string Postfix"));
        Reports("no parameter 'text'", string.Format(null, Patch, "bool Prefix"));
    }

    [Theory]
    [InlineData("AccessTools.Method(typeof(Pawn), \"Label\")")]
    [InlineData("AccessTools.Method(typeof(Pawn), \"Label\", [typeof(int)])")]
    [InlineData("AccessTools.Method(typeof(PawnBox), \"Put\", [typeof(Pawn), typeof(List<Pawn>)])")]
    [InlineData("AccessTools.Method(typeof(Thing), \"Tick\", Type.EmptyTypes)")]
    [InlineData("AccessTools.Method(\"Game.Thing:Tick\")")]
    [InlineData("AccessTools.DeclaredMethod(typeof(Pawn), \"Tick\")")]
    [InlineData("AccessTools.PropertyGetter(typeof(Pawn), \"Size\")")]
    [InlineData("AccessTools.Constructor(typeof(Thing), new[] { typeof(string) })")]
    [InlineData(
        "AccessTools.Method(typeof(Widgets), \"Recruit\", [typeof(Pawn), typeof(string).MakeByRefType(), typeof(int).MakeByRefType()])"
    )]
    [InlineData("AccessTools.Method(typeof(Worker), \"Work\")")]
    [InlineData("AccessTools.Field(typeof(Thing), \"hidden\")")]
    [InlineData("AccessTools.Field(typeof(Pawn), \"hidden\")")]
    [InlineData("AccessTools.Field(\"Game.Pawn:hidden\")")]
    [InlineData("AccessTools.DeclaredField(typeof(Thing), \"hidden\")")]
    [InlineData("AccessTools.Property(typeof(Pawn), \"Size\")")]
    [InlineData("AccessTools.Property(typeof(Digger), \"Cost\")")]
    [InlineData("AccessTools.Property(\"Game.Pawn:ReadOnly\")")]
    [InlineData("AccessTools.DeclaredProperty(typeof(Thing), \"Size\")")]
    public void FindsALookedUpMember(string lookup) =>
        Passes($"static class Fields {{ static readonly object? Member = {lookup}; }}");

    [Theory]
    [InlineData("AccessTools.Method(typeof(Pawn), \"Renamed\")", "there is no such method")]
    [InlineData("AccessTools.Method(typeof(Widgets), \"Button\")", "it is ambiguous")]
    [InlineData("AccessTools.Method(typeof(Widgets), \"Button\", [typeof(int)])", "no overload")]
    [InlineData("AccessTools.DeclaredMethod(typeof(Pawn), \"Label\")", "only inherits it")]
    [InlineData("AccessTools.Constructor(typeof(Thing), [typeof(int)])", "no overload")]
    [InlineData("AccessTools.PropertySetter(typeof(Thing), \"ReadOnly\")", "no setter")]
    [InlineData(
        "AccessTools.Field(typeof(Pawn), \"renamed\")",
        "error: Game.Pawn.renamed [Field]: there is no such field"
    )]
    [InlineData("AccessTools.Field(typeof(Thing), \"Size\")", "there is no such field")]
    [InlineData("AccessTools.Field(\"Game.Pawn:renamed\")", "there is no such field")]
    [InlineData(
        "AccessTools.DeclaredField(typeof(Pawn), \"hidden\")",
        "the type only inherits it: look it up on Game.Thing"
    )]
    [InlineData(
        "AccessTools.Property(typeof(Pawn), \"Renamed\")",
        "error: Game.Pawn.Renamed [Property]: there is no such property"
    )]
    [InlineData("AccessTools.Property(typeof(Thing), \"hidden\")", "there is no such property")]
    [InlineData(
        "AccessTools.DeclaredProperty(typeof(Pawn), \"Size\")",
        "the type only inherits it: look it up on Game.Thing"
    )]
    public void ReportsALookupThatFindsNothingAtItsLine(string lookup, string problem) =>
        Reports(
            problem,
            $"static class Fields\n{{\n    static object? Get(bool a) =>\n        a ? null : {lookup};\n}}"
        );

    [Theory]
    [InlineData("typeof(Worker), \"Work\"", "static void Prefix() { }")]
    [InlineData("typeof(Worker), \"Work\"", "static void Postfix(int time) { }")]
    [InlineData("typeof(Worker), \"Work\"", "static void Finalizer() { }")]
    [InlineData(
        "typeof(Worker), \"Work\"",
        "static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> code) => code;"
    )]
    [InlineData("typeof(Worker), \"Cost\", MethodType.Getter", "static void Prefix() { }")]
    [InlineData("typeof(IWorker), \"Work\"", "static void Prefix() { }")]
    public void ReportsAPatchOfAnAbstractMethod(string attribute, string patch) =>
        Reports(
            "the original is abstract, so it has no body to patch",
            $"[HarmonyPatch({attribute})] static class Patch {{ {patch} }}"
        );

    [Fact]
    public void ReportsAPatchOfAnAbstractMethodThatTargetMethodReturns()
    {
        const string Patch =
            "[HarmonyPatch] static class Patch {{ static MethodBase TargetMethod() => AccessTools.Method(typeof({0}), \"Work\"); static void Prefix() {{ }} }}";
        Reports(
            "Prefix of Game.Worker.Work: the original is abstract",
            string.Format(null, Patch, "Worker")
        );
        Passes(string.Format(null, Patch, "Digger"), targets: 2);
    }

    /// <summary>Harmony applies these without an error.</summary>
    [Theory]
    [InlineData("")]
    [InlineData("[HarmonyReversePatch] static void Stub(Worker worker, int time) { }")]
    public void AcceptsAnAbstractMethodThatNoPatchChanges(string members) =>
        Passes($"[HarmonyPatch(typeof(Worker), \"Work\")] static class Patch {{ {members} }}");

    /// <summary>The framework's reference assemblies, unlike the game's, lack most private members.</summary>
    [Theory]
    [InlineData("Field", "hidden")]
    [InlineData("Property", "Hidden")]
    [InlineData("Method", "Hidden")]
    public void CannotTellWhetherAReferenceAssemblysMemberIsMissing(string lookup, string name)
    {
        const string Marker = "[assembly: System.Runtime.CompilerServices.ReferenceAssembly]";
        const string Stripped =
            "namespace Game { public class Thing { } public class Pawn : Thing { } }";
        var mod =
            $"static class Lookup {{ static object? Get() => AccessTools.{lookup}(typeof(Pawn), \"{name}\"); }}";
        Assert.Contains(
            "not checked: Game.Pawn."
                + name
                + (lookup == "Method" ? "" : $" [{lookup}]")
                + ": Game is a reference assembly",
            Assert.Single(Check(mod, out _, game: $"{Marker} {Stripped}")),
            StringComparison.Ordinal
        );
        Assert.Contains(
            $"error: ",
            Assert.Single(Check(mod, out _, game: Stripped)),
            StringComparison.Ordinal
        );
    }

    [Fact]
    public void NamesTheLineOfALookupAndOfAPatch()
    {
        var lines = Check(
            """
            [HarmonyPatch(typeof(Pawn), "Tick")]
            static class Patch
            {
                static void Prefix(int wrong)
                {
                    Console.WriteLine(1);
                    Console.WriteLine(AccessTools.Method(typeof(Pawn), "Renamed"));
                }
            }
            """,
            out _
        );
        Assert.Equal(
            ["Mod.cs(8): error: Game.Pawn.Renamed: there is no such method", "Mod.cs(6): error: "],
            [lines[0], lines[1][..lines[1].IndexOf("Prefix", StringComparison.Ordinal)]]
        );
    }

    [Theory]
    [InlineData("static MethodBase? TargetMethod() => {0};")]
    [InlineData("static MethodBase TargetMethod() => {0} ?? throw new Exception();")]
    [InlineData("static MethodBase TargetMethod() {{ var method = {0}; return method; }}")]
    [InlineData("[HarmonyTargetMethod] static MethodBase? Choose() => {0};")]
    public void ComparesParametersWithTheMethodThatTargetMethodReturns(string chooser)
    {
        var mod =
            $"[HarmonyPatch] static class Patch {{ {string.Format(null, chooser, "AccessTools.Method(typeof(Thing), \"Label\")")} static void Prefix(int count, int wrong) {{ }} }}";
        Reports("Prefix of Game.Thing.Label: the original has no parameter 'wrong'", mod);
    }

    [Theory]
    [InlineData(
        "static MethodBase? TargetMethod() => DateTime.Now.Year > 1 ? AccessTools.Method(typeof(Thing), \"Tick\") : AccessTools.Method(typeof(Thing), \"Label\");",
        2
    )]
    [InlineData(
        "static IEnumerable<MethodBase> TargetMethods() { yield return AccessTools.Method(typeof(Thing), \"Tick\"); }",
        1
    )]
    public void DoesNotGuessWhichMethodIsChosenAtRuntime(string chooser, int lookups)
    {
        var line = Assert.Single(
            Check(
                $"[HarmonyPatch] static class Patch {{ {chooser} static void Prefix(int wrong) {{ }} }}",
                out var count
            )
        );
        Assert.Contains(
            "not checked: the target is only known at runtime",
            line,
            StringComparison.Ordinal
        );
        Assert.StartsWith($"{lookups} patch targets", count, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData("AccessTools.Method(AccessTools.TypeByName(\"Other.Type\"), \"Run\")")]
    [InlineData("AccessTools.Method(typeof(Thing), name)")]
    [InlineData("AccessTools.Field(typeof(Thing), name)")]
    [InlineData("AccessTools.Property(type, \"Size\")")]
    [InlineData("AccessTools.Field(\"Other.Type:field\")")]
    [InlineData("AccessTools.Method(typeof(Thing), \"Label\", [type])")]
    public void SaysWhichLookupsAreOnlyKnownAtRuntime(string lookup) =>
        Reports(
            "Mod.cs(2): not checked: the target is only known at runtime",
            $"static class Lookup {{ static object? Get(string name, Type type) => {lookup}; }}"
        );

    /// <summary>Checks a mod for 1.5 whose source is in a file.</summary>
    private List<string> CheckWithComments(string mod, string folder)
    {
        sourceFolder = folder;
        // Check adds a line at the top.
        File.WriteAllText(Path.Combine(root, "Mod.cs"), $"\n{mod}");
        return Check(mod, out _, expected: new ExpectedMisses("1.5", root));
    }

    private static string RenamedLookup(string above, string after = "") =>
        $$"""
            static class Fields
            {
                static object? Get()
                {
                    {{above}}
                    return AccessTools.Method({{after}}
                        typeof(Pawn), "Renamed");
                }
            }
            """;

    [Theory]
    [InlineData("// PatchCheck: missing on 1.5", "")]
    [InlineData("// PatchCheck: missing on 1.4, 1.5", "")]
    [InlineData("// PatchCheck: missing on 1.5, where Tick does the same", "")]
    [InlineData("// PatchCheck: missing on 1.5\n// Tick does the same there.", "")]
    [InlineData("", "// PatchCheck: missing on 1.5")]
    public void ACommentExceptsALookupOnTheVersionsItNames(string above, string after) =>
        Assert.Contains(
            ": expected: Game.Pawn.Renamed: there is no such method",
            Assert.Single(CheckWithComments(RenamedLookup(above, after), "/_/")),
            StringComparison.Ordinal
        );

    [Theory]
    [InlineData("// PatchCheck: missing on 1.4, 1.6")]
    [InlineData("// PatchCheck: missing on 11.5")]
    [InlineData("// missing on 1.5")]
    [InlineData("// PatchCheck: missing on 1.5\n")]
    [InlineData("// PatchCheck: missing on 1.5\nConsole.WriteLine();")]
    public void OtherCommentsExceptNothing(string above) =>
        Assert.Contains(
            ": error: Game.Pawn.Renamed",
            Assert.Single(CheckWithComments(RenamedLookup(above), "/_/")),
            StringComparison.Ordinal
        );

    [Fact]
    public void FindsTheCommentsOfABuildWithUnmappedPaths() =>
        Assert.Contains(
            ": expected: ",
            Assert.Single(
                CheckWithComments(RenamedLookup("// PatchCheck: missing on 1.5"), $"{root}/")
            ),
            StringComparison.Ordinal
        );

    [Fact]
    public void ACommentDoesNotExceptAPatch() =>
        Assert.Contains(
            ": error: ",
            Assert.Single(
                CheckWithComments(
                    """
                    static class Holder
                    {
                        [HarmonyPatch(typeof(Pawn), "Renamed")]
                        static class Patch
                        {
                            static void Prefix()
                            // PatchCheck: missing on 1.5
                            {
                            }
                        }
                    }
                    """,
                    "/_/"
                )
            ),
            StringComparison.Ordinal
        );

    [Fact]
    public void AMissingReferenceIsNotAProblemOfTheMod()
    {
        var mod = Compile("Mod", "class Empty { }");
        var references = Path.Combine(root, "references.txt");
        File.WriteAllLines(references, [Path.Combine(root, "Gone.dll")]);
        Assert.Equal(2, Program.Main([mod, references]));
        File.WriteAllLines(references, [mod]);
        Assert.Equal(0, Program.Main([mod, references, "1.5", root]));
    }

    /// <summary>A mod that was built against another version of the game than the one it is checked with.</summary>
    [Fact]
    public void ReportsWhatAnotherVersionOfTheGameLacks()
    {
        var lines = Check(
            """
            [HarmonyPatch(typeof(Pawn), "Tick")] static class A { static void Prefix() { } }
            [HarmonyPatch(typeof(Widgets), "Show", [typeof(Thing)])] static class B { static void Prefix() { } }
            """,
            out _,
            game: "namespace Game { public class Thing { } public static class Widgets { public static void Show(Thing thing, bool now) { } } }"
        );
        Assert.Collection(
            lines,
            line => Assert.EndsWith("there is no type Game.Pawn", line, StringComparison.Ordinal),
            line =>
                Assert.Contains("no overload has these parameters", line, StringComparison.Ordinal)
        );
    }
}
