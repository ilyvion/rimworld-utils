## Point `<texPath>` at vanilla textures instead of copying them
<!-- checked: 1.6, 1.7 -->

**Do:** to reuse vanilla art, as in `<texPath>Things/Pawn/Humanlike/Apparel/ShirtBasic/ShirtBasic</texPath>`, use its path and ship no file. Never ship a placeholder under a vanilla path.

**Why:** the lookup covers the active mods, Core and the DLCs. A file at the same path in your mod replaces the vanilla one everywhere.

## Put textures and sounds in a folder named after the mod
<!-- checked: 1.6, 1.7 -->

**Do:** use descriptive paths under your own folder: `UI/YourMod/Settings/MainButton`, not `UI/Icon`.

**Why:** paths are shared by all mods, so a generic one collides with other mods' files.

## Placeholder `.ogg` files must be valid Vorbis streams, not empty files
<!-- checked: 1.6, 1.7 -->

**Symptom:** when the game starts, `FMOD error: Unsupported file or audio format.` on 1.6, or `Exception loading UnityEngine.AudioClip from file.` with `miniaudio could not decode the sound` on 1.7.

**Do:** make a silent file:

```bash
ffmpeg -f lavfi -i anullsrc=r=22050:cl=mono -t 0.5 -c:a libvorbis out.ogg
```

**Why:** the game loads every file in `Sounds/` at startup, also those that no def uses, and a file that can't be decoded gives no clip.

**Unverified:** that an empty or truncated file gives exactly these messages. Starting each version with such a file would settle it.

## Use an existing path in a WorldObjectDef's `<expandingIconTexture>`: a missing one logs an error every frame
<!-- hint defs: <expandingIconTexture> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** thousands of `Could not load Texture2D` errors while the world map is shown.

**Do:** use a texture that you ship (`UI/YourMod/SomeIcon`), or one of Core's:

- `World/WorldObjects/Expanding/` with `Ambush`, `Camp`, `Caravan`, `DestroyedSettlement`, `JourneyDestination`, `PeaceTalks`, `RoutePlannerWaypoint`, `TravelingShuttle` or `TravelingTransportPods`
- `World/WorldObjects/Expanding/Sites/` with `Ambush`, `DownedRefugee`, `ItemStash`, `Manhunters`, `Outpost`, `PreciousLump`, `Prisoner`, `SleepingPawns` or `Turrets`

Don't copy a SitePartDef's `<siteTexture>` path into it. Those are in another folder with similar names, and `World/WorldObjects/Sites/GenericSite` exists only there.

**Why:** the getter `WorldObjectDef.ExpandingIconTexture` tries to load a missing texture again on every draw. A path from an inactive DLC fails in the same way.

## A MainButtonDef's `<iconPath>` must point at an existing PNG
<!-- hint defs: <iconPath> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Could not load Texture2D at 'UI/MainButtons/MyButton' in any active mod or in base resources.`, several times per frame.

**Do:** create the PNG at that path. A 64×64 white silhouette on a transparent background will do for a start.

**Why:** the getter `MainButtonDef.Icon` tries to load a missing texture again each time that the bottom bar reads it.

## 'Could not load Texture2D/AudioClip': check the path, the DLC, the load folder and the installed copy
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Could not load Texture2D at '...'` or `Could not load AudioClip at '...'`, in some cases followed by `for def '...'`, for a file that seems to be there.

**Do:** check for each of these:

