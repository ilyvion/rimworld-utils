## A class with a static texture field needs `[StaticConstructorOnStartup]`
<!-- hint cs: \bstatic (readonly )?Texture2D \w+ -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** in dev mode, `Type Foo probably needs a StaticConstructorOnStartup attribute, because it has a field _tex of type Texture2D. All assets must be loaded in the main thread.`

**Do:** put the attribute on the class. It needs no static constructor. That also applies if the texture is only loaded on first use, with `ContentFinder<Texture2D>.Get` in a method.

**Why:** at startup in dev mode, the game looks through all types for static fields of type `Texture`, `Material`, `Shader`, `Graphic`, `GameObject` or `MaterialPropertyBlock`, their subclasses and arrays of them, and warns about each class without the attribute. With it, the game runs the static initializers on the main thread.

## To color world tiles in a `WorldDrawLayer`, use `WorldMaterials.VertexColorTransparent`
<!-- hint cs,search: \bWorldDrawLayer|\bWorldOverlayTransparent\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a layer that writes `subMesh.colors` regenerates without an error, but the colors don't show.

**Do:** use `new Material(WorldMaterials.VertexColorTransparent)`, as vanilla's `WorldDrawLayer_DebugNoise` does. Build each tile as a triangle fan from `Find.WorldGrid.GetTileVertices(tile, verts)`, with each vertex raised by `vert.normalized * 0.02f`, as `WorldDrawLayer_SingleTile` does, so that the color is above the terrain. Add no `uvs`: on 1.7, the shader uses them to cut out all but the tile's border. To register the layer, add its type to `worldDrawLayers` of the Surface `PlanetLayerDef` with a `PatchOperationAdd`.

**Why:** `ShaderDatabase.WorldOverlayTransparent` uses only the material's color, not those of the vertices. `WorldOverlayTransparentLit` and `WorldOverlayTransparentLitPollution` do use them, but are lit by the sun.

**Unverified:** what the shaders do was read in 1.7's sources (`Data/Core/Shaders/World`). 1.6 has them only compiled; a layer with each shader in a 1.6 game would settle it.

## `Graphic_StackCount` and `Graphic_Random` load a folder of PNGs: use `Graphic_Single` for one file
<!-- hint defs: \bGraphic_StackCount\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Collection cannot init: No textures found at path Things/Item/Drug/MyThing`, and the thing has the texture for missing ones.

**Do:** either

- set `<graphicClass>Graphic_Single</graphicClass>`, if the look doesn't depend on the size of the stack, or
- make `<texPath>` a folder with the PNGs: `Graphic_StackCount` takes them in the order of their names, so end them in `_a`, `_b` and `_c`, as vanilla's `Things/Item/Resource/Silver/Silver_a` does. With two, the first is for a single item; with three, they are for a single item, a partial stack and a full one.

**Why:** both classes extend `Graphic_Collection`, which loads every texture in the folder except masks.

## Don't call `ContentFinder.Get` in a field or static initializer of a `Mod` class
<!-- hint cs: \bstatic (readonly )?Texture2D \w+\s*=\s*ContentFinder -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Tried to get a resource "..." from a different thread. All resources must be loaded in the main thread.`

**Do:** load the texture when it is first used, in `DoSettingsWindowContents` or another method that runs on the main thread, with a `static bool` that says whether that was done. The same applies to every class that the `Mod` class touches when it is created.

**Why:** `LoadedModManager.CreateModClasses` creates `Mod` classes on another thread. `[StaticConstructorOnStartup]` doesn't help, since creating the class runs its static initializers there, before the pass for the attribute.
