#!/usr/bin/env python3
"""Harvest WebKit stable-branch security fixes as git patches, and index them by Bugzilla id.

Avoids the REST API entirely: GitHub serves a whole tag range as one mailbox-format
patch, and each entry carries the Bugzilla URL plus the actual fix diff. Security fixes
land on stable branches as "Cherry-pick NNN@main (sha)" entries, so this reconstructs the
CVE -> fix commit mapping Apple never publishes.

Output:
  %TEMP%/apple-cve-index/patches/<range>.patch
  %TEMP%/apple-cve-index/fixmap.json   {bug: {sha, subject, subject_url, range, patch}}

usage: harvest_patches.py [--refresh]
"""
import json
import os
import re
import subprocess
import sys
import time

TMP = os.path.join(os.environ.get("TEMP", "."), "apple-cve-index")
PDIR = os.path.join(TMP, "patches")
os.makedirs(PDIR, exist_ok=True)
OUT = os.path.join(TMP, "fixmap.json")

SERIES = {
    "2.40": ["2.40.0", "2.40.1", "2.40.2", "2.40.4", "2.40.5"],
    "2.42": ["2.42.0", "2.42.1", "2.42.2", "2.42.3", "2.42.4", "2.42.5"],
    "2.44": ["2.44.0", "2.44.1", "2.44.2", "2.44.3", "2.44.4"],
    "2.46": ["2.46.0", "2.46.1", "2.46.2", "2.46.3", "2.46.4", "2.46.5", "2.46.6", "2.46.7"],
    "2.48": ["2.48.0", "2.48.1", "2.48.2", "2.48.3", "2.48.4", "2.48.5", "2.48.6", "2.48.7"],
    "2.50": ["2.50.0", "2.50.1", "2.50.2", "2.50.3", "2.50.4", "2.50.5", "2.50.6"],
}
RANGES = []
for vs in SERIES.values():
    RANGES += list(zip(vs, vs[1:]))
RANGES += [("2.42.5", "2.44.0"), ("2.46.7", "2.48.0"), ("2.48.7", "2.50.0")]

SPLIT = re.compile(r"^From ([0-9a-f]{40}) Mon Sep 17 00:00:00 2001$", re.M)
BUG = re.compile(r"show_bug\.cgi\?id=(\d+)")


def fetch(a, b, refresh=False):
    name = "wpe-%s_%s.patch" % (a, b)
    p = os.path.join(PDIR, name)
    if os.path.exists(p) and not refresh and os.path.getsize(p) > 1000:
        return open(p, encoding="utf-8", errors="replace").read()
    url = "https://github.com/WebKit/WebKit/compare/wpewebkit-%s...wpewebkit-%s.patch" % (a, b)
    for attempt in range(4):
        r = subprocess.run(["curl.exe", "-s", "-L", "-m", "180", url], capture_output=True)
        body = r.stdout.decode("utf-8", "replace")
        if body.startswith("From ") or "diff --git" in body:
            open(p, "w", encoding="utf-8").write(body)
            return body
        time.sleep(4 + 4 * attempt)
    return ""


def main():
    refresh = "--refresh" in sys.argv
    if os.path.exists(OUT) and not refresh:
        m = json.load(open(OUT))
    else:
        m = {}
    for a, b in RANGES:
        body = fetch(a, b, refresh)
        if not body:
            print("%-18s FAILED" % (a + ".." + b))
            continue
        n = 0
        parts = SPLIT.split(body)
        # parts = [preamble, sha, text, sha, text, ...]
        for sha, text in zip(parts[1::2], parts[2::2]):
            head = text.split("\n---\n", 1)[0]
            bugs = BUG.findall(head)
            if not bugs:
                continue
            subj = head.splitlines()
            title = ""
            for i, ln in enumerate(subj):
                if ln.startswith("Subject:"):
                    title = ln[len("Subject:"):].strip()
                    if i + 1 < len(subj) and subj[i + 1].startswith(" "):
                        title += " " + subj[i + 1].strip()
                    break
            for bug in set(bugs):
                m.setdefault(bug, {
                    "sha": sha,
                    "subject": re.sub(r"^\[PATCH \d+/\d+\]\s*", "", title)[:160],
                    "range": a + ".." + b,
                    "patch": os.path.join(PDIR, "wpe-%s_%s.patch" % (a, b)),
                })
                n += 1
        print("%-18s %6d B  bugs=%3d total=%4d" % (a + ".." + b, len(body), n, len(m)))
        time.sleep(1)
    json.dump(m, open(OUT, "w"), indent=1)
    print("wrote", OUT, len(m), "bugs")


if __name__ == "__main__":
    main()
