// SampleMod.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace AssetPackBaker.GameCheck;

/// <summary>
/// Writes a load folder with a texture for each choice a baker makes: format, swizzle, mip map
/// filter, transparency, size and file type, and with links to textures and sounds.
/// </summary>
internal static class SampleMod
{
    private const string Defs = """
        <Defs>
          <ThingDef><graphicData>
            <texPath>Border</texPath><borderMipMaps>true</borderMipMaps>
          </graphicData></ThingDef>
          <ThingDef><graphicData>
            <texPath>MarkedUncompressed</texPath><uncompressed>true</uncompressed>
          </graphicData></ThingDef>
        </Defs>
        """;

    public static void Write(string folder)
    {
        void Add(string path, byte[] content)
        {
            path = Path.Combine(folder, path);
            _ = Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            File.WriteAllBytes(path, content);
        }

        Add("Defs/Flags.xml", System.Text.Encoding.UTF8.GetBytes(Defs));

        // BC7, with blocks of every kind: flat, smooth, noisy, with edges and with transparency.
        Add("Textures/Mixed.png", Images.Png(512, 512, Mixed));
        Add("Textures/Noise.png", Images.Png(128, 128, Noise));
        Add("Textures/OpaqueNoise.png", Images.Png(128, 128, (x, y) => Opaque(Noise(x, y))));
        Add("Textures/Smooth.png", Images.Png(256, 128, Smooth));
        Add("Textures/OpaqueSmooth.png", Images.Png(128, 256, (x, y) => Opaque(Smooth(x, y))));
        Add("Textures/Cutout.png", Images.Png(128, 128, Cutout));
        Add("Textures/Flat.png", Images.Png(64, 64, (_, _) => (12, 200, 99, 255)));
        Add("Textures/Invisible.png", Images.Png(64, 64, (x, y) => Noise(x, y) with { A = 0 }));

        // BC4, with each swizzle.
        Add("Textures/Gray.png", Images.Png(128, 128, (x, y) => Channels(x, y, null, null)));
        Add("Textures/Red.png", Images.Png(128, 128, (x, y) => Channels(x, y, 0, 0)));
        Add("Textures/RedGray.png", Images.Png(64, 64, (x, y) => Channels(x, y, null, 0)));
        Add("Textures/RedOne.png", Images.Png(64, 64, (x, y) => Channels(x, y, 255, 0)));

        // Sizes around the limit for raw textures, odd sizes and long, thin ones.
        Add("Textures/Small.png", Images.Png(16, 16, Mixed));
        Add("Textures/AboveSmall.png", Images.Png(17, 16, Mixed));
        Add("Textures/Odd.png", Images.Png(37, 53, Mixed));
        Add("Textures/OddGray.png", Images.Png(61, 35, (x, y) => Channels(x, y, null, null)));
        Add("Textures/Wide.png", Images.Png(200, 3, Mixed));
        Add("Textures/Tall.png", Images.Png(1, 90, Mixed));

        // Textures that a name or a def changes the bake of.
        Add("Textures/Named_Uncompressed.png", Images.Png(64, 48, Mixed));
        Add("Textures/MarkedUncompressed.png", Images.Png(48, 64, Mixed));
        Add("Textures/Border.png", Images.Png(96, 64, Mixed));

        // Other file types, 16 bits per channel, a chunk that isn't valid, and a duplicate.
        Add("Textures/Targa.tga", Images.Tga(64, 64, Mixed));
        Add("Textures/Jpeg.jpg", Images.Jpg(64, 64, Smooth));
        Add(
            "Textures/Deep.png",
            Images.Png16(
                64,
                64,
                (x, y) =>
                    (
                        Deep(x, y, 0),
                        Deep(x, y, 1),
                        Deep(x, y, 2),
                        x < 32 ? ushort.MaxValue : Deep(x, y, 3)
                    )
            )
        );
        Add(
            "Textures/InvalidChunk.png",
            Images.WithChunk(Images.Png(64, 64, Smooth), "1abc"u8, [1, 2, 3])
        );
        Add("Textures/Folder/Copy.png", Images.Png(128, 128, Noise));

        Add("Sounds/Sound.wav", [.. Enumerable.Range(0, 5000).Select(i => Random(i, 0, 0))]);
        Add("Sounds/Sound.ogg", [.. Enumerable.Range(0, 5000).Select(i => Random(i, 1, 0))]);

        // Links, which bakers follow for sounds and skip for textures.
        Add("Linked/File.png", Images.Png(32, 32, Mixed));
        Add("Linked/File.ogg", [1]);
        Add("Linked/Folder/Inside.png", Images.Png(32, 32, Smooth));
        Add("Linked/Folder/Inside.ogg", [2]);
        foreach (
            var (part, extension) in (ReadOnlySpan<(string, string)>)
                [("Textures", ".png"), ("Sounds", ".ogg")]
        )
        {
            _ = File.CreateSymbolicLink(
                Path.Combine(folder, part, "LinkedFile" + extension),
                Path.Combine(folder, "Linked", "File" + extension)
            );
            _ = Directory.CreateSymbolicLink(
                Path.Combine(folder, part, "LinkedFolder"),
                Path.Combine(folder, "Linked", "Folder")
            );
        }
    }

