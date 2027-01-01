None of these mods ship hand-drawn icon assets: new UI icons (gizmos, toolbar buttons, status indicators, chevrons, etc.) are generated via an SVG → PNG pipeline. RimTest is the reference for it: the sources and PNGs in its `Common/Textures/UI/` (e.g. `RTRIconChevronCollapsed.svg`), and `Source/RimTestRedux/Core/Icons.cs`/`StatusStyle.cs` for the resulting texture fields and color mapping.

**Read [rimworld-art-style-guide.md](rimworld-art-style-guide.md) before drawing anything.** It governs the *visual* result; this doc covers which of its rules apply to which kind of icon, and the SVG → PNG production mechanics.

## Which style applies

| Icon | Style | Vanilla references (in the art source of the style guide's §5) |
|---|---|---|
| Command gizmo (the action buttons at the bottom of the screen) | §4d: bright, saturated flat fills with a bold black outline, 3px at 64x64 | `UI/Commands/` |
| Pictogram painted onto a building's or item's face | §4b: compact, a small fraction of the face, desaturated/metal-toned | `Things/Building/Power/PowerSwitch.psd` |
| Icon inside a window, tab or toolbar (buttons, chevrons, status indicators) | Flat fill with a dark outline: grey or white for a neutral action, a clear saturated color where the color carries meaning (green check, red cross, yellow plus/minus) | `UI/Buttons/`, `UI/Widgets/`, `UI/Icons/` |

§4b's advice to draw a single self-contained glyph, and to avoid shapes that read as a face, applies to all three. Don't carry its muted palette over to the other two.

## Producing the icon

1. Open the vanilla references for the icon's kind, then write a source SVG at 64x64 (`viewBox="0 0 64 64"`), simple shapes (`polyline`, `path`, etc.) on a transparent background.
    - Chevrons/arrows use `stroke-linecap="round"` (and `stroke-linejoin="round"`) for a softer look; `stroke-width="8"` at this viewBox reads well at in-game sizes.
    - Status icons (pass/fail/skip/unknown, etc.) use color-coded fills matching whatever semantic color palette the mod already defines for that status.
    - Use flat color without gloss or gradients.
2. Rasterize with ImageMagick: `magick -background none -density 384 <icon>.svg -resize 64x64 <icon>.png`. The high `-density` before downscaling gives clean anti-aliased edges instead of a blocky rasterization.
3. Copy the resulting PNG into the mod's `Common/Textures/UI/` (or equivalent) directory, then add a `ContentFinder<Texture2D>.Get("UI/IconName")` field for it wherever that mod centralizes its texture references (e.g. `Icons.cs`). A class with a static texture field needs `[StaticConstructorOnStartup]`, and an icon used by a `Mod` class or its settings window must be loaded lazily instead of in an initializer: see [lore/textures.md](../lore/textures.md).
4. Copy the SVG next to the PNG so it can be used for reference or to make adjustments later.
5. Before calling it done, compare the rendered PNG side-by-side against the vanilla references for its kind. Check color register, outline weight and detail density specifically, not just overall shape.

**Naming**: RimWorld's paths are a shared namespace across every installed mod, so a generic name like `icon_log.png` risks colliding with another mod's asset. Prefix filenames with a short per-mod code (RimTest Redux uses `RTR`) and use RimWorld's own `PascalCase` convention instead of `snake_case`, e.g. `RTRIconLog`, `RTRIconStatusPass`, `RTRIconChevronCollapsed`.
