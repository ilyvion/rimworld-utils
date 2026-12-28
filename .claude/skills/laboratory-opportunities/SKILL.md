---
name: laboratory-opportunities
disable-model-invocation: true
description: "Find features that ilyvion's Laboratory has gained since the version a mod asks for in its VersionCheckDef, and that the mod could make use of. Research only: writes no code. Use when asked what a mod could use from newer versions of the Laboratory, or invoked as /laboratory-opportunities [--since <version>] [--file <filename>]."
argument-hint: "[--since <version>] [--file <filename>] [FOCUS...]"
---

# Find uses for new Laboratory features

The raw arguments are: $ARGUMENTS

- `--since <version>`: look at everything after this version of the library instead of the one the mod asks for. Use it to look at features that the mod could already use without a newer version.
- `--file <filename>`: `OUTPUT_FILE`, where the report is saved. Without it, the report is only shown to the user.
- Anything else is `FOCUS`: a feature, area or part of the library to concentrate on. Without it, cover the whole mod.

**This is a research task. Write no code and change no project file.** The only project file written is `OUTPUT_FILE`.

## 1. Check the version the mod asks for

Run both, from the mod's root, in parallel:

```
.claude/skills/laboratory-opportunities/laboratory_features.py [--since <version>] > <scratchpad>/features.md; echo "exit $?"
OBJ_DIR=obj/agent scripts/build_all.sh > <scratchpad>/build.log 2>&1; rg 'LAB000|: error |=== Summary|^\d\.\d: ' <scratchpad>/build.log | sort -u
```

If the mod's `.claude/skills` doesn't have the script, call it in `../rimworld-utils/.claude/skills/laboratory-opportunities/`.

The script checks the def and the Laboratory classes and fields that the mod's XML uses. The build checks the C# code, and the XML more thoroughly, with nested fields and enum values.

**Stop here and report to the user**, without looking for features, if:

- the script exits with 1: there is no `VersionCheckDef` (`LAB0002`), or the XML uses something newer than the declared version;
- the build reports `LAB0001` or `LAB0004`: the C# code or the XML uses something newer;
- the script exits with 2: the mod doesn't use the library.

Say which version the def should ask for, and what needs it. It is the highest of the versions in the script's output and in the `LAB0001` and `LAB0004` errors; a build can stop before it reaches every project, so say that more may turn up. Without a def there are no `LAB0001` errors to go by. In that case, look up the `[SinceVersion]` of the Laboratory API that the code uses in `../ilyvion.Laboratory/Source/ilyvion.Laboratory`, and name the highest one.

If the build fails for another reason, tell the user in the report that the C# code's version couldn't be checked, and go on.

## 2. What is new

Read `<scratchpad>/features.md`, all of it. For each released version after the starting one, it has the changelog entries and the new public API, with file and line. The unreleased version is left out, since mods can't ask for it yet.

Sort the entries:

- **Something to use**: new API, new options on existing API, new XML (`PatchOperation…`, def fields). These are what the rest of this skill is about.
- **Something that changes by itself**: fixes and changed behavior. The mod gets these when the player updates the library. They matter only if the mod has a workaround that is no longer needed, or needs the new behavior and so has to ask for that version.
- **Irrelevant**: the library's own windows and settings, and debug tools.

## 3. Where the mod could use it

First list what the project's reports already have, so you don't propose it again: `~/.claude/scripts/report/report.py list --state all <MOD_ROOT>`, and `OUTPUT_FILE` too if it is elsewhere. That includes declined entries.

Then, for each usable feature, read its source and documentation comments, so you know what it does and what it doesn't. Search the mod for code that does the same job by hand, and for places where the feature would fix or prevent a problem. Don't stop at code that already uses the library: search for what the code looked like before the feature existed. For example:

| Feature | Look for |
| --- | --- |
| A cache | Static dictionaries keyed by a pawn, thing or map; `ConditionalWeakTable`; values recalculated every tick or frame; manual tick comparisons |
| A coroutine condition | Coroutines that poll in a loop for something to finish |
| Integration or patching helpers | `ModsConfig.IsActive` or `ModLister` checks around `PatchAll`; `try`/`catch` around patches |
| GUI helpers | Hand-calculated rects, saved and restored `Text`/`GUI` state |
| A new option | Existing uses of the class that work around its absence |

Read the code around each match, not just the matching line. Propose a feature only if the mod is better off with it: less code, a bug or an edge case fixed, better performance where it matters, or something useful for players or for finding problems. Leave out:

- what a build warning already asks for, such as the `RS0030` ones about `GUIScope`;
- a swap that is only a matter of taste, or that needs as much code as it removes;
- anything that would change behavior players rely on, unless the entry says so and why it is worth it;
- features that don't work in every RimWorld version the mod supports, unless the entry says how to handle the others. Check for `#if` around the API, and the mod's `<supportedVersions>`.

Finding nothing worth proposing is a valid result.

## 4. Report

Write one entry per change that can be made by itself. Use one entry for the same change in several places, with all of them listed. Order the entries by impact. Put them under `## Findings`, with these fields:

- **File**: every place in the mod to change, with line numbers.
- **Feature**: the class, method, field or XML operation, with its file and line in `../ilyvion.Laboratory`.
- **Since**: the version of the library that added it.
- **Impact**: high, medium or low, then who notices it: players, or only the code.
- **Effort**: S, M or L.
- **Description**: what the mod does now, and what it gains.
- **Evidence**: the code it does it with now, kept short.
- **Suggestion**: how to use the feature here, with the actual call. Name the behavior to keep, the tests to write or change, and anything that differs from the current code. If `Since` is newer than the declared version, include raising the `VersionCheckDef` to it and the `### Dependencies` entry in `CHANGELOG.md`, in the form of the mod's earlier ones.

Then add `## Not useful here`, a list with one line for each usable feature you looked at and left out, with the reason. Group the ones that share a reason. It keeps the next run from looking at them again without cause.

Start the `## Summary` with the declared version, the released version, and the version the mod would have to ask for to do everything in the report. Say which entries need no newer version.

Be complete enough that an agent with no context can implement any one entry from it alone.

If `OUTPUT_FILE` is not set, show the report to the user. Otherwise:

1. Run `~/.claude/scripts/report/report.py format laboratory`, which prints how to write a draft.
2. Write the draft to the session's scratchpad directory with the Write tool, with the entries numbered `NEW-1`, `NEW-2`, …
3. Run `~/.claude/scripts/report/report.py add OUTPUT_FILE <draft> --type laboratory --target 'Laboratory <first version looked at>–<released version>'`. It creates the report or adds to an existing one, and prints the final IDs. If it reports problems, it wrote nothing: fix the draft and run it again. Never write or edit `OUTPUT_FILE` yourself.
4. Tell the user that it was saved, with one line per entry, and that an entry can be implemented with `/address-task OUTPUT_FILE <ID>`.

If there is nothing to propose, say so, with the reasons from `## Not useful here`, and don't create or change `OUTPUT_FILE`.
