# Waylith notices

The source files in this folder are decompiled from RimWorld 1.7's `Waylith.dll` (namespace
`Waylith.Graphics.Textures` and those below it) and modified: they are moved into the
`AssetPackBaker.Waylith` namespace and made internal. The game's own encoders and mip filter are
written differently, but produced the same bytes as these in RimWorld 1.7.5041 rev1065. RimWorld
credits its texture encoders (`Bc1BlockEncoder`, `Bc4BlockEncoder`,
`Bc7BlockEncoder`, `Bc7PackFlags`) as derived from Basis Universal and bc7enc_rdo, under the
notices below.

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
