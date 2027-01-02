#!/usr/bin/env bash
# Tests how the in-game release check's rimbridge.sh records finished and unfinished checks, and what
# it says to check after each.
#
# Usage: scripts/bump-version-tests/rimbridge.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

rimbridge=.claude/skills/bump-check-rimbridge/rimbridge.sh

context() { run "$rimbridge" context "$@"; }
record() {
    "$rimbridge" "$1" >"$log" 2>&1 <<<"$2"
    code=$?
}
fingerprint() { (source scripts/bump_check_lib.sh && bump_check_fingerprint); }

setup full
echo 'Widgets.Label(rect);' >Source/New.cs
context
exited 0 && logged "Mode: full" && logged "Last release: v1.0.0" && logged "Source/New.cs"
check "without a record, everything since the release is listed"
mkdir -p Source/Mod.{Tests,UnitTests,BridgeTools,BridgeTools.Tests,BridgeTools.UnitTests}
echo 'Widgets.Label(rect);' | tee Source/Mod.{Tests,UnitTests,BridgeTools,BridgeTools.Tests,BridgeTools.UnitTests}/A.cs >/dev/null
context
logged "check in game) (1)" && logged "Tests and companion tools (5)"
check "tests and companion tools aren't listed as needing an in-game check"

setup recheck
echo 'Widgets.Label(rect);' >Source/Checked.cs
before=$(fingerprint)
record partial "- Problem: RR-001: wrong label"
exited 0 && [ -e .rimbridge_run_partial ] && [ ! -e .rimbridge_run ] && [ "$(fingerprint)" = "$before" ]
check "an unfinished check is recorded, without changing the fingerprint"
context
exited 0 && logged "Mode: recheck" && logged "RR-001: wrong label" && ! logged "Source/Checked.cs"
check "files that were there during the recorded check, even uncommitted, aren't listed"
git add Source && git commit -qm "test: commit what was checked"
echo 'Widgets.Label(other);' >Source/Fixed.cs
context
logged "Source/Fixed.cs" && ! logged "Source/Checked.cs" && logged "test: commit what was checked"
check "only files changed since the recorded check are listed"
context --full
logged "Mode: full" && logged "Source/Checked.cs" && logged "Source/Fixed.cs"
check "--full lists everything since the release"
record finish "- OK: everything"
exited 0 && [ -e .rimbridge_run ] && [ ! -e .rimbridge_run_partial ]
check "a finished check replaces the record of the unfinished one"
context
exited 0 && logged "Mode: recheck" && logged "- OK: everything" && ! logged "Source/Fixed.cs"
check "after a finished check, nothing that it covered is listed"
echo 'Widgets.Label(third);' >Source/Later.cs
context
logged "Mode: recheck" && logged "Source/Later.cs" && ! logged "Source/Fixed.cs"
check "after a finished check, only files changed since are listed"
record partial "- Problem: RR-002: new"
[ ! -e .rimbridge_run ] && [ -e .rimbridge_run_partial ]
check "an unfinished check replaces the marker of an earlier finished one"

setup empty
record partial "  "
exited 4 && [ ! -e .rimbridge_run_partial ]
check "an empty report is rejected"
touch .rimbridge_run_partial
context
exited 0 && logged "Ignoring .rimbridge_run_partial" && logged "Mode: full"
check "a partial file without a record leads to a full check"
rm .rimbridge_run_partial
touch .rimbridge_run
context
exited 0 && logged "Mode: full"
check "a marker made by hand leads to a full check"

setup released
record partial "- Problem: RR-001: wrong label"
git tag v1.0.1
context
exited 0 && logged "Ignoring .rimbridge_run_partial" && logged "Mode: full"
check "a record from before the last release is ignored"

setup collected
record partial "- Problem: RR-001: wrong label"
sed -i 's/^tree: .*/tree: 0123456789012345678901234567890123456789/' .rimbridge_run_partial
echo 'Widgets.Label(rect);' >Source/New.cs
context
exited 0 && logged "Mode: recheck" && logged "gone from git" && logged "Source/New.cs"
check "without the recorded files, the changes since the recorded commit are listed"

