#!/bin/bash
# Rebuilds the project's .deps/refs from every DLL in .deps/originals. Run it as
# scripts/generate_refs.sh, through the project's scripts symlink to rimworld-utils/scripts.
set -e

cd "$(dirname "${BASH_SOURCE[0]}")/../.deps"

rm -rf refs
refasmer -v --all -O refs -g "originals/**/*.dll"
