# Waylith notices

The source files in this folder are decompiled from RimWorld 1.7's `Waylith.dll` (namespace
`Waylith.Graphics.Textures` and those below it) and modified: they are moved into the
`AssetPackBaker.Waylith` namespace and made internal. The game's own encoders and mip filter are
written differently, but produced the same bytes as these in RimWorld 1.7.5041 rev1065. RimWorld
credits its texture encoders (`Bc1BlockEncoder`, `Bc4BlockEncoder`,
`Bc7BlockEncoder`, `Bc7PackFlags`) as derived from Basis Universal and bc7enc_rdo, under the
notices below.

## Keeping the files up to date

Run `scripts/check_asset_pack_baker.sh` after an update of the game, also with a few mod folders as arguments.
It bakes the same files with AssetPackBaker and the installed game, and compares the packs. If they are the
same, change the build named above to the installed one, which the script prints.
`scripts/release_preflight.sh` reports a problem while the two builds differ.

If they differ, find the cause in the game's code (decompiler aliases `waylith17`, `unitystubs17` and
`assetbake`):

| Difference | Game code | Code here |
| --- | --- | --- |
| Which files are baked, and the settings | `UnityStubs.ModAssetPacks`, `Waylith.AssetBake.ContentSources` | `../PackBaker.cs`, `../DefTextureFlags.cs` |
| Entry names, `bake.manifest`, `textures.info` | `Waylith.AssetBake.ContentPass`, `Waylith.Assets.AssetPackManifest`, `Waylith.Assets.AssetPackTextureInfo` | `../AssetPackWriter.cs` |
| Decoding of image files | `Waylith.Rendering.GpuTextureService.DecodeTextureFile`, `Waylith.Graphics.Textures.PngChunkSanitizer` | `../TextureBaker.cs`, `PngChunkSanitizer.cs` |
| Format and swizzle | `Waylith.Graphics.Textures.TextureBakeSettings`, `TextureEncodingRules` in the same namespace | `../TextureBaker.cs` |
| Mip maps | `Waylith.Graphics.Textures.TexturePixelData`, `Waylith.Graphics.Textures.Mips.KaiserMipFilter` | `../MipChain.cs`, `KaiserMipFilter.cs`, `SrgbBytes.cs` |
| Compressed blocks | `Bc4BlockEncoder` and `Bc7BlockEncoder` in `Waylith.Graphics.Textures.BlockCompression` | the files of the same names; `Bc4BlockEncoder.cs` also uses `Bc1BlockEncoder.cs` |
| Header, or the order of the blocks' bytes | `Waylith.Graphics.Textures.DdsFile`, `Waylith.Graphics.Textures.BlockCompression.Bc7StreamSplit` | `../DdsWriter.cs`, `Bc7StreamSplit.cs` |

To replace a file in this folder, decompile the type, move it into the `AssetPackBaker.Waylith` namespace and
make it internal. Then format it, build with no warnings, and run the script and
`scripts/test_tools.sh AssetPackBaker.Tests`. If the game credits other sources for its encoders by then, update the notices below.

## Basis Universal (Apache License 2.0)

Licensed under the Apache License, Version 2.0; see `LICENSE-Apache-2.0.txt`. Basis Universal's
NOTICE file:

> Basis Universal™ Supercompressed GPU Texture Compression Library
>
> Copyright © 2016–2026 Binomial LLC.
> All rights reserved except as granted under the [Apache 2.0 license](https://github.com/BinomialLLC/basis_universal/blob/master/LICENSE).
> "Basis Universal" is a trademark of Binomial LLC.

## bc7enc_rdo (MIT)

```
Copyright(c) 2020-2021 Richard Geldreich, Jr.
Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files(the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and / or sell copies
of the Software, and to permit persons to whom the Software is furnished to do
so, subject to the following conditions :
The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
