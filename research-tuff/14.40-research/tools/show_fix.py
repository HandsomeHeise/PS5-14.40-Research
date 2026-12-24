#!/usr/bin/env python3
"""Print the upstream fix for one CVE (bug id), straight out of the harvested patch.

usage: show_fix.py <bug-id> [--full]
"""
import json
import os
import re
import sys

TMP = os.path.join(os.environ.get("TEMP", "."), "apple-cve-index")
SPLIT = re.compile(r"^From ([0-9a-f]{40}) Mon Sep 17 00:00:00 2001$", re.M)


def main():
    bug = sys.argv[1]
    full = "--full" in sys.argv
    fixmap = json.load(open(os.path.join(TMP, "fixmap.json"), encoding="utf-8"))
    e = fixmap.get(bug)
    if not e:
        print("bug %s not in fixmap" % bug)
        return 1
    txt = open(e["patch"], encoding="utf-8", errors="replace").read()
    parts = SPLIT.split(txt)
    for sha, body in zip(parts[1::2], parts[2::2]):
        if sha != e["sha"]:
            continue
        head = body.split("\n---\n", 1)[0]
        print("bug   ", bug)
        print("range ", e["range"])
        print("commit", sha)
        print(head.strip()[:1200])
        print()
        diff = body[len(head):] if not full else body
        print(diff[:6000])
        return 0
    print("commit not found in patch file")
    return 1


if __name__ == "__main__":
    sys.exit(main())
