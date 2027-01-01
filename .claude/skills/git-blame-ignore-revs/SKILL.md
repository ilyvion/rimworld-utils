---
name: git-blame-ignore-revs
disable-model-invocation: true
description: |
    Use when the user asks to update, refresh, or regenerate this repo's `.git-blame-ignore-revs` file, or asks to find commits that should be ignored by `git blame`.
    - Scans git history for purely mechanical commits (formatting, lint fixes, whitespace-only changes) and writes their hashes to `.git-blame-ignore-revs`, each with a brief comment explaining why it's ignored.
    - Conservative: excludes commits that mix mechanical and substantive changes unless the substantive part is absent or clearly separable.
---

# Update .git-blame-ignore-revs

Update the `.git-blame-ignore-revs` file, which lists the commits that are safe to ignore when using `git blame`. `scripts/blame_ignore.py` finds the candidates and writes the file; deciding about each one is your part. Run it from the mod's root.

1. Run `scripts/blame_ignore.py check`. It lists the commits that look mechanical and aren't in the file yet, and hashes in the file that git can't use. If it lists nothing and the file exists, still do step 2.
2. Read the subjects of the commits (`git log --no-merges --format='%h %s'`) for mechanical ones that the script can't recognize, such as a rename in a few files. If the file exists, only read those after its last entry.
3. Decide about each candidate, as described below.
4. Add each ignorable one with `scripts/blame_ignore.py add <commit> "<reason>"`, and each other one that step 1 listed with `scripts/blame_ignore.py reject <commit> "<reason>"`, so that it isn't suggested again. The reason says what the commit changes, or why it isn't to be ignored. The script puts the entry in its place.
5. For a hash that isn't in the current branch, look for the commit that replaced it, by its subject if `git show` still knows the old one. Delete the old entry by hand, and add the replacement with the script. Without one, only delete the entry.
6. Run `scripts/update_headers.py --check --if-used`. If it finds years that no longer count, tell the user that `scripts/update_headers.py --apply --update-missing` corrects them.

## What counts as ignorable

Include commits whose changes are purely mechanical and do not meaningfully alter application behavior or source-level intent, such as:

- Running formatters or reformatting code
- Fixing lint/clippy warnings without changing behavior
- Automated style or whitespace changes
- Other large-scale mechanical transformations that would make `git blame` noisy

Do **not** include commits that contain meaningful functional, architectural, or behavioral changes, even if they also contain formatting or lint fixes.

## How to evaluate candidates

For each candidate commit, inspect the actual diff rather than relying solely on its commit message. Be conservative when a commit mixes mechanical changes with substantive changes: only include it if the substantive changes are absent or clearly separable.

Do not modify any other files.
