# Lore entries

How to add, change and retire entries in `lore/`. `scripts/check_agent_docs.py` checks the format.

## Format

````markdown
## Set `vanishIfMouseDistant = false` on a FloatMenu opened away from the cursor
<!-- hint cs,search: \bvanishIfMouseDistant\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a menu opened from code closes at once, without a click, or is drawn faded.

**Do:** set `floatMenu.vanishIfMouseDistant = false` before adding the menu to the `WindowStack`.

**Why:** `FloatMenu.UpdateBaseColor()` fades a menu that is more than 5 px from the cursor, and closes it beyond 100 px.
````

- **Heading**: the rule itself, or the fact if there is nothing to do, in at most 120 characters. The hook and `rg '^## '` show only the heading, so it has to say when the entry applies. Name the API. If the rule holds only for some versions, start with them ("On 1.7, …", "Before 1.7, …").
- **Hints**: `<!-- hint <kinds>: <regex> -->`, one or more. The hook `~/.claude/hooks/suggest-lore.py` shows the entry when a regex matches an edit or a decompiler search; its header lists the kinds. Add one if an API name or tag reveals that the entry applies, and make it narrow enough not to match ordinary code. Leave it out if nothing specific does.
- **Checked**: `<!-- checked: <versions> -->`, the game versions whose code or defs, or a test, confirmed the entry's claims. Leave it out if nobody checked them.

The fields come in this order. Each is a paragraph that starts with its label, and can go on with lists, tables and code until the next one. Use no other labels at the start of a line.

| Field | Contents |
| --- | --- |
| `**Symptom:**` | What an agent sees when it goes wrong: the exact error text, or the visible behavior. Leave it out if the entry isn't about a failure. |
| `**Do:**` | Required. What to do, with a sample if the code isn't obvious. For a fact, what it means for the code. |
| `**Why:**` | The mechanism, as far as it helps to apply the rule to another case or keeps an agent from 'fixing' it back. Leave out why the mistake is tempting. |
| `**Unverified:**` | Which claims nobody has checked, and what would settle them. |

An entry holds one rule. Split it if two parts apply in different situations.

## Samples

Agents copy samples, so a sample follows the rules for mod code in `CLAUDE.shared.md`:

- Reach non-public members through `Publicize`, with the item in the sample or the text, and name patched methods with `nameof`.
- Handle null instead of using `!`, and get the mod's own methods from delegates, not `AccessTools`.
- Return `false` from a prefix only under a narrow condition that the sample shows.
- Log in a `catch`, unless the exception is the answer that the code is after. Then say so in a comment.
- Translate text that the player sees: `"MyMod.Key".Translate()`. A project with `UseLanguageData` uses the generated member for it.
- If a sample needs ilyvion's Laboratory, say so, and give the version of the feature and what to do without it.
- Say which game versions a sample is for if it doesn't work on all supported ones.
- Make it compile on 1.6 and 1.7. The only placeholder in code is `{ ... }` for a body that is left out; use a comment elsewhere. Give types and the statements that use them a block each.

`scripts/check_lore_samples.py` compiles every C# block on 1.6 and 1.7, and checks that the methods, fields and properties in `[HarmonyPatch]` and `AccessTools` lookups exist, that no patch is on an abstract method, and that the patches' parameters have the originals' names. It can't check a target that is only known at runtime, and lists those as 'not checked'. For a new one, add a `// sample: <file>.md: <part of the heading>` line to a file in `LoreSamples.Check/Samples/`, inside the class or method that the block belongs in, with stand-ins for what it uses but doesn't show. After changing a heading, correct the line that names it.

## When to add an entry

Add one when something about the game, Harmony or the build cost time to find out and can come up again in another mod. Before that, search `lore/` for it, and extend the entry that covers it. What only concerns one mod goes in its `CLAUDE.local.md` or a code comment.

Choose the file by what an agent is working on when it needs the entry, as described in the table in `CLAUDE.shared.md`. For a new file, add a row there.

Check each claim with the decompiler MCP or the vanilla defs, on 1.6 and 1.7, and add the `checked` comment. Put what is left in `**Unverified:**`.

On 1.7, `Assembly-CSharp` alone doesn't settle two kinds of claims:

- **The .NET runtime or Harmony** (patches, hashes, exception messages, reflection, loading of assemblies): write a small program that shows it, and run it with `scripts/run_on_game_runtime.sh <file.cs>`. The game's runtime is a modified .NET, so `dotnet run`, and unit tests where the game isn't installed, can give another result.
- **The engine** (IMGUI, cameras, drawing, input, sound, assets): read the engine's code in the decompiler contexts `unitystubs17` (the `UnityEngine` types), `waylith17` and `rimworldhost17` (rendering, windows and text).

## When to change or retire one

- **Wrong**: correct it as soon as you find out. If nothing true is left, delete it.
- **Checked**: update the `checked` comment, say in the text where versions differ, and remove what was settled from `**Unverified:**`.
- **No longer needed**: delete an entry when no supported version has the behavior, or when a build error or analyzer reports the mistake with its fix.
- **Renamed**: correct the references to the old heading, which `scripts/check_agent_docs.py` reports.

Run `scripts/check_agent_docs.py` afterwards, and `scripts/check_lore_samples.py` if the entry has a C# sample.
