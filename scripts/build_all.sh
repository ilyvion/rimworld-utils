#!/usr/bin/env bash

# Builds the mod for every RimWorld version in About/About.xml's <supportedVersions> by calling
# build.sh for each, deleting outdated files from the target mod folder only before the first build so
# the result contains every version's output, except that only the last version built keeps its test assemblies
# and DevTools.dll (see build.sh).
# Run it as scripts/build_all.sh, through the project's scripts symlink to rimworld-utils/scripts.
#
# Usage: build_all.sh [--format] [--rebuild] [version...]
# - version...: Build only these versions.
# - --format: Correct and add the source files' filename and copyright headers, if the mod uses them
#   (update_headers.py), run `csharpier format .` before building, and print `git status -s` before the
#   summary. It uses the csharpier version below: the installed one if it has that version, or else one that
#   dotnet downloads, which needs a network connection. If csharpier changes a tracked .cs file, the headers
#   are corrected again after it, for the current year.
#   A failure of either is printed and makes the script exit non-zero after the builds.
# - --rebuild: Recompile every project (REBUILD=true for build.sh), for output that looks stale. Warnings
#   don't need it: a project that isn't recompiled repeats its warnings (Common.targets).
# OBJ_DIR is passed on to build.sh. The user's own mods that this one depends on are installed too, but
# not those that are only in a ModsConfig.xml.
#
# Each version's build output goes to a log file, in a folder that is deleted at the end if every version
# built. The script prints every distinct warning and error per version, then a summary, and exits
# non-zero if any version failed to build.
# Versions build one at a time: each dotnet build already uses every core.
# Unless REFS_DIR is set, a repo with .deps/originals_config.sh also gets its tracked reference
# assemblies checked while it builds; stale ones are listed after the summary, without failing the
# script.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

# The version that build_mod.yml and test_tools.sh check the formatting with. doctor.sh reads it from here.
CSHARPIER=csharpier@1.3.0

# Logical, not physical (cd -P), so the project is the folder holding the scripts symlink.
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck source=lib.sh
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/lib.sh"
require_rg 2

format=false
rebuild=false
versions=()
for arg in "$@"; do
    case "$arg" in
        --format) format=true ;;
        --rebuild) rebuild=true ;;
        -*)
            echo "Unknown option: $arg" >&2
            exit 2
            ;;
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

headers_failed=false
format_failed=false
if $format; then
    # Before the formatter, so that it formats what this adds.
    echo "=== update_headers.py ==="
    scripts/update_headers.py --apply --update-missing --if-used 2>&1 || headers_failed=true
    echo
    echo "=== csharpier format . ==="
    csharpier=(dotnet tool exec --yes "$CSHARPIER" --)
    if [[ "csharpier@$(csharpier --version 2>/dev/null)" == "$CSHARPIER" ]]; then
        csharpier=(csharpier)
    fi
    # Fails in a repository without commits, where every file counts as changed this year anyway.
    uncommitted_code() { git diff --no-ext-diff HEAD -- '*.cs' 2>/dev/null || true; }
    before="$(uncommitted_code)"
    "${csharpier[@]}" format . 2>&1 || format_failed=true
    echo
    if [[ "$(uncommitted_code)" != "$before" ]]; then
        # A committed file that the formatter changed needs the current year.
        echo "=== update_headers.py, after formatting ==="
        scripts/update_headers.py --apply --update-missing --if-used 2>&1 || headers_failed=true
        echo
    fi
fi

log_dir="$(mktemp -d "${TMPDIR:-/tmp}/build_all.XXXXXX")"
echo "Build logs, deleted if every version builds: $log_dir"

refs_log=""
if [[ -z "${REFS_DIR:-}" && -f .deps/originals_config.sh ]]; then
    refs_log="$log_dir/refs.log"
    scripts/check_refs.sh --list >"$refs_log" 2>&1 &
    refs_pid=$!
fi

failed=()
summary=()
keep_mod_folder=false
for version in "${versions[@]}"; do
    log="$log_dir/$version.log"
    status=0
    REBUILD="$rebuild" SKIP_MOD_FOLDER_REMOVAL="$keep_mod_folder" \
        SKIP_LISTED_MODS=true scripts/build.sh "$version" \
        >"$log" 2>&1 || status=$?
    keep_mod_folder=true

    # dotnet build prints each diagnostic twice (as it happens and in the closing summary).
    mapfile -t diagnostics < <(rg ': (warning|error) [A-Za-z]+[0-9]+' "$log" | sed 's/^ *//' | sort -u)
    warnings=$(printf '%s\n' "${diagnostics[@]}" | rg -c --include-zero ': warning ' || true)
    errors=$(printf '%s\n' "${diagnostics[@]}" | rg -c --include-zero ': error ' || true)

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

if $format; then
    echo
    echo "=== git status -s ==="
    git status -s
fi

echo
echo "=== Summary ==="
if $headers_failed; then
    echo "update_headers.py: FAILED"
fi
if $format_failed; then
    echo "csharpier format: FAILED"
fi
printf '%s\n' "${summary[@]}"
if [[ ${#failed[@]} -gt 0 ]]; then
    echo "Build logs: $log_dir"
fi

if [[ -n "$refs_log" ]] && ! wait "$refs_pid"; then
    echo
    echo "=== Reference assemblies (.deps/refs) ==="
    cat "$refs_log"
    echo "Run scripts/check_refs.sh to build against fresh refs."
fi

# Not before the wait above: the reference check writes its log there.
if [[ ${#failed[@]} -eq 0 ]]; then
    rm -rf "$log_dir"
fi

[[ ${#failed[@]} -eq 0 ]] && ! $headers_failed && ! $format_failed
exit
}
