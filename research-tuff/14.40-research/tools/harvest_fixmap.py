#!/usr/bin/env python3
"""Harvest bug-id -> upstream fix commit pairs from WebKitGTK/WPE stable branches.

WebKit security fixes land on stable branches as "Cherry-pick NNNNNN@main (sha)"
commits, each carrying the Bugzilla id. Comparing consecutive stable tags and
reading the commit list gives the mapping Apple's advisory pages never publish.

Output: %TEMP%/apple-cve-index/fixmap.json  {bug: {sha, subject, release}}

usage: harvest_fixmap.py [--refresh]
"""
import json
import os
import re
import sys
import time
import urllib.request

TMP = os.path.join(os.environ.get("TEMP", "."), "apple-cve-index")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ghtok import token as _token  # noqa: E402
TOK = _token()
OUT = os.path.join(TMP, "fixmap.json")

# Stable branches that span the Safari 17.0 .. 18.6 window.
# Consecutive dot releases, so no compare exceeds the 250-commit API cap.
TAGS = {
    "2.40": ["2.40.0", "2.40.1", "2.40.2", "2.40.4", "2.40.5"],
    "2.41": ["2.41.2"],
    "2.42": ["2.42.0", "2.42.1", "2.42.2", "2.42.3", "2.42.4", "2.42.5"],
    "2.43": ["2.43.1"],
    "2.44": ["2.44.0", "2.44.1", "2.44.2", "2.44.3", "2.44.4"],
    "2.45": ["2.45.1", "2.45.2", "2.45.3", "2.45.90"],
    "2.46": ["2.46.0", "2.46.1", "2.46.2", "2.46.3", "2.46.4", "2.46.5", "2.46.6", "2.46.7"],
    "2.47": ["2.47.1", "2.47.2", "2.47.3", "2.47.4", "2.47.90"],
    "2.48": ["2.48.0", "2.48.1", "2.48.2", "2.48.3", "2.48.4", "2.48.5", "2.48.6", "2.48.7"],
    "2.49": ["2.49.1", "2.49.2", "2.49.3", "2.49.4", "2.49.90"],
    "2.50": ["2.50.0", "2.50.1", "2.50.2", "2.50.3", "2.50.4", "2.50.5", "2.50.6"],
}
RANGES = [("wpewebkit-" + a, "wpewebkit-" + b)
          for vs in TAGS.values() for a, b in zip(vs, vs[1:])]
RANGES += [("wpewebkit-2.42.5", "wpewebkit-2.44.0"),
           ("wpewebkit-2.46.7", "wpewebkit-2.48.0"),
           ("wpewebkit-2.48.7", "wpewebkit-2.50.0")]

BUG = re.compile(r"show_bug\.cgi\?id=(\d+)")
SHA = re.compile(r"Cherry-pick \d+@main \(([0-9a-f]{8,40})\)")


def api(url):
    import subprocess
    p = subprocess.run([
        "curl.exe", "-s", "-m", "90",
        "-H", "User-Agent: ps5-research",
        "-H", "Authorization: Bearer " + TOK,
        "-H", "Accept: application/vnd.github+json",
        url], capture_output=True)
    return json.loads(p.stdout.decode("utf-8", "replace"))


def main():
    refresh = "--refresh" in sys.argv
    if os.path.exists(OUT) and not refresh:
        m = json.load(open(OUT))
    else:
        m = {}
    for a, b in RANGES:
        key = a + ".." + b
        cache = os.path.join(TMP, "cmp-" + key.replace("..", "_") + ".json")
        if os.path.exists(cache):
            d = json.load(open(cache, encoding="utf-8"))
        else:
            d = {}
            for attempt in range(3):
                try:
                    d = api("https://api.github.com/repos/WebKit/WebKit/compare/" + key)
                    break
                except Exception as e:
                    print("compare failed", key, e)
                    time.sleep(2 + 2 * attempt)
            if not d.get("commits"):
                print("empty compare", key, d.get("message", ""))
                continue
            json.dump(d, open(cache, "w"))
        time.sleep(0.7)
        n = 0
        for c in d.get("commits", []):
            msg = c["commit"]["message"]
            bm = BUG.search(msg)
            if not bm:
                continue
            bug = bm.group(1)
            sm = SHA.search(msg)
            sha = sm.group(1) if sm else c["sha"]
            if bug not in m:
                m[bug] = {"sha": sha, "subject": msg.splitlines()[0][:120],
                          "branch": key, "date": c["commit"]["author"]["date"]}
                n += 1
        print("%-42s commits=%3d new bugs=%3d total=%4d" % (key, d.get("total_commits", 0), n, len(m)))
    json.dump(m, open(OUT, "w"), indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
