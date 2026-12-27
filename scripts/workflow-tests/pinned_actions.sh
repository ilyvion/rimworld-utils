#!/usr/bin/env bash
# Checks that the workflows run third-party actions by full commit SHA, with the version in a
# comment: `uses: owner/action@<sha> # v1.2.3`. Local actions and ilyvion's own are exempt.
set -uo pipefail

cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../.." || exit 2

uses=$(rg --line-number --with-filename '^\s*(-\s+)?uses:' .github/workflows)
if [ -z "$uses" ]; then
    echo "FAIL  no uses: lines found in .github/workflows"
    exit 1
fi

unpinned=$(printf '%s\n' "$uses" \
    | rg --invert-match "uses:\s*[\"']?(\./|ilyvion/)" \
    | rg --invert-match 'uses:\s*[^@\s]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$')
if [ -n "$unpinned" ]; then
    echo "FAIL  third-party actions not pinned as <sha> # vX.Y.Z:"
    printf '%s\n' "$unpinned"
    exit 1
fi
echo "ok    third-party actions are pinned by commit SHA"
