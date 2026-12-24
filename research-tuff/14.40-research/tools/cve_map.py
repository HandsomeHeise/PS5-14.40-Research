#!/usr/bin/env python3
"""For each Apple WebKit CVE (bug id), locate the upstream fix patch and measure
how much of that fix already exists in the PS5 WebKit-1400 fork.

Input : %TEMP%/apple-cve-index/cves.json    (Apple advisories)
        %TEMP%/apple-cve-index/fixmap.json  (bug -> stable-branch patch commit)
Fork  : webkit-src/WebKit-1400/WebKit-1400

Score per touched source file = share of non-trivial added lines that appear verbatim
in the fork's copy. 1.0 = fixed, 0.0 = the fix is absent (candidate).

usage: cve_map.py [--only CVE-1,CVE-2] [--min-total N]
Output: 14.40-research/results/cve-map.json + stdout table
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FORK = os.path.join(ROOT, "webkit-src", "WebKit-1400", "WebKit-1400")
TMP = os.path.join(os.environ.get("TEMP", "."), "apple-cve-index")
CVES = os.path.join(TMP, "cves.json")
FIXMAP = os.path.join(TMP, "fixmap.json")
OUT = os.path.join(ROOT, "14.40-research", "results", "cve-map.json")

SPLIT = re.compile(r"^From ([0-9a-f]{40}) Mon Sep 17 00:00:00 2001$", re.M)
DIFF = re.compile(r"^diff --git a/(\S+) b/(\S+)$", re.M)

SKIP_ADD = re.compile(r"^(\s*[{}]\s*;?|#.*|\s*//.*|.*\binclude\b.*)$")


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def commit_body(entry):
    try:
        txt = open(entry["patch"], encoding="utf-8", errors="replace").read()
    except OSError:
        return ""
    parts = SPLIT.split(txt)
    for sha, body in zip(parts[1::2], parts[2::2]):
        if sha == entry["sha"]:
            return body
    return ""


def score_file(body, path, fork_path):
    """Count added lines of this file's hunk that the fork already contains."""
    if not os.path.exists(fork_path):
        return None
    src = norm(open(fork_path, encoding="utf-8", errors="replace").read())
    # slice this file's hunk out of the commit body
    m = re.search(r"^diff --git a/%s b/%s$(.*?)(?=^diff --git |\Z)" % (
        re.escape(path), re.escape(path)), body, re.M | re.S)
    hunk = m.group(0) if m else body
    found = total = 0
    for ln in hunk.splitlines():
        if not ln.startswith("+") or ln.startswith("+++"):
            continue
        t = norm(ln[1:])
        if len(t) < 10 or SKIP_ADD.match(t):
            continue
        total += 1
        if t in src:
            found += 1
    return (found, total)


def main():
    only = None
    for i, a in enumerate(sys.argv):
        if a == "--only":
            only = set(sys.argv[i + 1].split(","))
    cves = json.load(open(CVES, encoding="utf-8"))
    fixmap = json.load(open(FIXMAP, encoding="utf-8"))
    if only:
        cves = [c for c in cves if c["cve"] in only]
    rows = []
    for c in cves:
        bug = c["bug"]
        row = dict(c, commit="", subject="", file="", found=0, total=0, verdict="no-fix-commit")
        e = fixmap.get(bug)
        if not bug:
            row["verdict"] = "no-bug-id"
        elif not e:
            row["verdict"] = "unmapped"
        else:
            row["commit"], row["subject"] = e["sha"], e["subject"]
            body = commit_body(e)
            files = [b for a, b in DIFF.findall(body) if b.startswith("Source/")]
            best = None
            for f in files:
                fp = os.path.join(FORK, f)
                sc = score_file(body, f, fp)
                if not sc or sc[1] < 3:
                    continue
                ratio = sc[0] / sc[1]
                if best is None or sc[1] > best[3]:
                    best = (f, sc[0], sc[1], sc[1], ratio)
            if best:
                row.update(file=best[0], found=best[1], total=best[2])
                r = best[4]
                row["ratio"] = round(r, 2)
                row["verdict"] = ("fixed" if r >= 0.75 else
                                  "partly" if r >= 0.25 else "ABSENT")
            else:
                row["verdict"] = "no-shared-file"
        rows.append(row)
        print("%-18s %-13s %-7s %-22s %-28s %s" % (
            row["cve"], row["release"], bug, row["verdict"],
            row["file"][:28] if row["file"] else row["subject"][:28],
            ("%d/%d" % (row["found"], row["total"])) if row["total"] else ""))
    json.dump(rows, open(OUT, "w"), indent=1)
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
