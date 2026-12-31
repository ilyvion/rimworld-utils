#!/usr/bin/env python3
"""Prints how many seconds the longest job of a DevTools test plan may take before DevTools ends it.

Usage: plan_time_limit.py <mod> [<plan>]

wait_for_test_runner.sh uses it to tell a hung game from one that waits for a plan's job. Without a plan,
or if <mod> has none with that name, it takes the longest job of all of the mod's plans.

Exit codes: 0 done, 2 usage error.
"""

import argparse
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from own_mods import plan_file

# DevTools' limit for a job without a positive timeOut (TestProcess.DefaultTimeOut).
DEFAULT = 600


def job_limits(file):
    """The time limits of the jobs in a test plan's file, in seconds."""
    try:
        jobs = ET.parse(file).findall(".//jobs/li")
    except (OSError, ET.ParseError):
        return []
    limits = []
    for job in jobs:
        try:
            limit = float(job.findtext("timeOut", ""))
        except ValueError:
            limit = 0
        limits.append(math.ceil(limit) if 0 < limit < math.inf else DEFAULT)
    return limits


def main():
    parser = argparse.ArgumentParser(usage=__doc__)
    parser.add_argument("mod", type=Path)
    parser.add_argument("plan", nargs="?")
    args = parser.parse_args()

    file = plan_file(args.mod, args.plan) if args.plan else None
    files = [file] if file else (args.mod / "TestPlans").rglob("*.xml")
    print(max((limit for file in files for limit in job_limits(file)), default=DEFAULT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
