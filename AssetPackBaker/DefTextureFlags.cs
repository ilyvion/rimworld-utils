// DefTextureFlags.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Xml;

namespace AssetPackBaker;

/// <summary>
/// Textures a load folder's Defs mark with <c>&lt;borderMipMaps&gt;true&lt;/borderMipMaps&gt;</c>
/// or <c>&lt;uncompressed&gt;true&lt;/uncompressed&gt;</c> next to their <c>&lt;texPath&gt;</c>.
/// </summary>
internal sealed class DefTextureFlags
{
    private readonly List<string> borderMipMaps = [];
    private readonly List<string> uncompressed = [];

    private DefTextureFlags() { }

    /// <summary>
    /// Reads the flags from the Defs of <paramref name="loadFolder"/>. Files that can't be read are
    /// named in <paramref name="log"/> and skipped, as the game's bake skips them.
    /// </summary>
    public static DefTextureFlags For(string loadFolder, Action<string>? log = null)
    {
        DefTextureFlags flags = new();
        var defs = Path.Combine(loadFolder, "Defs");
        if (Directory.Exists(defs))
        {
            foreach (
                var file in Directory.EnumerateFiles(defs, "*.xml", SearchOption.AllDirectories)
            )
            {
                XmlDocument document = new();
                try
                {
                    document.Load(file);
                }
                catch (Exception e)
                {
                    log?.Invoke(
                        $"{file}: any <borderMipMaps> and <uncompressed> in it are ignored, since it "
                            + $"can't be read: {e.Message}"
                    );
                    continue;
                }
                AddMarked(document, "borderMipMaps", flags.borderMipMaps);
                AddMarked(document, "uncompressed", flags.uncompressed);
            }
        }
        return flags;
    }

    /// <summary>Whether the texture at <paramref name="fullPath"/> is marked for border mip maps.</summary>
    public bool WantsBorderMipMaps(string fullPath) => IsMarked(fullPath, borderMipMaps);

    /// <summary>Whether the texture at <paramref name="fullPath"/> is marked to stay uncompressed.</summary>
    public bool WantsUncompressed(string fullPath) => IsMarked(fullPath, uncompressed);

    private static void AddMarked(XmlDocument document, string flag, List<string> suffixes)
    {
        foreach (XmlElement element in document.SelectNodes("//" + flag)!)
        {
            if (
                !string.Equals(element.InnerText.Trim(), "true", StringComparison.OrdinalIgnoreCase)
            )
            {
                continue;
            }
            var texPath = element.ParentNode?["texPath"]?.InnerText.Trim();
            if (!string.IsNullOrEmpty(texPath))
            {
                suffixes.Add("/Textures/" + texPath.Replace('\\', '/').Trim('/'));
            }
        }
    }

    /// <summary>
    /// Whether the path, minus its extension, ends with the path of a marked texture.
    /// </summary>
    private static bool IsMarked(string fullPath, List<string> suffixes)
    {
        if (suffixes.Count == 0)
        {
            return false;
        }
        var path = fullPath.Replace('\\', '/');
        path = path[..^Path.GetExtension(path).Length];
        return suffixes.Any(suffix => path.EndsWith(suffix, StringComparison.OrdinalIgnoreCase));
    }
}
