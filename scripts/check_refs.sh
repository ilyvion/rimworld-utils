#!/usr/bin/env bash

# Checks a mod repo's tracked reference assemblies (.deps/refs) against the installed mods they are
# made from (.deps/originals). Run it as scripts/check_refs.sh, through the project's scripts
# symlink to rimworld-utils/scripts, from any directory.
#
# Usage: check_refs.sh [--list | --update]
# - no option: list the stale refs; if there are any, build every supported version against fresh
#   ones (build_all.sh with REFS_DIR set) to show whether the mods' updates break this mod. OBJ_DIR
#   is passed on to build_all.sh and defaults to obj/refcheck.
# - --list: only list the stale refs.
# - --update: replace the stale tracked refs with fresh ones.
#
# Only refs tracked in git are checked, since CI builds against those alone. refasmer's output is
# deterministic, so a ref is stale when its original no longer produces the same bytes, or when its
# original is gone.
#
# Exit status: 1 when the build against fresh refs fails (no option), when any ref is stale
# (--list), or when a stale ref's original is gone (--update); 4 on a usage error or without ripgrep;
# otherwise 0.
#
# Tests: scripts/refs-tests/check_refs.sh

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

mode=check
case "${1:-}" in
    "") ;;
    --list) mode=list ;;
    --update) mode=update ;;
    *)
        echo "Usage: $0 [--list | --update]" >&2
        exit 4
        ;;
esac

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib.sh
source "$repo_root/scripts/lib.sh"
require_rg
deps_dir="$repo_root/.deps"
if [[ ! -d "$deps_dir" ]]; then
    echo "No tracked refs in $deps_dir/refs."
    exit 0
fi
cd "$deps_dir"

work_dir="$(mktemp -d "${TMPDIR:-/tmp}/check_refs.XXXXXX")"
trap 'rm -rf "$work_dir"' EXIT

mapfile -t tracked < <(git ls-files -- refs | rg -i '\.dll$' | sed 's:^refs/::')
if [[ ${#tracked[@]} -eq 0 ]]; then
    echo "No tracked refs in $deps_dir/refs."
    exit 0
fi

stale=()
gone=()
for rel in "${tracked[@]}"; do
    original="originals/$rel"
    if [[ ! -f "$original" ]]; then
        gone+=("$rel")
        continue
    fi
    fresh="$work_dir/fresh/$rel"
    mkdir -p "$(dirname "$fresh")"
    refasmer --all -q -o "$fresh" "$original" >/dev/null
    if ! cmp -s "$fresh" "refs/$rel"; then
        stale+=("$rel")
    fi
done

if [[ ${#stale[@]} -eq 0 && ${#gone[@]} -eq 0 ]]; then
    echo "All ${#tracked[@]} tracked refs are up to date."
    exit 0
fi

for rel in "${stale[@]}"; do
    echo "Stale: refs/$rel"
done
for rel in "${gone[@]}"; do
    echo "Original gone: refs/$rel (no originals/$rel; is the mod linked and still shipping it?)"
done

case "$mode" in
    list)
        exit 1
        ;;
    update)
        for rel in "${stale[@]}"; do
            cp "$work_dir/fresh/$rel" "refs/$rel"
            echo "Updated refs/$rel"
        done
        if [[ ${#gone[@]} -gt 0 ]]; then
            echo "Refs whose original is gone were left alone; point the project at the mod's current DLL instead." >&2
            exit 1
        fi
        exit 0
        ;;
esac

# The fresh refs are every tracked ref whose original still exists.
echo
echo "Building every supported version against fresh refs..."
cd "$repo_root"
status=0
REFS_DIR="$work_dir/fresh" OBJ_DIR="${OBJ_DIR:-obj/refcheck}" scripts/build_all.sh || status=$?

echo
if [[ $status -ne 0 ]]; then
    echo "The build against fresh refs FAILED: an update of a referenced mod breaks this mod."
    echo "Fix the code, then run scripts/check_refs.sh --update and commit the refs with the fix."
    exit 1
fi
echo "The build against fresh refs succeeds. To refresh the refs: scripts/check_refs.sh --update"
exit
}