    private static (byte R, byte G, byte B, byte A) Mixed(int x, int y) =>
        (((x / 32) + (y / 32 * 3)) % 5) switch
        {
            0 => Smooth(x, y),
            1 => Opaque(Smooth(y, x)),
            2 => Noise(x, y),
            3 => Cutout(x, y),
            _ => ((x / 5) + (y / 3)) % 2 == 0
                ? ((byte)250, (byte)30, (byte)20, (byte)255)
                : Smooth(x, y),
        };

    private static (byte R, byte G, byte B, byte A) Noise(int x, int y) =>
        (Random(x, y, 0), Random(x, y, 1), Random(x, y, 2), Random(x, y, 3));

    private static (byte R, byte G, byte B, byte A) Smooth(int x, int y) =>
        ((byte)(x * 2), (byte)(y * 2), (byte)(255 - x - y), (byte)(55 + ((x + (y * 3)) % 200)));

    /// <summary>A disc in each 64x64 tile, with noise under the transparent pixels around it.</summary>
    private static (byte R, byte G, byte B, byte A) Cutout(int x, int y)
    {
        var (dx, dy) = ((x % 64) - 32, (y % 64) - 32);
        var outside = Math.Sqrt((dx * dx) + (dy * dy)) - 24;
        return outside >= 1
            ? Noise(x, y) with
            {
                A = 0,
            }
            : Smooth(x, y) with
            {
                A = outside <= 0 ? (byte)255 : (byte)(255 - (outside * 255)),
            };
    }

    private static (byte R, byte G, byte B, byte A) Opaque(
        (byte R, byte G, byte B, byte A) pixel
    ) => pixel with { A = 255 };

    /// <summary>An opaque pixel whose green and blue repeat red where they are null.</summary>
    private static (byte R, byte G, byte B, byte A) Channels(int x, int y, byte? green, byte? blue)
    {
        var red = x % 64 < 32 ? (byte)(x + (y * 2)) : Random(x, y, 0);
        return (red, green ?? red, blue ?? red, 255);
    }

    private static ushort Deep(int x, int y, int channel) =>
        (ushort)((Random(x, y, channel) << 8) | Random(x, y, channel + 4));

    /// <summary>A byte that looks random, and is the same in every run.</summary>
    private static byte Random(int x, int y, int channel)
    {
        unchecked
        {
            var hash = ((uint)x * 374761393) + ((uint)y * 668265263) + ((uint)channel * 2246822519);
            hash = (hash ^ (hash >> 13)) * 1274126177;
            return (byte)(hash ^ (hash >> 16));
        }
    }
}