- The path in the def has backslashes, a leading slash, a `.png` or `.ogg` extension, or the wrong casing (which matters for a mod's files on every platform).
- The path is from a DLC that isn't active.
- The file isn't in `Textures/` or `Sounds/` of a folder that `LoadFolders.xml` loads for the running version.
- The game loads another copy of the mod than the one you edited.
- The path is for another kind of field, such as a `<siteTexture>` path in `<expandingIconTexture>`.

If a texture or sound is wrong only in a release, or doesn't change when its file is edited, the cause is usually the asset pack: see the next entry.

## On 1.7, releases load textures and sounds from `Assets.zip`, and local builds from the loose files
<!-- hint defs: <(borderMipMaps|uncompressed)> -->
<!-- hint cs,search: \b(ModAssetPacks|ContentPacks?|BakeModAssetPacks)\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a texture or sound is wrong only in a release, or doesn't change when its file in a downloaded release is replaced.

**Do:** to reproduce a release's textures and sounds locally, run this in the mod's root, then build or launch as usual, which copies the packs with the load folders:

```bash
dotnet run --project ../rimworld-utils/AssetPackBaker/AssetPackBaker.csproj --configuration Release -- .
```

Delete every `Assets.zip` it wrote when done. The mods' `.gitignore` files don't list them, and a leftover pack hides later edits to the loose files. After replacing a texture in a downloaded release, delete that load folder's `Assets.zip` to see the change.

**Why:** an asset pack is an `Assets.zip` in a load folder (`Common/Assets.zip`, `1.7/Assets.zip`), holding that folder's `Textures/`, already compressed and with mip maps, and its `Sounds/`. RimWorld 1.7 and later read it; earlier versions ignore it.

| Build | Has packs |
| --- | --- |
| CI and releases (`build_mod.yml`), for a mod that supports 1.7 or later | Yes, next to the loose files, unless the workflow passes `bake_asset_packs: false` |
| `scripts/build.sh`, and so `run_tests.sh` and GABS launches | No, so tests never load one |

For a file that is in the pack, the game uses the packed version even if the loose file is different or missing. The exception is a pack with an `Assets.zip.stamps` file next to it, which the game writes when it bakes one itself (`-BakeModAssetPacks=<mod folder>`, or an upload from the in-game mod list): there, a loose file that was edited after the bake is used instead. AssetPackBaker, which CI uses, writes no stamps.

What the pack can change:

- Textures are compressed as BC7, or as BC4 if they are opaque and use a single channel. They stay uncompressed if they are at most 16×16, their file name ends in `_Uncompressed`, or a def marks them with `<uncompressed>`.
- `<borderMipMaps>` or `<uncompressed>` in a def applies to a packed texture only if the def is in the `Defs` folder of the same load folder and has the `<texPath>` next to it. Defs added or changed by XML patches don't count.
- Baking fails if a `.png`, `.jpg` or `.psd` file holds another format, and skips symbolic links under `Textures/`.

## On 1.7, delete every old `Assets.zip` before baking with the game itself, which can keep outdated packs
<!-- hint cs,search: \b(ModAssetPacks|BakeModAssetPacks|BakeForUpload|BakeAndUpload)\b -->
<!-- checked: 1.7 -->

**Symptom:** after a bake with `-BakeModAssetPacks=<mod folder>` or an upload from the in-game mod list, players hear the old version of an edited sound, or deleted textures and sounds still load. Or the game logs `Asset pack ... could not be opened and will be ignored: The pack's manifest is damaged`.

**Do:** delete `Assets.zip` and the `Assets.zip.*` files next to it in every load folder before the bake or upload, also if the upload doesn't build packs. Remove a `Textures/` or `Sounds/` folder that has nothing to bake. AssetPackBaker, which CI uses, has none of these problems.

**Why:** the game's bake goes wrong in three cases:

- **A sound that is a symbolic link to a file:** the bake follows the link, but `AssetPackManifest.Stamp` takes the size and time of the link itself. After an edit of the target, `ContentPackBaker.Bake` finds the same fingerprint and keeps the old pack.
- **A load folder with nothing to bake**, such as one whose `Textures/` is empty or holds only `.dds` files: it gets a pack with an empty manifest, which `AssetPack.TryOpen` rejects. The loose files still load.
- **A load folder that no longer has `Textures/` or `Sounds/`:** `ModAssetPacks.HasBakeableContent` leaves it out of the bake, so its old pack stays, is uploaded, and still provides its files. An upload with the pack option off keeps old packs too.

When `Workshop.BakeAndUpload` bakes a pack, or the mod contains links, it uploads a copy without the `Assets.zip.*` files. Without `Assets.zip.stamps`, an outdated pack wins over newer loose files.

**Unverified:** the result of a real upload, and how the bake treats links on Windows. Uploading a test mod, and baking one with a linked sound on Windows, would settle it.

## Get assets from the AssetBundles that RimWorld already loaded, not with `AssetBundle.LoadFromFile`
<!-- hint cs: \bAssetBundle\.LoadFrom -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** on 1.6 and earlier, `AssetBundle.LoadFromFile` returns null for a valid bundle, as if it were corrupt or from another Unity version.

**Do:** go through `myMod.Content.assetBundles.loadedAssetBundles` (a public `List<AssetBundle>`) and call `LoadAsset<T>("AssetName")` or `LoadAllAssets<T>()` on each. Keep `LoadFromFile` at most as a fallback.

- Name the bundle file without an extension: `IsAcceptableExtension` accepts no others. The `.manifest` file next to it is ignored.
- For several platforms, put `mybundle_win`, `mybundle_mac` and `mybundle_linux` under `AssetBundles/`. A bundle without such a suffix is loaded on every platform, also from a folder named after one; on 1.6 and earlier, it logs `Could not load asset bundle` on the others. 1.5 ignores the suffixes and loads every bundle.

**Why:** when mods load, `ModAssetBundlesHandler.ReloadAll` loads every file without an extension under `AssetBundles/` of each load folder (on 1.5, only of the mod's root), subfolders included. Unity can't load the same file twice on 1.6 and earlier. On 1.7, `LoadFromFile` opens a second copy.
