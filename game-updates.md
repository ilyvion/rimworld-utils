# After an update of RimWorld 1.7

What to check again when a new build of 1.7 is installed. The installed build is in the game's `Version.txt`. Restart the decompiler MCP first if it was running during the update, so that it doesn't show the old code.

## Scripts to run

| Script | Checks |
| --- | --- |
| `scripts/check_asset_pack_baker.sh` | AssetPackBaker still makes the same packs as the game. `AssetPackBaker/Waylith/NOTICE.md` says what to do with the result, and names the build of the last comparison. |
| `scripts/game-runtime-tests/test_run_on_game_runtime.py` | Programs still run on the game's .NET runtime. |

## Game bugs that may be fixed

If a bug is still there, change the build in its row. If it is fixed, remove its workaround and its row; `lore-format.md` says when to delete a lore entry.

| Bug | Described in | Look at | Last seen in |
| --- | --- | --- | --- |
| The bake doesn't notice edits to a linked sound | `lore/assets.md`, "delete every old `Assets.zip`" | `AssetPackManifest.Stamp` (`waylith17`), `ContentPackBaker.Bake` (`assetbake`): is the stamp still that of the link? | 1.7.5041 rev1065 |
| The bake writes a pack that can't be opened for a folder with nothing to bake | The same entry | `ContentPackBaker.Bake` (`assetbake`), `AssetPack.TryOpen` (`waylith17`): is a pack with an empty manifest still written and rejected? | 1.7.5041 rev1065 |
| The bake leaves the old pack of a folder that lost its `Textures/` and `Sounds/` | The same entry | `ModAssetPacks.HasBakeableContent` (`unitystubs17`) and its callers, `Workshop.BakeAndUpload` (`rw17`) and `ModAssetPackBake.BakeMod` (`rimworldhost17`): does anything delete the old pack? | 1.7.5041 rev1065 |
