#!/usr/bin/env python3
"""Build a CVE -> (Bugzilla, description) index from Apple's release pages.

Stage 1 parses the cached Apple security-releases table for Safari rows.
Stage 2 fetches each Safari page and pulls every CVE block that names a
WebKit Bugzilla id.

Usage: apple_cve_index.py stage1 | stage2 | report
Cache lives in %TEMP%/apple-cve-index/.
"""
import json
import os
import re
import sys
import urllib.request

TMP = os.path.join(os.environ.get("TEMP", "."), "apple-cve-index")
os.makedirs(TMP, exist_ok=True)
REL = os.path.join(TMP, "releases.html")
OUT = os.path.join(TMP, "cves.json")

ROW = re.compile(
    r'<a href="(https://support\.apple\.com/en-us/\d+)" class="gb-anchor">(Safari [\d.]+)</a>'
    r'.*?<p class="gb-paragraph">([^<]{4,40})</p></td></tr>',
    re.S)

BLOCK = re.compile(r'<h3[^>]*>(.*?)</h3>(.*?)(?=<h3|\Z)', re.S)


def strip(h):
    h = re.sub(r"<[^>]+>", " ", h)
    h = h.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
    return re.sub(r"\s+", " ", h).strip()


def stage1():
    if not os.path.exists(REL):
        urllib.request.urlretrieve("https://support.apple.com/en-us/100100", REL)
    html = open(REL, encoding="utf-8", errors="replace").read()
    rows = ROW.findall(html)
    rel = [{"name": n, "url": u, "date": d} for u, n, d in rows]
    # Safari 26.x and 27.x are not relevant to a 2023 base, keep them out.
    rel = [r for r in rel if re.match(r"Safari (17|18)\.", r["name"])]
    # The table only keeps recent years; add the 17.x pages by hand.
    extra = [
        ("Safari 17.1.2", "https://support.apple.com/en-us/120298", "30 Nov 2023"),
        ("Safari 17.2", "https://support.apple.com/en-us/120300", "11 Dec 2023"),
        ("Safari 17.3", "https://support.apple.com/en-us/120339", "22 Jan 2024"),
    ]
    have = {r["name"] for r in rel}
    rel += [{"name": n, "url": u, "date": d} for n, u, d in extra if n not in have]
    json.dump(rel, open(os.path.join(TMP, "safari.json"), "w"), indent=1)
    print("safari pages:", len(rel))
    for r in rel[:5]:
        print(r)


def fetch(url):
    p = os.path.join(TMP, re.search(r"(\d+)$", url).group(1) + ".html")
    if not os.path.exists(p):
        urllib.request.urlretrieve(url, p)
    return open(p, encoding="utf-8", errors="replace").read()


def stage2():
    rel = json.load(open(os.path.join(TMP, "safari.json")))
    out = []
    for r in rel:
        html = fetch(r["url"])
        # Normalise to one paragraph per line, then walk WebKit Bugzilla anchors.
        text = re.sub(r"</(p|div|h2|h3|li)>", "\n", html)
        text = re.sub(r"<[^>]+>", " ", text)
        text = (text.replace("&amp;", "&").replace("&quot;", '"')
                    .replace("&eacute;", "e").replace("&#39;", "'"))
        lines = [re.sub(r"\s+", " ", x).strip() for x in text.splitlines()]
        lines = [x for x in lines if x]
        last_impact = last_desc = ""
        pending = None
        for ln in lines:
            if ln.startswith("Impact:"):
                last_impact = ln
            elif ln.startswith("Description:"):
                last_desc = ln
            else:
                m = re.match(r"WebKit Bugzilla:?\s*(\d+)", ln)
                if m:
                    pending = m.group(1)
                    continue
                cm = re.search(r"CVE-\d{4}(?:-\d+)?", ln)
                if cm and ln.lstrip().startswith("CVE-"):
                    out.append({
                        "cve": cm.group(0),
                        "bug": pending or "",
                        "release": r["name"],
                        "date": r["date"],
                        "text": (last_impact + " " + last_desc)[:600],
                    })
                    pending = None
                    last_impact = last_desc = ""
    seen = {}
    for o in out:
        seen.setdefault(o["cve"], o)
    out = list(seen.values())
    json.dump(out, open(OUT, "w"), indent=1)
    print("cve entries:", len(out), "unique:", len({o["cve"] for o in out}))


def report():
    out = json.load(open(OUT))
    for o in out:
        print("%-18s %-9s %-8s %s" % (o["cve"], o["release"], o["bug"], o["text"][:110]))


if __name__ == "__main__":
    {"stage1": stage1, "stage2": stage2, "report": report}[sys.argv[1]]()
