#!/usr/bin/env bash

# Runs scripts/check_refs.sh in every mod repo next to this one that has .deps/originals_config.sh
# and a scripts symlink, then prints which repos
# have stale reference assemblies and whether they still build against fresh ones.
#
# Usage: scripts/check_all_refs.sh [--list]
# - --list: only list the stale refs, without building.
# OBJ_DIR is passed on to check_refs.sh.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

UTILS_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." >/dev/null 2>&1 && pwd)"
projects_dir="$(dirname "$UTILS_DIR")"
# shellcheck source=scripts/lib.sh
source "$UTILS_DIR/scripts/lib.sh"
require_rg

args=()
case "${1:-}" in
    "") ;;
    --list) args=(--list) ;;
    *)
        echo "Usage: $0 [--list]" >&2
        exit 4
        ;;
esac

summary=()
failed=false
for config in "$projects_dir"/*/.deps/originals_config.sh; do
    repo_dir="$(dirname "$(dirname "$config")")"
    repo="$(basename "$repo_dir")"
    [[ "$repo" == "$(basename "$UTILS_DIR")" ]] && continue
    check="$repo_dir/scripts/check_refs.sh"
    [[ -x "$check" ]] || continue

    echo
    echo "##### $repo #####"
    output_file="$(mktemp)"
    status=0
    "$check" "${args[@]}" 2>&1 | tee "$output_file" || status=$?

    if [[ $status -ne 0 ]]; then
        failed=true
        if [[ ${#args[@]} -gt 0 ]]; then
            summary+=("$repo: stale refs")
        else
            summary+=("$repo: FAILS to build against fresh refs")
        fi
    elif rg -q '^(Stale|Original gone): ' "$output_file"; then
        summary+=("$repo: stale refs, builds against fresh ones")
    else
        summary+=("$repo: up to date")
    fi
    rm -f "$output_file"
done

echo
echo "=== Summary ==="
printf '%s\n' "${summary[@]}"

[[ "$failed" == false ]]
exit
}
