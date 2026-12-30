// PackComparison.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace AssetPackBaker.GameCheck;

/// <summary>An asset pack as the game reads it.</summary>
/// <param name="Entries">The content of each entry in the manifest, by name.</param>
/// <param name="Hashes">The content hash of each entry, as the manifest has it.</param>
/// <param name="TextureInfo">The lines of the <c>textures.info</c> entry.</param>
internal sealed record PackContents(
    IReadOnlyDictionary<string, byte[]> Entries,
    IReadOnlyDictionary<string, string> Hashes,
    IReadOnlyCollection<string> TextureInfo
)
{
    public static readonly PackContents Empty = new(
        new Dictionary<string, byte[]>(),
        new Dictionary<string, string>(),
        []
    );
}

/// <summary>Lists what differs between AssetPackBaker's pack and the game's.</summary>
internal static class PackComparison
{
    public static List<string> Differences(PackContents ours, PackContents game)
    {
        List<string> differences =
        [
            .. OnlyIn(ours.Entries.Keys, game.Entries.Keys)
                .Select(name => $"{name}: only in AssetPackBaker's pack"),
            .. OnlyIn(game.Entries.Keys, ours.Entries.Keys)
                .Select(name => $"{name}: only in the game's pack"),
        ];
        foreach (var (name, content) in ours.Entries.OrderBy(e => e.Key, StringComparer.Ordinal))
        {
            if (!game.Entries.TryGetValue(name, out var gameContent))
            {
                continue;
            }
            if (!content.AsSpan().SequenceEqual(gameContent))
            {
                var position = content.AsSpan().CommonPrefixLength(gameContent);
                differences.Add(
                    $"{name}: differs from byte {position} on "
                        + $"({content.Length} bytes, the game's has {gameContent.Length})"
                );
            }
            else if (ours.Hashes[name] != game.Hashes[name])
            {
                differences.Add(
                    $"{name}: same content, but its hash is {ours.Hashes[name]}, "
                        + $"and the game's {game.Hashes[name]}"
                );
            }
        }
        differences.AddRange(
            OnlyIn(ours.TextureInfo, game.TextureInfo)
                .Select(line => $"textures.info: only AssetPackBaker has the line '{line}'")
        );
        differences.AddRange(
            OnlyIn(game.TextureInfo, ours.TextureInfo)
                .Select(line => $"textures.info: only the game has the line '{line}'")
        );
        return differences;
    }

    private static IEnumerable<string> OnlyIn(
        IEnumerable<string> first,
        IEnumerable<string> second
    ) => first.Except(second, StringComparer.Ordinal).Order(StringComparer.Ordinal);
}
