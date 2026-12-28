## A class with a static texture field needs `[StaticConstructorOnStartup]`
<!-- hint cs: \bstatic (readonly )?Texture2D \w+ -->

**Symptom:** `Type Foo probably needs a StaticConstructorOnStartup attribute, because it has a field _tex of type Texture2D. All assets must be loaded in the main thread.`

**Do:** put the attribute on the class. It needs no static constructor. That also applies if the texture is only loaded on first use, with `ContentFinder<Texture2D>.Get` in a method.

**Why:** at startup, the game looks through all types for static `Texture2D`, `Material` and `Shader` fields, and warns about each class without the attribute. With it, the game runs the static initializers on the main thread.

## To color world tiles in a `WorldDrawLayer`, use `WorldMaterials.VertexColorTransparent`
<!-- hint cs,search: \bWorldDrawLayer|\bWorldOverlayTransparent\b -->

**Symptom:** a layer that writes `subMesh.colors` regenerates without an error, but nothing is visible.

**Do:** use `new Material(WorldMaterials.VertexColorTransparent)`, as vanilla's `WorldDrawLayer_DebugNoise` does. Build each tile as a triangle fan from `Find.WorldGrid.GetTileVertices(tile, verts)`, with the vertices raised about 0.012 along their normal, so that the color is above the terrain. To register the layer, add its type to `worldDrawLayers` of the Surface `PlanetLayerDef` with a `PatchOperationAdd`.

**Why:** `ShaderDatabase.WorldOverlayTransparent` and the pollution shader use only the material's color, not those of the vertices.

## `Graphic_StackCount` and `Graphic_Random` load a folder of PNGs: use `Graphic_Single` for one file
<!-- hint defs: \bGraphic_StackCount\b -->

**Symptom:** `Collection cannot init: No textures found at path Things/Item/Drug/MyThing`, and the thing is magenta.

**Do:** either

- set `<graphicClass>Graphic_Single</graphicClass>`, if the look doesn't depend on the size of the stack, or
- make `<texPath>` a folder with the PNGs: any names will do, but for the looks of a small, medium and full stack, use names that end in `_a`, `_b` and `_c`, as in vanilla's `Things/Item/Drug/Penoxycyline/Penoxycyline_a.png`.

**Why:** both classes extend `Graphic_Collection`, which loads every PNG in the folder.

## Don't call `ContentFinder.Get` in a field or static initializer of a `Mod` class
<!-- hint cs: \bstatic (readonly )?Texture2D \w+\s*=\s*ContentFinder -->

**Symptom:** `Tried to get a resource "..." from a different thread. All resources must be loaded in the main thread.`

**Do:** load the texture when it is first used, in `DoSettingsWindowContents` or another method that runs on the main thread, with a `static bool` that says whether that was done. The same applies to every class that the `Mod` class touches when it is created.

**Why:** `LoadedModManager.CreateModClasses` creates `Mod` classes on another thread. `[StaticConstructorOnStartup]` doesn't help, since creating the class runs its static initializers there, before the pass for the attribute.
