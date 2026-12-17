#!/usr/bin/env bash

# Builds the mod for every RimWorld version in About/About.xml's <supportedVersions> by calling
# build.sh for each, emptying the target mod folder only before the first build so the result
# contains every version's output, except that only the last version built keeps its test assemblies
# and DevTools.dll (see build.sh).
# Add it to your .vscode/ directory next to build.sh (as a symlink to this file).
#
# Usage: build_all.sh [--rebuild] [version...]
# - version...: Build only these versions.
# - --rebuild: Recompile every project (REBUILD=true for build.sh), so warnings in unchanged code
#   are reported again.
# OBJ_DIR is passed on to build.sh.
#
# Each version's build output goes to a log file. The script prints every distinct warning and error
# per version, then a summary, and exits non-zero if any version failed to build.
# Versions build one at a time: each dotnet build already uses every core.
# Unless REFS_DIR is set, a repo with .deps/check_refs.sh also gets its tracked reference assemblies
# checked while it builds; stale ones are listed after the summary, without failing the script.

set -euo pipefail

SCRIPT_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$SCRIPT_DIR/.."

rebuild=false
versions=()
for arg in "$@"; do
    case "$arg" in
        --rebuild) rebuild=true ;;
        *) versions+=("$arg") ;;
    esac
done

if [[ ${#versions[@]} -eq 0 ]]; then
    mapfile -t versions < <(
        sed -n '/<supportedVersions>/,/<\/supportedVersions>/s:.*<li>\s*\([0-9.]*\)\s*</li>.*:\1:p' About/About.xml |
            sort -V
    )
fi

if [[ ${#versions[@]} -eq 0 ]]; then
    echo "No versions found in About/About.xml <supportedVersions>." >&2
    exit 1
fi

log_dir="$(mktemp -d "${TMPDIR:-/tmp}/build_all.XXXXXX")"
echo "Build logs: $log_dir"

refs_log=""
if [[ -z "${REFS_DIR:-}" && -x .deps/check_refs.sh ]]; then
    refs_log="$log_dir/refs.log"
    .deps/check_refs.sh --list >"$refs_log" 2>&1 &
    refs_pid=$!
fi

failed=()
summary=()
keep_mod_folder=false
for version in "${versions[@]}"; do
    log="$log_dir/$version.log"
    status=0
    REBUILD="$rebuild" SKIP_MOD_FOLDER_REMOVAL="$keep_mod_folder" ./.vscode/build.sh "$version" \
        >"$log" 2>&1 || status=$?
    keep_mod_folder=true

    # dotnet build prints each diagnostic twice (as it happens and in the closing summary).
    mapfile -t diagnostics < <(grep -E ': (warning|error) [A-Za-z]+[0-9]+' "$log" | sed 's/^ *//' | sort -u)
    warnings=$(printf '%s\n' "${diagnostics[@]}" | grep -c ': warning ' || true)
    errors=$(printf '%s\n' "${diagnostics[@]}" | grep -c ': error ' || true)

    echo
    echo "=== RimWorld $version: exit $status, $warnings warning(s), $errors error(s) ==="
    if [[ ${#diagnostics[@]} -gt 0 ]]; then
        printf '%s\n' "${diagnostics[@]}"
    fi
    line="$version: $warnings warning(s), $errors error(s)"
    if [[ $status != 0 ]]; then
        failed+=("$version")
        line+=", FAILED"
        if [[ $errors == 0 ]]; then
            echo "--- last 30 lines of $log ---"
            tail -n 30 "$log"
        fi
    fi
    summary+=("$line")
done

echo
echo "=== Summary ==="
printf '%s\n' "${summary[@]}"

if [[ -n "$refs_log" ]] && ! wait "$refs_pid"; then
    echo
    echo "=== Reference assemblies (.deps/refs) ==="
    cat "$refs_log"
    echo "Run .deps/check_refs.sh to build against fresh refs."
fi

[[ ${#failed[@]} -eq 0 ]]
