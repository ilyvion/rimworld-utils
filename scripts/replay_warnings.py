#!/usr/bin/env python3
"""Prints the warnings in a compiler error log as the compiler printed them, leaving out suppressed ones.

Usage: replay_warnings.py <file.sarif>

Common.targets runs it for each project that a build doesn't recompile, and MSBuild turns the lines
into warnings of that build. The log is the SARIF 2.1 file that the compiler's ErrorLog option writes.
If it isn't valid JSON, the script deletes it, prints an error that says to build again, and exits with 1.
"""

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit


def file_path(uri):
    """The path in a file URI, with backslashes if it is a Windows path."""
    parts = urlsplit(uri)
    path = unquote(parts.path)
    if parts.netloc:
        return f"//{parts.netloc}{path}".replace("/", "\\")
    if re.match("/[A-Za-z]:/", path):
        return path[1:].replace("/", "\\")
    return path


def origin(result):
    """Where a warning is, as "file(line,column)", or "CSC" for one without a location."""
    if not result.get("locations"):
        return "CSC "
    location = result["locations"][0]["physicalLocation"]
    path = file_path(location["artifactLocation"]["uri"])
    region = location["region"]
    return f"{path}({region['startLine']},{region['startColumn']})"


def message(result, rules):
    """A warning's first line, which is all that MSBuild counts as part of it, with the rule's link."""
    text = result["message"]["text"]
    lines = text.splitlines() or [""]
    rule = rules[result["ruleIndex"]]
    # The compiler prints no links for its own warnings.
    own = "Compiler" in rule.get("properties", {}).get("tags", [])
    if len(lines) == 1 and "helpUri" in rule and not own:
        return f"{text} ({rule['helpUri']})"
    return lines[0]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    path = Path(sys.argv[1]).resolve()
    try:
        runs = json.loads(path.read_text(encoding="utf-8-sig"))["runs"]
    except ValueError:
        # Common.targets recompiles a project that has no log.
        path.unlink(missing_ok=True)
        sys.exit(
            f"{path}: error LOG0001: This project's saved warnings were damaged, probably by two builds at once, "
            "and have been deleted. Build again, which recompiles the project."
        )
    for run in runs:
        rules = run["tool"]["driver"].get("rules", [])
        for result in run["results"]:
            if result.get("level", "warning") == "warning" and not result.get("suppressions"):
                print(f"{origin(result)}: warning {result['ruleId']}: {message(result, rules)}")


if __name__ == "__main__":
    main()