setup saves
old=.savedatafolder/1.6/Saves
new=.savedatafolder/1.7/Saves
mkdir -p "$old" "$new"
make_saves() {
    touch "$old"/{BumpCheck-perma.rws,BumpCheck-perma.rws.old,Colony.rws} \
        "$new"/{"BumpCheck-two words.rws",BumpCheck-open.rws,BumpCheck-open.rws.old} \
        "$new"/{BumpCheck-fixed.rws,BumpCheck-declined.rws,BumpCheck-blocked.rws,BumpCheck-ok.rws} \
        "$new"/{"New Arrivals1.rws",MyBumpCheck-1.rws,Colony.rws.old,BumpCheck-notes.txt}
}
saves() { (cd .savedatafolder && printf '%s\n' */Saves/* | sort | tr '\n' ' '); }
users="1.6/Saves/Colony.rws 1.7/Saves/BumpCheck-notes.txt 1.7/Saves/Colony.rws.old"
users+=" 1.7/Saves/MyBumpCheck-1.rws 1.7/Saves/New Arrivals1.rws "
make_saves
before=$(saves)
record finish "  "
exited 4 && [ "$(saves)" = "$before" ]
check "a rejected report deletes no saves"
record finish "Checked on 1.7, save BumpCheck-ok."
exited 0 && [ "$(LC_ALL=C saves)" = "$users" ] && logged "$old/BumpCheck-perma.rws.old"
check "a finished check deletes its own saves on every version, and no others"
make_saves
cat >RR.md <<'EOF'
## Findings

### RR-001 [ui] Open

- **Description:** Load `BumpCheck-open`.

### ✅ RR-002 [ui] Fixed

- **Description:** Load `BumpCheck-fixed`.

### ❌ RR-003 [ui] Declined

- **Description:** Load `BumpCheck-declined`.
EOF
record partial "Checked on 1.7, save BumpCheck-ok.
- Problem: RR-001: wrong label
- Blocked: a button: needs a mod;
  load BumpCheck-blocked
- OK: a tab: seen in BumpCheck-ok"
exited 0 && [ -e "$new/BumpCheck-open.rws" ] && [ -e "$new/BumpCheck-open.rws.old" ] \
    && [ -e "$new/BumpCheck-blocked.rws" ] && logged "Kept $new/BumpCheck-open.rws"
check "saves that an open problem or a blocked item names are kept"
[ ! -e "$new/BumpCheck-fixed.rws" ] && [ ! -e "$new/BumpCheck-declined.rws" ] \
    && [ ! -e "$new/BumpCheck-ok.rws" ] && [ ! -e "$old/BumpCheck-perma.rws" ]
check "an unfinished check deletes its other saves"

setup costly
export CLAUDE_CONFIG_DIR=$base/claude CLAUDE_CODE_SESSION_ID=session-1
mkdir -p "$CLAUDE_CONFIG_DIR/projects/mod"
{
    echo '{"type": "assistant", "timestamp": "1", "message": {"content": [{"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "rimbridge.sh context"}}]}}'
    for i in {1..20}; do
        echo '{"type": "assistant", "timestamp": "2", "message": {"content": [{"type": "tool_use", "id": "'"$i"'", "name": "mcp__gabs__games_call_tool", "input": {"tool": "rimworld/often"}}]}}'
    done
} >"$CLAUDE_CONFIG_DIR/projects/mod/session-1.jsonl"
run "$rimbridge" usage
exited 0 && logged "rimworld/often: 20 calls"
check "usage shows what the check's calls cost"
for command in finish partial; do
    record "$command" "- OK: everything"
    exited 1 && logged "rimworld/often: 20 calls" && [ ! -e .rimbridge_run ] && [ ! -e .rimbridge_run_partial ]
    check "$command rejects a report that leaves out its costly steps"
done
record finish "- OK: everything
- Costly: rimworld/often: a tool that does it once"
exited 0 && [ -e .rimbridge_run ]
check "a report that names its costly steps is recorded"
unset CLAUDE_CONFIG_DIR CLAUDE_CODE_SESSION_ID

setup gate
record partial "- Problem: RR-001: wrong label"
run scripts/bump_version.sh 1.1.0
exited 1 && logged "/bump-check-rimbridge" && ! logged "untracked files" && ! tagged 1.1.0
check "an unfinished check doesn't satisfy the release, nor count as an untracked file"
bump_to 1.1.0
exited 0 && tagged 1.1.0 && [ ! -e .rimbridge_run_partial ]
check "a release removes the record"

finish
