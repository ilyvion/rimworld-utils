# shellcheck shell=bash
# The temporary folder of a test script that keeps it after a failure. Sourced by test_tools.sh and the test
# scripts that do so.
# Tests: scripts/test-folder-tests/test_new_test_folder.py

# Makes a temporary folder and prints its path: base=$(new_test_folder <name>). The name has to be the
# script's own, since this first deletes the folders that earlier runs with the same name left. It keeps those
# of runs that are still going, by the process ID in the folder's name.
new_test_folder() {
    local folder pid temp=${TMPDIR:-/tmp}
    for folder in "$temp/$1".*.??????; do
        pid=${folder#"$temp/$1."}
        pid=${pid%.*}
        [[ "$pid" =~ ^[0-9]+$ && -d "$folder" && ! -L "$folder" && -O "$folder" ]] || continue
        kill -0 "$pid" 2>/dev/null || rm -rf -- "$folder"
    done
    mktemp -d "$temp/$1.$$.XXXXXX"
}
