#!/usr/bin/env bash
# Rebuilds the project's .deps/refs from every DLL in .deps/originals. Run it as
# scripts/generate_refs.sh, through the project's scripts symlink to rimworld-utils/scripts.
#
# The existing refs are replaced only once the new ones are complete. Exit status: 1 when a link in
# .deps/originals is broken or no refs were made, refasmer's own when it fails; otherwise 0.
{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.deps"

broken="$(find originals/ -xtype l)"
if [[ -n "$broken" ]]; then
    echo "Broken links; .deps/refs is unchanged:" >&2
    echo "$broken" >&2
    exit 1
fi

# In .deps, so that moving the new refs into place is a rename.
work_dir="$(mktemp -d refs.new.XXXXXX)"
trap 'rm -rf "$work_dir"' EXIT

refasmer -v --all -O "$work_dir/refs" -g "originals/**/*.dll"
if [[ -z "$(find "$work_dir" -name '*.dll' -print -quit)" ]]; then
    echo "refasmer made no refs; .deps/refs is unchanged." >&2
    exit 1
fi

rm -rf refs
mv "$work_dir/refs" refs
exit
}
