// Images.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Buffers.Binary;
using System.IO.Compression;
using System.IO.Hashing;
using StbImageWriteSharp;

namespace AssetPackBaker.GameCheck;

/// <summary>Writes image files whose pixels come from a function.</summary>
internal static class Images
{
    public static byte[] Png(
        int width,
        int height,
        Func<int, int, (byte R, byte G, byte B, byte A)> pixel
    )
    {
        using MemoryStream stream = new();
        new ImageWriter().WritePng(
            Rgba(width, height, pixel),
            width,
            height,
            ColorComponents.RedGreenBlueAlpha,
            stream
        );
        return stream.ToArray();
    }

    public static byte[] Tga(
        int width,
        int height,
        Func<int, int, (byte R, byte G, byte B, byte A)> pixel
    )
    {
        using MemoryStream stream = new();
        new ImageWriter().WriteTga(
            Rgba(width, height, pixel),
            width,
            height,
            ColorComponents.RedGreenBlueAlpha,
            stream
        );
        return stream.ToArray();
    }

    public static byte[] Jpg(
        int width,
        int height,
        Func<int, int, (byte R, byte G, byte B, byte A)> pixel
    )
    {
        using MemoryStream stream = new();
        new ImageWriter().WriteJpg(
            Rgba(width, height, pixel),
            width,
            height,
            ColorComponents.RedGreenBlueAlpha,
            stream,
            quality: 90
        );
        return stream.ToArray();
    }

    /// <summary>A PNG with 16 bits per RGBA channel.</summary>
    public static byte[] Png16(
        int width,
        int height,
        Func<int, int, (ushort R, ushort G, ushort B, ushort A)> pixel
    )
    {
        using MemoryStream raw = new();
        Span<byte> samples = stackalloc byte[8];
        for (var y = 0; y < height; y++)
        {
            raw.WriteByte(0); // filter: none
            for (var x = 0; x < width; x++)
            {
                var (r, g, b, a) = pixel(x, y);
                BinaryPrimitives.WriteUInt16BigEndian(samples, r);
                BinaryPrimitives.WriteUInt16BigEndian(samples[2..], g);
                BinaryPrimitives.WriteUInt16BigEndian(samples[4..], b);
                BinaryPrimitives.WriteUInt16BigEndian(samples[6..], a);
                raw.Write(samples);
            }
        }
        using MemoryStream compressed = new();
        using (ZLibStream zlib = new(compressed, CompressionLevel.Optimal, leaveOpen: true))
        {
            raw.WriteTo(zlib);
        }

        var header = new byte[13];
        BinaryPrimitives.WriteInt32BigEndian(header, width);
        BinaryPrimitives.WriteInt32BigEndian(header.AsSpan(4), height);
        header[8] = 16; // bit depth
        header[9] = 6; // color type: RGBA

        using MemoryStream png = new();
        png.Write([0x89, (byte)'P', (byte)'N', (byte)'G', 0x0D, 0x0A, 0x1A, 0x0A]);
        WriteChunk(png, "IHDR"u8, header);
        WriteChunk(png, "IDAT"u8, compressed.ToArray());
        WriteChunk(png, "IEND"u8, []);
        return png.ToArray();
    }

    /// <summary>A PNG with an extra chunk after its header chunk.</summary>
    public static byte[] WithChunk(byte[] png, ReadOnlySpan<byte> type, byte[] data)
    {
        const int HeaderEnd = 33; // signature and IHDR
        using MemoryStream stream = new();
        stream.Write(png.AsSpan(0, HeaderEnd));
        WriteChunk(stream, type, data);
        stream.Write(png.AsSpan(HeaderEnd));
        return stream.ToArray();
    }

    private static byte[] Rgba(
        int width,
        int height,
        Func<int, int, (byte R, byte G, byte B, byte A)> pixel
    )
    {
        var rgba = new byte[width * height * 4];
        for (var y = 0; y < height; y++)
        {
            for (var x = 0; x < width; x++)
            {
                var (r, g, b, a) = pixel(x, y);
                var i = ((y * width) + x) * 4;
                (rgba[i], rgba[i + 1], rgba[i + 2], rgba[i + 3]) = (r, g, b, a);
            }
        }
        return rgba;
    }

    private static void WriteChunk(Stream png, ReadOnlySpan<byte> type, byte[] data)
    {
        Span<byte> field = stackalloc byte[4];
        BinaryPrimitives.WriteInt32BigEndian(field, data.Length);
        png.Write(field);
        png.Write(type);
        png.Write(data);
        BinaryPrimitives.WriteUInt32BigEndian(field, Crc32.HashToUInt32([.. type, .. data]));
        png.Write(field);
    }
}
