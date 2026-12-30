// HarmonyLibraryTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace HarmonyCheck.Tests;

public sealed class HarmonyLibraryTests : IDisposable
{
    private readonly TestAssemblies assemblies = new();

    public void Dispose() => assemblies.Dispose();

    /// <summary>
    /// What a mod, compiled against one version of Harmony, misses in another. The sources are the members of
    /// the namespace HarmonyLib, and the statements of a method in the mod.
    /// </summary>
    private IReadOnlyList<string> Missing(
        string pinned,
        string shipped,
        string mod,
        string modDeclarations = ""
    )
    {
        var pinnedPath = assemblies.Compile("pinned/0Harmony.dll", Library(pinned));
        var shippedPath = assemblies.Compile("shipped/0Harmony.dll", Library(shipped));
        var modPath = assemblies.Compile(
            "Mod.dll",
            $"using HarmonyLib; {modDeclarations} class Patches {{ void Run() {{ {mod} }} }}",
            pinnedPath
        );
        return new HarmonyLibrary(shippedPath).MissingFor(modPath);

        static string Library(string members)
        {
            return $"namespace HarmonyLib {{ {members} }}";
        }
    }

    [Fact]
    public void NothingIsMissingWhenTheVersionsAreTheSame()
    {
        const string Api = """
            public static class AccessTools
            {
                public delegate ref F FieldRef<T, F>(T instance);
                public static FieldRef<T, F> FieldRefAccess<T, F>(string name) => null;
                public static int[,] Table(ref int a, out string[] b, System.Collections.Generic.List<int?> c)
                {
                    b = null;
                    return null;
                }
            }
            public class Holder<T>
            {
                public T Value;
                public class Inner { public T Get(T other) => other; }
            }
            """;

        Assert.Empty(
            Missing(
                Api,
                Api,
                """
                var field = AccessTools.FieldRefAccess<string, int>("x");
                field("") = 1;
                int a = 0;
                AccessTools.Table(ref a, out var b, null);
                new Holder<int>().Value = new Holder<int>.Inner().Get(2);
                """
            )
        );
    }

    [Fact]
    public void ReportsAMissingMethod() =>
        Assert.Equal(
            ["HarmonyLib.AccessTools: static System.String New(System.Int32)"],
            Missing(
                "public static class AccessTools { public static void Old() { } public static string New(int a) => null; }",
                "public static class AccessTools { public static void Old() { } }",
                "AccessTools.Old(); AccessTools.New(1);"
            )
        );

    [Fact]
    public void ReportsAMissingOverload() =>
        Assert.Equal(
            ["HarmonyLib.Infix: System.Void .ctor(System.String)"],
            Missing(
                "public class Infix { public Infix() { } public Infix(string type) { } }",
                "public class Infix { public Infix() { } }",
                "new Infix(); new Infix(\"\");"
            )
        );

    [Fact]
    public void ReportsAMethodWhoseReturnTypeChanged() =>
        Assert.Equal(
            ["HarmonyLib.Tools: static System.Int64 Count()"],
            Missing(
                "public static class Tools { public static long Count() => 0; }",
                "public static class Tools { public static int Count() => 0; }",
                "Tools.Count();"
            )
        );

    [Fact]
    public void ReportsAMissingFieldOfAGenericType() =>
        Assert.Equal(
            ["HarmonyLib.Holder`1: !0 New"],
            Missing(
                "public class Holder<T> { public T Old; public T New; }",
                "public class Holder<T> { public T Old; }",
                "var holder = new Holder<int>(); holder.Old = 1; holder.New = 2;"
            )
        );

    [Fact]
    public void ReportsAMissingTypeOnceWithoutItsMembers() =>
        Assert.Equal(
            ["HarmonyLib.Outer+Diagnostic"],
            Missing(
                "public class Outer { public class Diagnostic { public void Run() { } } }",
                "public class Outer { }",
                "new Outer.Diagnostic().Run();"
            )
        );

    [Fact]
    public void ReportsAnAttributeThatTheModPutsOnItsPatches() =>
        Assert.Equal(
            ["HarmonyLib.NewAttribute"],
            Missing(
                "public class NewAttribute : System.Attribute { }",
                "",
                "",
                "[New] class Patch { }"
            )
        );

    [Fact]
    public void AMemberThatMovedToABaseTypeIsNotMissing() =>
        Assert.Empty(
            Missing(
                "public class Base { } public class Derived : Base { public void Run() { } }",
                "public class Base { public void Run() { } } public class Derived : Base { }",
                "new Derived().Run();"
            )
        );

    [Fact]
    public void ReportsAMemberThatIsNotPublic() =>
        Assert.Equal(
            ["HarmonyLib.Tools: static System.Void Run()"],
            Missing(
                "public static class Tools { public static void Run() { } }",
                "public static class Tools { internal static void Run() { } }",
                "Tools.Run();"
            )
        );

    [Fact]
    public void AModWithHarmonyPublicizedMayUseNonPublicMembers() =>
        Assert.Empty(
            Missing(
                "public static class Tools { public static void Run() { } }",
                "internal static class Tools { static void Run() { } }",
                "Tools.Run();",
                """
                [assembly: System.Runtime.CompilerServices.IgnoresAccessChecksTo("Other")]
                [assembly: System.Runtime.CompilerServices.IgnoresAccessChecksTo("0Harmony")]
                namespace System.Runtime.CompilerServices
                {
                    [AttributeUsage(AttributeTargets.Assembly, AllowMultiple = true)]
                    class IgnoresAccessChecksToAttribute : Attribute
                    {
                        public IgnoresAccessChecksToAttribute(string assembly) { }
                    }
                }
                """
            )
        );

    [Fact]
    public void OtherAssembliesDoNotCount()
    {
        var harmony = assemblies.Compile("0Harmony.dll", "");
        var other = assemblies.Compile(
            "Other.dll",
            "namespace HarmonyLib { public class Extra { } }"
        );
        var mod = assemblies.Compile(
            "Mod.dll",
            "class Patches { object extra = new HarmonyLib.Extra(); }",
            other
        );

        Assert.Empty(new HarmonyLibrary(harmony).MissingFor(mod));
    }
}
