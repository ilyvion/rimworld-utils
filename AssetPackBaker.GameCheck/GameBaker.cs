// GameBaker.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Loader;
using System.Text;

namespace AssetPackBaker.GameCheck;

/// <summary>
/// Bakes and reads asset packs with the installed game's own code. It is reached by reflection, so
/// this project builds without the game.
/// </summary>
internal sealed class GameBaker
{
    private const string BakerType = "UnityStubs.ModAssetPacks";
    private const string PackType = "Waylith.Assets.AssetPack";

    private readonly MethodInfo bake;
    private readonly MethodInfo openPack;

    /// <exception cref="MissingMemberException">The game's code has changed.</exception>
    public GameBaker(string gameFolder)
    {
        GameAssemblies assemblies = new(gameFolder);
        bake = Method(assemblies, "UnityStubs", BakerType, "Bake");
        openPack = Method(assemblies, "Waylith", PackType, "TryOpen");
    }

    /// <summary>
    /// Bakes a load folder the way <c>-BakeModAssetPacks</c> does on a computer without a usable
    /// GPU, and returns the errors.
    /// </summary>
    public List<string> Bake(string loadFolder, string output)
    {
        Dictionary<string, object> given = new()
        {
            ["loadFolder"] = loadFolder,
            ["output"] = output,
            ["shipped"] = true,
        };
        var parameters = bake.GetParameters();
        if (given.Keys.Except(parameters.Select(parameter => parameter.Name)).Any())
        {
            throw new MissingMethodException(BakerType, bake.ToString());
        }
        var result = bake.Invoke(
            null,
            [
                .. parameters.Select(parameter =>
                    given.TryGetValue(parameter.Name!, out var value) ? value
                    : parameter.HasDefaultValue ? DefaultOf(parameter)
                    : throw new MissingMethodException(BakerType, bake.ToString())
                ),
            ]
        )!;
        List<string> errors = [.. (IEnumerable<string>)Property(result, "Errors")];
        if (errors.Count == 0 && !(bool)Property(result, "Succeeded"))
        {
            errors.Add("the game's bake failed without an error");
        }
        return errors;
    }

    /// <summary>Reads a pack the way the game does, which checks each entry's checksum.</summary>
    public PackContents Read(string path)
    {
        using var pack = (IDisposable)(
            openPack.Invoke(null, [path]) ?? throw new FileNotFoundException("no pack", path)
        );
        Dictionary<string, string> hashes = new(StringComparer.Ordinal);
        foreach (var pair in (IEnumerable)Property(pack, "ContentHashes"))
        {
            hashes.Add((string)Property(pair, "Key"), (string)Property(pair, "Value"));
        }
        var tryRead =
            pack.GetType().GetMethod("TryRead", [typeof(string), typeof(byte[]).MakeByRefType()])
            ?? throw new MissingMethodException(PackType, "TryRead");
        byte[] ReadEntry(string name)
        {
            object?[] arguments = [name, null];
            return (bool)tryRead.Invoke(pack, arguments)!
                ? (byte[])arguments[1]!
                : throw new InvalidDataException($"the game can't read '{name}' in {path}");
        }
        return new PackContents(
            hashes.Keys.ToDictionary(name => name, ReadEntry, StringComparer.Ordinal),
            hashes,
            Encoding
                .UTF8.GetString(ReadEntry(AssetPackWriter.TextureInfoEntryName))
                .Split('\n', StringSplitOptions.RemoveEmptyEntries)
        );
    }

    /// <summary>
    /// Reads a pack that the game baked and that may have no entries, which the game reports as damaged.
    /// </summary>
    public PackContents ReadPossiblyEmpty(string path)
    {
        try
        {
            return Read(path);
        }
        catch (TargetInvocationException e) when (e.InnerException is InvalidDataException)
        {
            return PackContents.Empty;
        }
    }

    private static object? DefaultOf(ParameterInfo parameter) =>
        parameter.DefaultValue
        ?? (
            parameter.ParameterType.IsValueType
                ? Activator.CreateInstance(parameter.ParameterType)
                : null
        );

    private static object Property(object instance, string name) =>
        (
            instance.GetType().GetProperty(name)
            ?? throw new MissingMemberException(instance.GetType().FullName, name)
        ).GetValue(instance)!;

    private static MethodInfo Method(
        GameAssemblies assemblies,
        string assembly,
        string type,
        string name
    ) =>
        assemblies
            .LoadFromAssemblyName(new AssemblyName(assembly))
            .GetType(type)
            ?.GetMethod(name, BindingFlags.Public | BindingFlags.Static)
        ?? throw new MissingMethodException(type, name);

    /// <summary>
    /// Loads the game's own copy of every assembly that isn't part of .NET. AssetPackBaker's packages
    /// have assemblies with the same names, such as System.IO.Hashing, that the game's code doesn't
    /// work with.
    /// </summary>
    private sealed class GameAssemblies(string gameFolder) : AssemblyLoadContext("RimWorld")
    {
        protected override Assembly? Load(AssemblyName assemblyName)
        {
            var file = assemblyName.Name + ".dll";
            var path = Path.Combine(gameFolder, file);
            return
                !File.Exists(Path.Combine(RuntimeEnvironment.GetRuntimeDirectory(), file))
                && File.Exists(path)
                ? LoadFromAssemblyPath(path)
                : null;
        }
    }
}
