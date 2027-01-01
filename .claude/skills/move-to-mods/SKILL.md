---
name: move-to-mods
disable-model-invocation: true
description: "Move the open entries of a report (e.g. OPPORTUNITIES.md) that are about other mods into those mods' own reports, and mark them done where they were, with the new IDs. Changes only report files. Use when invoked as /move-to-mods [REPORT] [--to NAME] [IDs or additional instructions]."
argument-hint: "[REPORT] [--to NAME] [ID...] [ADDITIONAL-INSTRUCTIONS...]"
---

# Move entries to the mods they are about

The raw arguments are: $ARGUMENTS

- `REPORT`: the report to move entries from. Default: `OPPORTUNITIES.md` in the project root.
- `--to NAME`: the file name of the mods' reports that the entries go to, `TARGET` below. Default: the name of `REPORT`, or `OPPORTUNITIES.md` if `SCRIPT mods` shows no other mod with a report of that name.
- IDs: move only these entries. Without any, find the ones to move.
- Anything else is additional instructions.

**Change only reports.** Don't do the work that the entries describe, and don't edit, build or launch a mod.

Two scripts read and write the reports. Never read a whole report, and never write one by hand:

- `${CLAUDE_SKILL_DIR}/move_entries.py`, for everything that involves several reports. `SCRIPT` below. `--help` lists its commands.
- `~/.claude/scripts/report/report.py`, for a single report. `REPORT_PY` below.

## 1. Find the entries

1. Run `SCRIPT candidates REPORT`. It lists the open entries whose title or File field names a mod, and separately those that only name one in their text. Deferred entries (`⌚`) stay where they are, unless the user names them: then make them open with `REPORT_PY mark REPORT <ID> --open`, which removes the `Deferred` field and prints its text, and after applying, defer the new entries with `REPORT_PY mark <mod's report> <ID> --deferred --until '<that text>'`.
2. Read the first group, and those of the second whose title could be about a mod, with `REPORT_PY show REPORT <ID>... --no-intro`.
3. Sort them by **where the work is done**, not by which mods they mention:
    - **Move:** what has to change is in a mod's repository, or on its Workshop page.
    - **Keep:** what has to change is in this project, such as a shared script or analyzer, even if mods show the problem or have to follow later.
    - **Split:** both. The mods get their parts, and what is left here becomes a new, narrower entry in this report. An entry marked done isn't read again to look for work, so a part that is only mentioned in it is lost.

`../Third-Party/DevTools` takes entries too. `SCRIPT` doesn't cover it, so use `REPORT_PY` with its report, `../Third-Party/DevTools/ISSUES.md`:

1. Find the entries with `REPORT_PY search REPORT DevTools --state open`, sort them as above, and check them as in step 2, with `REPORT_PY search <its report> <regex>... --state all` for what is covered already.
2. Write the new entries as a draft in the form that `REPORT_PY format generic` shows, under the `##` sections that its report has, by the rules in step 3. Files of this project are `../../rimworld-utils/…` from there.
3. Copy both reports to the scratchpad directory. Run `REPORT_PY add <its report> <draft> --dry-run`, and then without `--dry-run`, which prints the new IDs.
4. Name the new ID in each moved entry with `REPORT_PY edit REPORT <ID> --field Left`, and mark it with `REPORT_PY mark REPORT <ID> --done`. For a split entry, edit it down to the part that stays instead, and leave it open.
5. Correct what still mentions the moved entries, and check both reports, as at the end of step 4.

Any other project that isn't among the mods that `SCRIPT mods` lists gets nothing: keep the entry, and say so at the end.

## 2. Find out what each mod needs

An entry that lists several mods is a summary, often from some time ago. For each mod:

- **Is it covered already?** Run `SCRIPT search <regex>...` with words for the problem, such as a file, option or diagnostic that every entry about it would name. It searches the open and deferred entries of all mods' reports. Read the ones that could match with `REPORT_PY show`. An entry that covers it gets no second one. If it lacks a detail, add that with `REPORT_PY edit <mod's report> <ID> --field Description --append`, which adds a paragraph of its own.
- **Is it still true there?** Check the claim in the mod, with reads only: the file or line it names, `SCRIPT mods` for supported versions, a script that only reports, such as `scripts/doc_check.sh`. A mod without the problem gets no entry. If only a build or the game could tell, say in the entry that it wasn't checked.
- **What applies only to this mod?** Counts, versions, obstacles, and other entries in its report that have to be done first.

## 3. Write the plan

Run `SCRIPT format`, which shows the plan's form, and `REPORT_PY format <type>` for the fields an entry needs, with the type of the mods' reports. Write the plan to the session's scratchpad directory with the Write tool. One `[[entry]]` can go to several mods, with the texts that differ in its `vars`.

Someone will read the entry in the mod's repository, without this report:

- Write it from the mod's point of view, and leave out the other mods.
- Paths are relative to the mod's root. Write files of this project as `../rimworld-utils/…`.
- IDs belong to one report. Name another entry of the same mod by its ID there, `{{id:…}}` for one in this plan, and an entry that stays here as "OPP-012 in rimworld-utils' `OPPORTUNITIES.md`".
- Keep dates, evidence, what wasn't verified, decisions of the user, holds and prerequisites. Leave out what only concerned the shared part.
- If only the user can do it, start the description with "Only the user can do this."

List the mods that are covered already under `[[covered]]`, and say in `[left]` why a mod that the entry names got nothing.

## 4. Apply it

1. Run `SCRIPT apply REPORT <plan>`, with `--to TARGET` if that isn't the name of `REPORT`. It checks the plan, writes the finished entries to `<plan>-drafts/`, and prints their final IDs, the `Left` text of each moved entry, and what to check. It changes no report. If it prints errors, fix the plan and run it again.
2. Read one draft for each `[[entry]]`, and every one with a text of its own. Look at each line under "Check in the new entries": an ID there may still be one of this report.
3. If a mod has no `TARGET` yet, ask the user before using `--create`.
4. Run it again with `--write` added. It replaces all reports or none, and keeps the old ones in `<plan>-backup/`, since the reports usually aren't in Git.
5. Reword what it lists under "Still open in this file" where it now misleads: entries with `REPORT_PY edit REPORT <ID> --field <NAME>`, and the 'Where to Start' section with `REPORT_PY edit REPORT --section 'Where to Start' --from <file>`. Drop the moved picks there, and keep any hold or order that the remaining ones depend on. Don't choose new picks.
6. Run `REPORT_PY check REPORT`. Problems in entries that this didn't touch aren't part of the task.

## 5. Report

Give the user a table with each moved entry, its subject and the mods it went to. Then say which mods got nothing and why, which entries were split and the ID of the part that stays, which entries mention mods but stay here and why, and anything wrong that you noticed in a mod and that no entry covers. Say that nothing was committed.
